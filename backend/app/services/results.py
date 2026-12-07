"""전처리 결과 업로드·반영·정리 (docs/06_results.md 2절).

- 미리보기(2.4): 파일 수준 검사 → 업로드 기록·파일 저장 → 행 검증 → VALID/INVALID.
- 반영(2.6): 재검증 → begin_locking → 업로드·활성 결과 행 잠금 → 최신성·동일 내용 판정 → 한 트랜잭션 전환.
- 정리(2.8): 24시간 지난 VALID 만료, 남은 파일 삭제 재시도, 폴더의 임시·고아 파일 삭제.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.datetime_kst import KST, now_kst
from app.core.db import begin_locking, is_lock_conflict
from app.core.errors import AppError, not_found, validation_error
from app.core.settings import upload_root
from app.models import RawImportFile, RawStation, ResultActive, ResultUpload, ResultUploadError, StationHourly, User
from app.services.result_file import FileLevelError, ParsedFile, RowError, parse_file, preview_of, read_rows

logger = logging.getLogger("app.results")

RESULT_KIND = "station_hourly"
OUTPUT_PIN = "station_hourly"
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MiB (Q-10)
READ_CHUNK = 64 * 1024
MAX_FILE_NAME = 255
ERROR_STORE_LIMIT = 10_000
PREVIEW_ERROR_LIMIT = 100
APPLY_ERROR_LIMIT = 20
INSERT_BATCH = 1_000
KEY_BATCH = 500  # 대여소 ID 비교 키 질의 1회당 ID 수
# station_hourly.station_id(결과 키 uq_station_hourly_key 의 열) 정렬 규칙. 마이그레이션 0006 TABLE_OPTS 와 같다.
STATION_ID_COLLATION = "utf8mb4_unicode_ci"
EXPIRE_AFTER = timedelta(hours=24)

# 업로드 상태(1.5)
VALID, INVALID, APPLIED, REPLACED, STALE, EXPIRED, FAILED = (
    "VALID",
    "INVALID",
    "APPLIED",
    "REPLACED",
    "STALE",
    "EXPIRED",
    "FAILED",
)
VALIDATING_MESSAGE = "검증 중"

WARNING_MESSAGES = {
    "RAW_STATIONS_EMPTY": "원본 대여소가 적재되지 않아 대여소 ID 연결 검사를 생략했습니다.",
    "SAME_AS_ACTIVE": "현재 반영된 결과와 내용이 같습니다. 반영하면 파일 정보만 바뀝니다.",
    "REPLACES_ACTIVE": "반영하면 같은 기간의 현재 결과가 교체됩니다.",
}
ACTIVE_WARNINGS = ("SAME_AS_ACTIVE", "REPLACES_ACTIVE")
FILE_ERROR_MESSAGE = "파일을 읽을 수 없습니다. Excel에서 .xlsx로 다시 저장하세요."


# ---------------------------------------------------------------- 저장소
def results_dir() -> Path:
    return upload_root() / "results"


def stored_file(upload: ResultUpload) -> Path | None:
    if not upload.stored_path:
        return None
    return upload_root() / upload.stored_path


def _remove(path: Path | None) -> bool:
    """파일 삭제. 이미 없으면 성공으로 본다. 실패는 로그만 남긴다."""
    if path is None:
        return True
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError:
        logger.warning("업로드 파일 삭제 실패: %s", path.name)
        return False


def _delete_upload_file(db: Session, upload: ResultUpload, now: datetime) -> None:
    """저장 파일을 지우고 file_deleted_at 을 기록한다(커밋은 호출자)."""
    if upload.file_deleted_at is None and _remove(stored_file(upload)):
        upload.file_deleted_at = now


# ---------------------------------------------------------------- 조회 도우미
def raw_station_ids(db: Session) -> set[str] | None:
    """현재 STATIONS 적재본(raw_import_files 최신 1건)의 대여소 ID. 적재 행이 없으면 None(D-026 검사 생략)."""
    f = db.execute(
        select(RawImportFile)
        .where(RawImportFile.file_kind == "STATIONS")
        .order_by(RawImportFile.loaded_at.desc(), RawImportFile.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if f is None:
        return None
    ids = set(db.execute(select(RawStation.station_id).where(RawStation.import_file_id == f.id)).scalars())
    return ids or None


def station_id_keys(db: Session, ids: set[str]) -> dict[str, bytes]:
    """대여소 ID → DB 정렬 규칙 비교 키(WEIGHT_STRING). 키가 같으면 고유 키(uq_station_hourly_key)에서 같은 값이다.

    Python lower()·casefold() 근사 대신 DB 가 계산한 값을 쓴다(대소문자·전각·악센트 등 DB 판정과 동일).
    서로 다른 ID 만 KEY_BATCH 개씩 묶어 질의한다. 읽기 전용 SELECT 이며 값은 바꾸지 않는다.
    """
    ordered = sorted(ids)
    keys: dict[str, bytes] = {}
    for start in range(0, len(ordered), KEY_BATCH):
        chunk = ordered[start : start + KEY_BATCH]
        sql = " UNION ALL ".join(
            f"SELECT {i} AS i, WEIGHT_STRING(CONVERT(:p{i} USING utf8mb4) COLLATE {STATION_ID_COLLATION}) AS k"
            for i in range(len(chunk))
        )
        for i, key in db.execute(text(sql), {f"p{i}": v for i, v in enumerate(chunk)}):
            keys[chunk[int(i)]] = bytes(key)
    if len(keys) != len(ordered):  # 모든 ID 의 키가 있어야 판정할 수 있다
        raise RuntimeError("대여소 ID 비교 키 계산 결과가 부족합니다.")
    return keys


def active_for(db: Session, period_start: datetime | None, period_end: datetime | None) -> ResultActive | None:
    if period_start is None or period_end is None:
        return None
    return db.execute(
        select(ResultActive).where(
            ResultActive.result_kind == RESULT_KIND,
            ResultActive.output_pin == OUTPUT_PIN,
            ResultActive.period_start == period_start,
            ResultActive.period_end == period_end,
        )
    ).scalar_one_or_none()


def get_upload(db: Session, upload_id: int) -> ResultUpload:
    upload = db.get(ResultUpload, upload_id)
    if upload is None:
        raise not_found("업로드를 찾을 수 없습니다.")
    return upload


def _warning_codes(upload: ResultUpload) -> list[str]:
    if not upload.warnings:
        return []
    try:
        return [c for c in json.loads(upload.warnings) if isinstance(c, str)]
    except ValueError:
        return []


def warnings_for(db: Session, upload: ResultUpload) -> list[dict[str, str]]:
    """저장된 경고(원본 미적재) + 현재 활성 결과 기준 경고(VALID 일 때만 다시 계산)."""
    codes = [c for c in _warning_codes(upload) if c not in ACTIVE_WARNINGS]
    if upload.status == VALID and upload.content_hash:
        active = active_for(db, upload.period_start, upload.period_end)
        if active is not None:
            same = active.content_hash == upload.content_hash and active.row_count == upload.row_count
            codes.append("SAME_AS_ACTIVE" if same else "REPLACES_ACTIVE")
    return [{"code": c, "message": WARNING_MESSAGES.get(c, c)} for c in codes]


def can_apply(upload: ResultUpload, now: datetime | None = None) -> bool:
    return upload.status == VALID and (now or now_kst()) < upload.uploaded_at + EXPIRE_AFTER


def error_page(db: Session, upload_id: int, offset: int, limit: int) -> tuple[list[ResultUploadError], int]:
    total = db.execute(
        select(func.count()).select_from(ResultUploadError).where(ResultUploadError.upload_id == upload_id)
    ).scalar_one()
    rows = list(
        db.execute(
            select(ResultUploadError)
            .where(ResultUploadError.upload_id == upload_id)
            .order_by(ResultUploadError.seq)
            .offset(offset)
            .limit(limit)
        ).scalars()
    )
    return rows, total


def preview_rows_from_file(upload: ResultUpload) -> list[dict[str, Any]]:
    """새로 고침 복원용 미리보기 행. 저장 파일이 없거나 읽을 수 없으면 []."""
    path = stored_file(upload)
    if path is None or upload.file_deleted_at is not None or not path.exists():
        return []
    try:
        _header, rows = read_rows(path, limit=10)
    except FileLevelError:
        return []
    return preview_of(rows)


def _save_errors(db: Session, upload_id: int, errors: list[RowError]) -> None:
    """오류 저장(상한 10,000건, seq 순)."""
    db.execute(delete(ResultUploadError).where(ResultUploadError.upload_id == upload_id))
    stored = [
        {
            "upload_id": upload_id,
            "seq": i,
            "row_no": e.row_no,
            "column_name": e.column[:50] if e.column else None,
            "code": e.code[:40],
            "message": e.message[:300],
        }
        for i, e in enumerate(errors[:ERROR_STORE_LIMIT], start=1)
    ]
    for start in range(0, len(stored), INSERT_BATCH):
        db.execute(insert(ResultUploadError), stored[start : start + INSERT_BATCH])


# ---------------------------------------------------------------- 미리보기(2.4)
@dataclass
class PreviewOutcome:
    upload: ResultUpload
    preview_rows: list[dict[str, Any]]


def _check_choices(result_kind: str | None, output_pin: str | None) -> None:
    labels = {"result_kind": "결과 종류를 선택하세요.", "output_pin": "출력 Pin을 선택하세요."}
    errors = []
    for name, value in (("result_kind", result_kind), ("output_pin", output_pin)):
        if value is None or value == "":
            errors.append({"field": name, "code": "REQUIRED", "message": labels[name]})
        elif value != RESULT_KIND:
            errors.append({"field": name, "code": "INVALID_CHOICE", "message": labels[name]})
    if errors:
        raise AppError(400, "VALIDATION_ERROR", errors[0]["message"], field=errors[0]["field"], errors=errors)


def _file_error(code: str, message: str, errors: list[dict[str, Any]] | None = None) -> AppError:
    return AppError(400, code, message, field="file", errors=errors)


def _read_upload(stream: BinaryIO) -> bytes:
    """64KiB 단위로 읽으며 10MiB 를 넘으면 즉시 중단한다."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_FILE_SIZE:
            raise _file_error("FILE_TOO_LARGE", "파일 크기는 10MB 이하여야 합니다.")
        chunks.append(chunk)
    if total == 0:
        raise _file_error("FILE_EMPTY", "빈 파일입니다. 파일 크기는 10MB 이하여야 합니다.")
    return b"".join(chunks)


def check_upload_input(
    result_kind: str | None, output_pin: str | None, filename: str | None, stream: BinaryIO | None
) -> tuple[str, bytes]:
    """2.2의 1~4 검사. (경로를 뺀 파일명, 파일 바이트)."""
    _check_choices(result_kind, output_pin)
    if stream is None or not filename:
        raise validation_error("file", "REQUIRED", "파일을 선택하세요.")
    name = re.split(r"[\\/]", filename)[-1]
    if not name:
        raise validation_error("file", "REQUIRED", "파일을 선택하세요.")
    if len(name) > MAX_FILE_NAME:
        raise validation_error("file", "TOO_LONG", f"파일명은 {MAX_FILE_NAME}자 이하여야 합니다.")
    if not name.lower().endswith(".xlsx"):
        raise _file_error("FILE_TYPE_NOT_ALLOWED", ".xlsx 파일만 올릴 수 있습니다.")
    return name, _read_upload(stream)


def create_preview(db: Session, user: User, file_name: str, content: bytes) -> PreviewOutcome:
    now = now_kst()
    # 2: 정리(실패해도 미리보기는 계속)
    try:
        cleanup_result_uploads(db, now)
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.exception("업로드 정리 실패(미리보기는 계속)")

    # 3: 업로드 기록(검증 전 임시 INVALID) → 커밋해 ID 확정 → 파일 저장
    upload = ResultUpload(
        result_kind=RESULT_KIND,
        output_pin=OUTPUT_PIN,
        original_file_name=file_name,
        stored_path=None,
        file_size=len(content),
        file_sha256=hashlib.sha256(content).hexdigest(),
        row_count=0,
        status=INVALID,
        status_message=VALIDATING_MESSAGE,
        error_count=0,
        uploaded_by=user.id,
        uploaded_at=now,
    )
    db.add(upload)
    db.commit()

    folder = results_dir()
    final = folder / f"{upload.id}.xlsx"
    part = folder / f"{upload.id}.part"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        part.write_bytes(content)
        os.replace(part, final)
    except Exception:
        _remove(part)
        _remove(final)
        db.delete(upload)
        db.commit()
        raise

    # 4·5: 파일 수준 검사(실패 시 기록·파일 삭제 후 400) → 행 검증
    raw_ids = raw_station_ids(db)
    try:
        parsed = parse_file(final, raw_ids, station_keys=lambda ids: station_id_keys(db, ids))
    except FileLevelError as exc:
        _remove(final)
        db.delete(upload)
        db.commit()
        raise _file_error(exc.code, exc.message, exc.errors) from None
    except Exception:
        _remove(final)
        db.delete(upload)
        db.commit()
        raise

    # 6: 결과 저장
    upload.stored_path = f"results/{upload.id}.xlsx"
    upload.row_count = parsed.row_count
    upload.period_start = parsed.period_start
    upload.period_end = parsed.period_end
    upload.error_count = len(parsed.errors)
    codes = ["RAW_STATIONS_EMPTY"] if raw_ids is None else []
    if parsed.errors:
        upload.status = INVALID
        upload.status_message = "검증 오류"
        _save_errors(db, upload.id, parsed.errors)
    else:
        upload.status = VALID
        upload.status_message = None
        upload.content_hash = parsed.content_hash
        active = active_for(db, parsed.period_start, parsed.period_end)
        if active is not None:
            same = active.content_hash == parsed.content_hash and active.row_count == parsed.row_count
            codes.append("SAME_AS_ACTIVE" if same else "REPLACES_ACTIVE")
    upload.warnings = json.dumps(codes) if codes else None
    db.commit()
    if upload.status == INVALID:
        _delete_upload_file(db, upload, now_kst())
        db.commit()
    return PreviewOutcome(upload=upload, preview_rows=parsed.preview_rows)


# ---------------------------------------------------------------- 반영(2.6)
@dataclass
class ApplyOutcome:
    result: str
    active: ResultActive


def _upload_invalid(db: Session, upload: ResultUpload) -> AppError:
    errors, _total = error_page(db, upload.id, 0, APPLY_ERROR_LIMIT)
    first = errors[0] if errors else None
    return AppError(
        400,
        "UPLOAD_INVALID",
        "검증 오류가 있어 반영할 수 없습니다. 오류를 확인하고 다시 업로드하세요.",
        field=first.column_name if first else None,
        row=first.row_no if first else None,
        errors=[{"field": e.column_name, "code": e.code, "message": e.message} for e in errors],
    )


def _state_error() -> AppError:
    return AppError(409, "UPLOAD_STATE", "이미 처리된 업로드입니다. 다시 업로드하세요.")


def _lock_upload(db: Session, upload_id: int) -> ResultUpload:
    return db.execute(
        select(ResultUpload)
        .where(ResultUpload.id == upload_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()


def _revalidate(db: Session, upload: ResultUpload) -> ParsedFile:
    """저장 파일을 다시 읽어 2.2(5~9)·2.3 전체 재검사. 파일 수준 오류는 행 번호 없는 오류로 바꾼다."""
    raw_ids = raw_station_ids(db)
    path = stored_file(upload)
    if path is None or upload.file_deleted_at is not None or not path.exists():
        errors = [RowError(None, None, "FILE_UNREADABLE", "저장된 파일을 찾을 수 없습니다. 다시 업로드하세요.")]
        return ParsedFile(row_count=upload.row_count, period_start=None, period_end=None, errors=errors)
    try:
        parsed = parse_file(path, raw_ids, station_keys=lambda ids: station_id_keys(db, ids))
    except FileLevelError as exc:
        errors = [RowError(None, None, exc.code, exc.message)]
        for item in exc.errors or []:
            errors.append(RowError(None, item.get("field"), item["code"], item["message"]))
        return ParsedFile(row_count=upload.row_count, period_start=None, period_end=None, errors=errors)
    if not parsed.errors and (
        parsed.content_hash != upload.content_hash
        or parsed.period_start != upload.period_start
        or parsed.period_end != upload.period_end
    ):
        parsed.errors = [
            RowError(None, None, "FILE_UNREADABLE", "저장된 파일 내용이 미리보기와 다릅니다. 다시 업로드하세요.")
        ]
        parsed.rows = []
    return parsed


def insert_rows(db: Session, active_id: int, upload_id: int, rows: list[dict[str, Any]]) -> None:
    """집계 행 1,000행 단위 bulk insert."""
    params = [
        {
            "active_id": active_id,
            "source_upload_id": upload_id,
            "source_row_no": r["row_no"],
            "period_start": r["period_start"],
            "period_end": r["period_end"],
            "hour_start": r["hour_start"],
            "station_id": r["station_id"],
            "station_name": r["station_name"],
            "region_id": r["region_id"],
            "region_name": r["region_name"],
            "capacity": r["capacity"],
            "checkout_count": r["checkout_count"],
            "return_count": r["return_count"],
            "net_outflow_count": r["net_outflow_count"],
        }
        for r in rows
    ]
    for start in range(0, len(params), INSERT_BATCH):
        db.execute(insert(StationHourly), params[start : start + INSERT_BATCH])


def _is_duplicate(exc: DBAPIError) -> bool:
    args = getattr(getattr(exc, "orig", None), "args", None) or ()
    return bool(args) and args[0] == 1062


def _mark_failed(db: Session, upload_id: int) -> None:
    """반영 저장 실패: 별도 트랜잭션으로 FAILED 기록·파일 삭제. 여기서 난 오류는 로그만."""
    try:
        db.rollback()
        upload = _lock_upload(db, upload_id)
        if upload.status == VALID:
            upload.status = FAILED
            upload.status_message = "반영 중 저장 실패(롤백됨)"
            db.commit()
            _delete_upload_file(db, upload, now_kst())
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        logger.exception("FAILED 기록 실패 upload_id=%s", upload_id)


def apply_upload(db: Session, user: User, upload_id: int) -> ApplyOutcome:
    upload = get_upload(db, upload_id)
    now = now_kst()
    # 2: 상태 확인(잠금 전 1차)
    if upload.status == INVALID:
        raise _upload_invalid(db, upload)
    if upload.status != VALID:
        raise _state_error()
    if upload.uploaded_at + EXPIRE_AFTER <= now:
        cleanup_result_uploads(db, now)
        raise AppError(409, "UPLOAD_EXPIRED", "업로드 후 24시간이 지나 반영할 수 없습니다. 다시 업로드하세요.")

    # 3: 재검증
    parsed = _revalidate(db, upload)
    if parsed.errors:
        begin_locking(db)
        locked = _lock_upload(db, upload_id)
        if locked.status != VALID:
            db.rollback()
            raise _state_error()
        locked.status = INVALID
        locked.status_message = "반영 시 재검증 실패"
        locked.error_count = len(parsed.errors)
        _save_errors(db, locked.id, parsed.errors)
        db.commit()
        _delete_upload_file(db, locked, now_kst())
        db.commit()
        raise _upload_invalid(db, locked)

    # 4: 전환 트랜잭션
    replaced: ResultUpload | None = None
    begin_locking(db)
    try:
        locked = _lock_upload(db, upload_id)
        if locked.status != VALID:
            db.rollback()
            raise _state_error()
        active = db.execute(
            select(ResultActive)
            .where(
                ResultActive.result_kind == locked.result_kind,
                ResultActive.output_pin == locked.output_pin,
                ResultActive.period_start == locked.period_start,
                ResultActive.period_end == locked.period_end,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        applied_at = now_kst()

        if active is not None:
            current = _lock_upload(db, active.upload_id)
            # 최신성(요구사항 7.3-5): (uploaded_at, id) 가 더 큰 업로드가 이미 활성이면 반영하지 않는다
            if (current.uploaded_at, current.id) > (locked.uploaded_at, locked.id):
                locked.status = STALE
                locked.status_message = f"더 최근 업로드({current.id})가 이미 반영되어 있음"
                db.commit()
                _delete_upload_file(db, locked, now_kst())
                db.commit()
                raise AppError(
                    409, "UPLOAD_STALE", "더 최근 업로드가 이미 반영되어 있습니다. 현재 결과를 유지합니다."
                )
            same = active.content_hash == locked.content_hash and active.row_count == locked.row_count
            if same:
                result = "ALREADY_APPLIED"
            else:
                result = "APPLIED"
                db.execute(delete(StationHourly).where(StationHourly.active_id == active.id))
                insert_rows(db, active.id, locked.id, parsed.rows)
                active.content_hash = locked.content_hash or ""
                active.row_count = locked.row_count
                active.rows_upload_id = locked.id
            active.upload_id = locked.id
            active.applied_by = user.id
            active.applied_at = applied_at
            active.version += 1
            current.status = REPLACED
            current.status_message = f"업로드 {locked.id} 반영으로 교체됨"
            replaced = current
        else:
            result = "APPLIED"
            active = ResultActive(
                result_kind=locked.result_kind,
                output_pin=locked.output_pin,
                period_start=locked.period_start,
                period_end=locked.period_end,
                upload_id=locked.id,
                content_hash=locked.content_hash or "",
                row_count=locked.row_count,
                rows_upload_id=locked.id,
                applied_by=user.id,
                applied_at=applied_at,
                version=1,
            )
            db.add(active)
            db.flush()  # 같은 범위 동시 INSERT 는 고유 제약 위반 → 409 CONFLICT
            insert_rows(db, active.id, locked.id, parsed.rows)

        locked.status = APPLIED
        locked.status_message = None
        locked.reused_rows = result == "ALREADY_APPLIED"
        locked.applied_by = user.id
        locked.applied_at = applied_at
        db.commit()
    except AppError:
        raise
    except DBAPIError as exc:
        db.rollback()
        if is_lock_conflict(exc):
            raise
        if isinstance(exc, IntegrityError) and _is_duplicate(exc):
            raise AppError(409, "CONFLICT", "다른 반영과 동시에 처리되었습니다. 잠시 후 다시 시도하세요.") from None
        _mark_failed(db, upload_id)
        raise
    except Exception:
        _mark_failed(db, upload_id)
        raise

    # 6: 교체된 이전 업로드 파일 삭제(실패는 로그만, 정리에서 재시도)
    if replaced is not None:
        try:
            _delete_upload_file(db, replaced, now_kst())
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
            logger.exception("교체된 업로드 파일 정리 실패 upload_id=%s", replaced.id)
    return ApplyOutcome(result=result, active=active)


# ---------------------------------------------------------------- 정리(2.8)
def cleanup_result_uploads(db: Session, now: datetime) -> dict[str, int]:
    """24시간 지난 VALID → EXPIRED, 남은 파일 삭제 재시도, 폴더의 임시·고아 파일 삭제. 각 단계 커밋."""
    limit = now - EXPIRE_AFTER
    counts = {"expired": 0, "retried": 0, "orphans": 0}

    expired_ids = list(
        db.execute(
            select(ResultUpload.id).where(ResultUpload.status == VALID, ResultUpload.uploaded_at <= limit)
        ).scalars()
    )
    for upload_id in expired_ids:
        # 조건부 UPDATE: 그 사이 반영된 업로드는 바꾸지 않는다
        changed = db.execute(
            update(ResultUpload)
            .where(ResultUpload.id == upload_id, ResultUpload.status == VALID, ResultUpload.uploaded_at <= limit)
            .values(status=EXPIRED, status_message="24시간 경과로 정리")
        ).rowcount
        db.commit()
        counts["expired"] += changed

    pending = list(
        db.execute(
            select(ResultUpload)
            .where(
                ResultUpload.status.in_([INVALID, REPLACED, STALE, EXPIRED, FAILED]),
                ResultUpload.stored_path.is_not(None),
                ResultUpload.file_deleted_at.is_(None),
            )
            .execution_options(populate_existing=True)
        ).scalars()
    )
    for upload in pending:
        if _remove(stored_file(upload)):
            db.execute(
                update(ResultUpload)
                .where(ResultUpload.id == upload.id, ResultUpload.file_deleted_at.is_(None))
                .values(file_deleted_at=now)
            )
            counts["retried"] += 1
    db.commit()

    folder = results_dir()
    if folder.is_dir():
        keep = {
            Path(p).name
            for p in db.execute(
                select(ResultUpload.stored_path).where(
                    ResultUpload.status.in_([VALID, APPLIED]),
                    ResultUpload.stored_path.is_not(None),
                    ResultUpload.file_deleted_at.is_(None),
                )
            ).scalars()
        }
        db.commit()
        # 파일 수정 시각(POSIX)과 비교하려고 KST 기준 시각을 timestamp 로 바꾼다
        threshold = limit.replace(tzinfo=KST).timestamp()
        for entry in folder.iterdir():
            if not entry.is_file() or entry.name in keep:
                continue
            try:
                old = entry.stat().st_mtime <= threshold
            except OSError:
                continue
            if old and _remove(entry):
                counts["orphans"] += 1
    return counts

