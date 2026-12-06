"""8단계 API 실서버 통합 검증 (ROADMAP 6.3 C·D, D-066).

실행(backend/ 에서):
  PYTHONPATH=. uv run python ../tools/qa/qa_api.py                 # 테스트 DB 초기화 → 서버 기동 → 시나리오 → 종료
  PYTHONPATH=. uv run python ../tools/qa/qa_api.py --serve-only    # 테스트 DB 로 서버만 띄움(브라우저 검증용, Ctrl+C 종료)
  옵션: --port 8000, --upload-dir storage/qa_uploads(backend 기준), --no-reset(초기화 생략), --keep-server

전제:
- 루트 .env 에 TEST_DATABASE_URL(개발 DB 와 다른 DB). 값은 읽어서 환경변수로만 넘기고 출력하지 않는다.
- 기본 동작은 테스트 DB 를 alembic downgrade base → upgrade head 로 초기화하고 datas/master.csv 를 적재한다.
- 역할별 계정 4개(SUPER_ADMIN·MID_ADMIN·ADMIN·USER)를 무작위 비밀번호로 만든다(출력·저장 안 함).
- 업로드 저장소는 UPLOAD_DIR=backend/storage/qa_uploads(Git 제외). 변형 xlsx 는 OS 임시 폴더에 만든다.
- 마지막에 cleanup-uploads CLI 를 같은 테스트 DB·UPLOAD_DIR 환경변수로 실행해 readMe 7.4 동작을 확인한다.
- 개발 DB 에는 접속하지 않는다. 종료 코드: 전부 통과 0, 실패 있음 1.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402

import qa_common as qc  # noqa: E402
from app.core.settings import BACKEND_DIR, PROJECT_ROOT  # noqa: E402

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
P = "2026-06-01 07:00:00"
UP = "/api/admin/results/uploads"

RESULTS: list[tuple[str, str, bool, str]] = []


def check(cat: str, name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((cat, name, bool(ok), detail))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {cat} | {name}" + (f" | {detail}" if detail and not ok else ""))
    return ok


def code_of(r: httpx.Response) -> str | None:
    try:
        return r.json().get("code")
    except Exception:  # noqa: BLE001
        return None


def expect(cat: str, name: str, r: httpx.Response, status: int, code: str | None = None) -> bool:
    got = code_of(r) if r.status_code >= 400 else None
    ok = r.status_code == status and (code is None or got == code)
    return check(cat, name, ok, f"기대 {status} {code or ''} / 실제 {r.status_code} {got or ''} {r.text[:200]}")


# ------------------------------------------------------------------ 클라이언트
class Api:
    def __init__(self, base: str):
        self.base = base

    def anon(self) -> httpx.Client:
        return httpx.Client(base_url=self.base, timeout=120)

    def login(self, acc: dict) -> httpx.Client:
        c = self.anon()
        r = c.post("/api/auth/login", json={"login_id": acc["login_id"], "password": acc["password"]})
        if r.status_code != 200:
            raise SystemExit(f"로그인 실패: {acc['login_id']} {r.status_code}")
        c.headers["X-CSRF-Token"] = c.get("/api/auth/csrf").json()["csrf_token"]
        return c


def cookie(c: httpx.Client, name: str) -> str | None:
    for ck in c.cookies.jar:
        if ck.name == name:
            return ck.value
    return None


# ------------------------------------------------------------------ 파일 생성
make_xlsx = qc.load_module("make_test_xlsx", PROJECT_ROOT / "tools" / "make_test_xlsx.py")


def xlsx(case: str = "valid", rows: int | None = None, **kw) -> bytes:
    return make_xlsx.build_workbook(qc.SRC_CSV, case, rows, kw.get("text_numbers", False), kw.get("datetime_cells", False))


def big_xlsx(n_rows: int) -> bytes:
    """원본 행을 반복해 n_rows 데이터 행의 xlsx 를 만든다(키 중복 발생)."""
    from openpyxl import Workbook

    with qc.SRC_CSV.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    header, data = rows[0], rows[1:]
    int_cols = {i for i, h in enumerate(header) if h in {"capacity", "checkout_count", "return_count", "net_outflow_count"}}
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("result")
    ws.append(header)
    for i in range(n_rows):
        r = data[i % len(data)]
        ws.append([int(v) if j in int_cols else v for j, v in enumerate(r)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ 시나리오
def upload(c: httpx.Client, content: bytes | None, name: str = "station_hourly.xlsx", kind="station_hourly",
           pin="station_hourly") -> httpx.Response:
    data = {}
    if kind is not None:
        data["result_kind"] = kind
    if pin is not None:
        data["output_pin"] = pin
    files = {"file": (name, content, XLSX_MIME)} if content is not None else None
    return c.post(UP, data=data, files=files)


def results_dir(upload_dir: str) -> Path:
    return qc.upload_dir_abs(upload_dir) / "results"


def scenario_openapi(api: Api) -> None:
    cat = "C OpenAPI"
    spec = httpx.get(api.base + "/openapi.json").json()
    actual = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops if m in {"get", "post", "put", "patch", "delete"}}
    doc = (PROJECT_ROOT / "docs" / "11_api_spec.md").read_text(encoding="utf-8")
    sec = doc.split("## 3. 경로 목록", 1)[1].split("## 4.", 1)[0]
    documented = {(m, p) for m, p in re.findall(r"^\| \d+ \| (GET|POST|PUT|PATCH|DELETE) \| `([^`]+)` \|", sec, re.M)}
    check(cat, f"문서 경로·메서드 수 49 (문서 {len(documented)})", len(documented) == 49)
    check(cat, f"서버 경로·메서드 수 49 (서버 {len(actual)})", len(actual) == 49)
    check(cat, f"경로 문자열 45개 (서버 {len(spec['paths'])})", len(spec["paths"]) == 45)
    check(cat, "서버 = 문서 (집합 일치)", actual == documented,
          f"문서에만 {sorted(documented - actual)} / 서버에만 {sorted(actual - documented)}")
    no422 = all("422" not in op.get("responses", {}) for ops in spec["paths"].values() for op in ops.values())
    check(cat, "OpenAPI에 422 응답 없음", no422)


def scenario_auth(api: Api, accs: dict) -> None:
    cat = "D 인증"
    a = api.anon()
    expect(cat, "비로그인 GET /api/auth/me 401 AUTH_REQUIRED", a.get("/api/auth/me"), 401, "AUTH_REQUIRED")
    expect(cat, "비로그인 GET /api/dashboard 401", a.get("/api/dashboard"), 401, "AUTH_REQUIRED")
    expect(cat, "비로그인 POST 업로드 401(CSRF보다 인증 먼저)", upload(a, None), 401, "AUTH_REQUIRED")
    expect(cat, "잘못된 비밀번호 401 LOGIN_FAILED",
           a.post("/api/auth/login", json={"login_id": accs["USER"]["login_id"], "password": "x" * 12}), 401, "LOGIN_FAILED")
    expect(cat, "다른 Origin 로그인 403 ORIGIN_FORBIDDEN",
           a.post("/api/auth/login", json={"login_id": accs["USER"]["login_id"], "password": accs["USER"]["password"]},
                  headers={"Origin": "http://evil.example"}), 403, "ORIGIN_FORBIDDEN")
    r = a.post("/api/auth/login", json={"login_id": accs["USER"]["login_id"], "password": accs["USER"]["password"]},
               headers={"Origin": "http://localhost:5173"})
    expect(cat, "로그인 200(허용 Origin)", r, 200)
    sc = r.headers.get_list("set-cookie")
    check(cat, "쿠키 속성 HttpOnly·SameSite·Path",
          any(s.startswith("session_token=") and "HttpOnly" in s and "Path=/api" in s and "samesite=lax" in s.lower() for s in sc)
          and any(s.startswith("refresh_token=") and "HttpOnly" in s and "Path=/api/auth" in s and "samesite=strict" in s.lower() for s in sc))
    check(cat, "로그인 응답 본문에 토큰 없음", "session_token" not in r.text and "refresh_token" not in r.text)
    expect(cat, "로그인 후 /api/auth/me 200", a.get("/api/auth/me"), 200)
    csrf = a.get("/api/auth/csrf").json()["csrf_token"]
    body = {"period_start": P, "reason": "a"}
    expect(cat, "CSRF 누락 POST 점검요청 403 CSRF_INVALID",
           a.post("/api/stations/01167/requests", json=body), 403, "CSRF_INVALID")
    expect(cat, "CSRF 불일치 POST 403 CSRF_INVALID",
           a.post("/api/stations/01167/requests", json=body, headers={"X-CSRF-Token": csrf + "x"}), 403, "CSRF_INVALID")

    # refresh 회전
    old_access, old_refresh = cookie(a, "session_token"), cookie(a, "refresh_token")
    r = a.post("/api/auth/refresh")
    expect(cat, "refresh 200", r, 200)
    new_access, new_refresh = cookie(a, "session_token"), cookie(a, "refresh_token")
    check(cat, "refresh 후 ACCESS·REFRESH 교체", bool(new_access and new_refresh and new_access != old_access and new_refresh != old_refresh))
    expect(cat, "refresh 후 새 토큰 /me 200", a.get("/api/auth/me"), 200)
    with api.anon() as b:
        expect(cat, "회전 전 ACCESS 재사용 401", b.get("/api/auth/me", headers={"Cookie": f"session_token={old_access}"}), 401, "AUTH_REQUIRED")
    csrf2 = a.get("/api/auth/csrf").json()["csrf_token"]
    check(cat, "refresh 로 CSRF 토큰 유지", csrf2 == csrf)
    # ACCESS 만료 → TOKEN_EXPIRED → refresh 로 회복
    h = hashlib.sha256(new_access.encode()).hexdigest()
    qc.sql("UPDATE auth_tokens SET expires_at = expires_at - INTERVAL 1 DAY WHERE token_hash=:h", h=h)
    expect(cat, "만료 ACCESS 401 TOKEN_EXPIRED", a.get("/api/auth/me"), 401, "TOKEN_EXPIRED")
    expect(cat, "만료 후 refresh 200", a.post("/api/auth/refresh"), 200)
    expect(cat, "refresh 후 /me 200", a.get("/api/auth/me"), 200)
    # 이미 사용한 REFRESH 재사용 → 세션 폐기
    with api.anon() as b:
        expect(cat, "사용된 REFRESH 재사용 401 SESSION_EXPIRED",
               b.post("/api/auth/refresh", headers={"Cookie": f"refresh_token={old_refresh}"}), 401, "SESSION_EXPIRED")
    expect(cat, "재사용 감지 후 기존 세션 401", a.get("/api/auth/me"), 401)
    with api.anon() as b:
        expect(cat, "refresh 쿠키 없음 401 SESSION_EXPIRED", b.post("/api/auth/refresh"), 401, "SESSION_EXPIRED")
    # 로그아웃
    c = api.login(accs["USER"])
    expect(cat, "로그아웃 CSRF 누락 403", c.post("/api/auth/logout", headers={"X-CSRF-Token": ""}), 403, "CSRF_INVALID")
    expect(cat, "로그아웃 204", c.post("/api/auth/logout"), 204)
    expect(cat, "로그아웃 후 401", c.get("/api/auth/me"), 401)
    a.close()
    c.close()


def scenario_permissions(api: Api, cl: dict[str, httpx.Client]) -> None:
    cat = "D 권한"
    S, M, A, U = "SUPER_ADMIN", "MID_ADMIN", "ADMIN", "USER"
    every = {S, M, A, U}
    put_body = {"status": "IN_REVIEW", "version": 1, "reason": None, "relocation_qty": None}
    req_body = {"period_start": P, "reason": "a"}
    # (이름, 함수, 허용 역할, 거부 역할별 code)
    cases = [
        ("POST uploads(파일 없음)", lambda c: upload(c, None), {S, M}, {A: "FUNCTION_FORBIDDEN", U: "MENU_FORBIDDEN"}),
        ("GET uploads/{id}", lambda c: c.get(f"{UP}/999999"), {S, M}, {A: "FUNCTION_FORBIDDEN", U: "MENU_FORBIDDEN"}),
        ("GET uploads/{id}/errors", lambda c: c.get(f"{UP}/999999/errors"), {S, M}, {A: "FUNCTION_FORBIDDEN", U: "MENU_FORBIDDEN"}),
        ("POST uploads/{id}/apply", lambda c: c.post(f"{UP}/999999/apply"), {S, M}, {A: "FUNCTION_FORBIDDEN", U: "MENU_FORBIDDEN"}),
        ("GET uploads/{id}/errors.csv", lambda c: c.get(f"{UP}/999999/errors.csv"), {S, M}, {A: "FUNCTION_FORBIDDEN", U: "MENU_FORBIDDEN"}),
        ("GET results/current", lambda c: c.get("/api/admin/results/current"), {S, M, A}, {U: "MENU_FORBIDDEN"}),
        ("GET results/rows", lambda c: c.get("/api/admin/results/rows"), {S, M, A}, {U: "MENU_FORBIDDEN"}),
        ("GET results/periods", lambda c: c.get("/api/results/periods"), every, {}),
        ("GET results/regions", lambda c: c.get("/api/results/regions"), every, {}),
        ("GET dashboard", lambda c: c.get("/api/dashboard"), every, {}),
        ("GET dashboard/compare", lambda c: c.get("/api/dashboard/compare"), every, {}),
        ("GET stations", lambda c: c.get("/api/stations"), every, {}),
        ("GET stations/{id}", lambda c: c.get("/api/stations/01167"), every, {}),
        ("POST stations/{id}/requests(결과 없음)", lambda c: c.post("/api/stations/01167/requests", json=req_body), every, {}),
        ("GET my/requests", lambda c: c.get("/api/my/requests"), every, {}),
        ("GET my/requests/{id}", lambda c: c.get("/api/my/requests/999999"), every, {}),
        ("GET admin/requests", lambda c: c.get("/api/admin/requests"), {S, M, A}, {U: "MENU_FORBIDDEN"}),
        ("GET admin/requests/{id}", lambda c: c.get("/api/admin/requests/999999"), {S, M, A}, {U: "MENU_FORBIDDEN"}),
        ("PUT admin/requests/{id}/status", lambda c: c.put("/api/admin/requests/999999/status", json=put_body), {S, M, A}, {U: "MENU_FORBIDDEN"}),
    ]
    with api.anon() as anon:
        for name, fn, _allow, _deny in cases:
            expect(cat, f"비로그인 {name} 401", fn(anon), 401, "AUTH_REQUIRED")
    for name, fn, allow, deny in cases:
        for role in [S, M, A, U]:
            r = fn(cl[role])
            if role in allow:
                check(cat, f"{role} {name} 허용", r.status_code not in (401, 403),
                      f"실제 {r.status_code} {code_of(r)}")
            else:
                expect(cat, f"{role} {name} 거부", r, 403, deny[role])
    # 변경 API CSRF 누락
    mid = cl[M]
    for name, fn in [
        ("POST uploads", lambda h: mid.post(UP, data={"result_kind": "station_hourly", "output_pin": "station_hourly"}, headers=h)),
        ("POST apply", lambda h: mid.post(f"{UP}/999999/apply", headers=h)),
        ("POST requests", lambda h: mid.post("/api/stations/01167/requests", json=req_body, headers=h)),
        ("PUT status", lambda h: mid.put("/api/admin/requests/999999/status", json=put_body, headers=h)),
    ]:
        expect(cat, f"CSRF 누락 {name} 403", fn({"X-CSRF-Token": ""}), 403, "CSRF_INVALID")


def scenario_no_result(cl: dict[str, httpx.Client]) -> None:
    cat = "D 분석"
    u, m = cl["USER"], cl["MID_ADMIN"]
    check(cat, "결과 없음 periods []", u.get("/api/results/periods").json() == [])
    check(cat, "결과 없음 regions []", u.get("/api/results/regions").json() == [])
    d = u.get("/api/dashboard").json()
    check(cat, "결과 없음 dashboard result null·has_rows false",
          d.get("result") is None and d.get("filter") is None and d.get("has_rows") is False and d.get("kpi") is None
          and d.get("hourly") == [] and d.get("ranking") == [], str(d))
    r = u.get("/api/dashboard", params={"period_start": "2030-01-01 07:00:00"})
    check(cat, "결과 없음 + period_start 지정 → 200 result null", r.status_code == 200 and r.json().get("result") is None, r.text[:200])
    r = u.get("/api/dashboard/compare")
    check(cat, "결과 없음 compare result null", r.status_code == 200 and r.json().get("result") is None, r.text[:200])
    r = u.get("/api/stations")
    check(cat, "결과 없음 stations result null·items []",
          r.status_code == 200 and r.json().get("result") is None and r.json().get("items") == [], r.text[:200])
    r = u.get("/api/stations/01167")
    check(cat, "결과 없음 station 상세 result null", r.status_code == 200 and r.json().get("result") is None, r.text[:200])
    check(cat, "결과 없음 admin current []", m.get("/api/admin/results/current").json() == [])
    r = m.get("/api/admin/results/rows").json()
    check(cat, "결과 없음 admin rows result null", r.get("result") is None and r.get("items") == [] and r.get("total") == 0)


def scenario_upload(cl: dict[str, httpx.Client], upload_dir: str, tmp: Path) -> dict:
    cat = "D 업로드"
    m = cl["MID_ADMIN"]
    rdir = results_dir(upload_dir)
    n_uploads = lambda: qc.sql("SELECT COUNT(*) FROM result_uploads").scalar()  # noqa: E731

    # readMe 7.1 의 명령(make_test_xlsx CLI)으로 만든 파일을 업로드에 사용한다(출력은 임시 폴더)
    valid_path = tmp / "station_hourly.xlsx"
    p = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "tools" / "make_test_xlsx.py"), "--src", str(qc.SRC_CSV), "--out", str(valid_path)],
        cwd=str(BACKEND_DIR), capture_output=True, text=True, encoding="utf-8",
    )
    check(cat, "make_test_xlsx CLI 종료 0·생성 메시지", p.returncode == 0 and "생성:" in p.stdout, p.stdout + p.stderr)
    valid = valid_path.read_bytes()

    # ---- 파일 수준 400 (기록 없음)
    before = n_uploads()
    file_cases = [
        ("result_kind 누락", lambda: upload(m, valid, kind=None), "VALIDATION_ERROR"),
        ("result_kind 잘못", lambda: upload(m, valid, kind="other"), "VALIDATION_ERROR"),
        ("output_pin 잘못", lambda: upload(m, valid, pin="other"), "VALIDATION_ERROR"),
        ("파일 누락", lambda: upload(m, None), "VALIDATION_ERROR"),
        (".csv 확장자", lambda: upload(m, valid, name="station_hourly.csv"), "FILE_TYPE_NOT_ALLOWED"),
        ("0바이트", lambda: upload(m, b""), "FILE_EMPTY"),
        ("10MiB+1바이트", lambda: upload(m, b"\0" * (10 * 1024 * 1024 + 1)), "FILE_TOO_LARGE"),
        ("정확히 10MiB(크기 통과→읽기 실패)", lambda: upload(m, b"\0" * (10 * 1024 * 1024)), "FILE_UNREADABLE"),
        ("손상 파일", lambda: upload(m, b"PK\x03\x04broken" * 10), "FILE_UNREADABLE"),
        ("result 시트 없음", lambda: upload(m, xlsx("no_sheet", 5)), "SHEET_NOT_FOUND"),
        ("헤더 누락", lambda: upload(m, xlsx("missing_header", 5)), "HEADER_INVALID"),
        ("헤더만", lambda: upload(m, xlsx("header_only")), "NO_DATA_ROWS"),
        ("50,001행", lambda: upload(m, big_xlsx(50_001)), "TOO_MANY_ROWS"),
    ]
    for name, fn, code in file_cases:
        r = fn()
        expect(cat, f"파일 수준 400 {name} → {code}", r, 400, code)
        if name == "result_kind 잘못":
            errs = r.json().get("errors") or []
            check(cat, "result_kind 잘못 field·INVALID_CHOICE",
                  r.json().get("field") == "result_kind" and any(e.get("code") == "INVALID_CHOICE" for e in errs), r.text[:200])
        if name == "헤더 누락":
            errs = r.json().get("errors") or []
            check(cat, "헤더 누락 errors HEADER_MISSING hour_start",
                  any(e.get("code") == "HEADER_MISSING" and e.get("field") == "hour_start" for e in errs), r.text[:300])
    check(cat, "파일 수준 400 후 업로드 기록 없음", n_uploads() == before, f"{before}→{n_uploads()}")
    leftovers = [f.name for f in rdir.iterdir()] if rdir.exists() else []
    check(cat, "파일 수준 400 후 저장 파일 없음", leftovers == [], str(leftovers))

    # ---- 정상 미리보기
    r = upload(m, valid)
    expect(cat, "정상 미리보기 201", r, 201)
    pv = r.json()
    u1 = pv["upload_id"]
    check(cat, "미리보기 VALID·기간·6998행·10행·can_apply",
          pv["status"] == "VALID" and pv["period_start"] == P and pv["period_end"] == "2026-06-01 10:00:00"
          and pv["row_count"] == 6998 and len(pv["preview_rows"]) == 10 and pv["can_apply"] is True
          and pv["error_count"] == 0 and pv["active"] is None and isinstance(u1, str), str({k: pv[k] for k in pv if k != "preview_rows"})[:300])
    check(cat, "미리보기 첫 행 station_id 00102(앞자리 0)·값 문자열",
          pv["preview_rows"][0]["station_id"] == "00102" and pv["preview_rows"][0]["checkout_count"] == "12", str(pv["preview_rows"][0]))
    check(cat, "미리보기 경고 없음(raw_stations 적재)", pv["warnings"] == [], str(pv["warnings"]))
    check(cat, "미리보기 expires_at = uploaded_at+24h", pv.get("expires_at", "")[11:] == pv["uploaded_at"][11:])
    check(cat, "미리보기 후 활성 결과 변화 없음", m.get("/api/admin/results/current").json() == [])
    check(cat, "VALID 파일 보관", (rdir / f"{u1}.xlsx").exists())
    r = m.get(f"{UP}/{u1}")
    check(cat, "GET uploads/{id} 200·preview 복원", r.status_code == 200 and r.json()["upload_id"] == u1 and len(r.json()["preview_rows"]) == 10)
    r = m.get(f"{UP}/{u1}/errors")
    check(cat, "VALID errors 페이지 total 0", r.status_code == 200 and r.json()["total"] == 0 and r.json()["items"] == [])
    r = m.get(f"{UP}/{u1}/errors.csv")
    check(cat, "오류 0건 CSV = BOM+헤더만",
          r.status_code == 200 and r.content == "﻿upload_id,row_no,column,code,message\r\n".encode(), repr(r.content[:80]))
    check(cat, "CSV Content-Type·Content-Disposition",
          r.headers.get("content-type", "").startswith("text/csv") and "charset=utf-8" in r.headers.get("content-type", "")
          and f'filename="station_hourly_errors_{u1}.csv"' in r.headers.get("content-disposition", ""),
          f"{r.headers.get('content-type')} / {r.headers.get('content-disposition')}")
    expect(cat, "없는 업로드 GET 404", m.get(f"{UP}/999999"), 404, "NOT_FOUND")
    expect(cat, "정수 아닌 upload_id 400", m.get(f"{UP}/abc"), 400, "VALIDATION_ERROR")

    # ---- 반영
    r = m.post(f"{UP}/{u1}/apply")
    expect(cat, "반영 200", r, 200)
    ap = r.json()
    check(cat, "반영 결과 APPLIED·active 정보",
          ap.get("result") == "APPLIED" and ap["active"]["upload_id"] == u1 and ap["active"]["row_count"] == 6998
          and ap["active"]["applied_by_login_id"] is not None, str(ap)[:300])
    check(cat, "station_hourly 6998행", qc.sql("SELECT COUNT(*) FROM station_hourly").scalar() == 6998)
    cur = m.get("/api/admin/results/current").json()
    check(cat, "current 1건", len(cur) == 1 and cur[0]["upload_id"] == u1, str(cur))
    check(cat, "APPLIED 파일 보관", (rdir / f"{u1}.xlsx").exists())
    expect(cat, "APPLIED 재반영 409 UPLOAD_STATE", m.post(f"{UP}/{u1}/apply"), 409, "UPLOAD_STATE")

    # ---- 같은 파일 재업로드 → ALREADY_APPLIED·행 재사용
    ids_before = tuple(qc.sql("SELECT MIN(id), MAX(id), COUNT(*) FROM station_hourly").one())
    time.sleep(1.1)
    r = upload(m, valid)
    pv2 = r.json()
    u2 = pv2["upload_id"]
    check(cat, "같은 파일 재미리보기 SAME_AS_ACTIVE·active",
          r.status_code == 201 and [w["code"] for w in pv2["warnings"]] == ["SAME_AS_ACTIVE"] and pv2["active"]["upload_id"] == u1,
          str(pv2.get("warnings")))
    r = m.post(f"{UP}/{u2}/apply")
    check(cat, "같은 파일 재반영 ALREADY_APPLIED", r.status_code == 200 and r.json().get("result") == "ALREADY_APPLIED"
          and r.json().get("message") == "이미 반영된 내용입니다. 현재 파일 정보만 바꿨습니다.", r.text[:200])
    ids_after = tuple(qc.sql("SELECT MIN(id), MAX(id), COUNT(*) FROM station_hourly").one())
    check(cat, "재반영 시 행 id 그대로(재사용)", ids_before == ids_after, f"{ids_before} → {ids_after}")
    cur = m.get("/api/admin/results/current").json()
    check(cat, "current upload_id·uploaded_at 새 값", cur[0]["upload_id"] == u2 and cur[0]["uploaded_at"] == pv2["uploaded_at"])
    row = qc.sql("SELECT status, file_deleted_at FROM result_uploads WHERE id=:i", i=int(u1)).one()
    check(cat, "이전 업로드 REPLACED·파일 삭제", row[0] == "REPLACED" and row[1] is not None and not (rdir / f"{u1}.xlsx").exists())
    reused = qc.sql("SELECT reused_rows, rows_upload_id FROM result_uploads u JOIN result_active a ON a.upload_id=u.id").one()
    check(cat, "reused_rows=1·rows_upload_id=첫 업로드", reused[0] == 1 and str(reused[1]) == u1, str(reused))

    # ---- 최신성(STALE)·내용 교체
    time.sleep(1.1)
    ua = upload(m, valid).json()["upload_id"]
    ub = upload(m, xlsx("changed")).json()["upload_id"]
    r = m.post(f"{UP}/{ub}/apply")
    check(cat, "내용 다른 파일 반영 APPLIED(reused false)", r.status_code == 200 and r.json()["result"] == "APPLIED"
          and qc.sql("SELECT reused_rows FROM result_uploads WHERE id=:i", i=int(ub)).scalar() == 0, r.text[:200])
    check(cat, "교체 후 행 수 6998·중복 없음", qc.sql("SELECT COUNT(*), COUNT(DISTINCT station_id, hour_start) FROM station_hourly").one() == (6998, 6998))
    r = m.post(f"{UP}/{ua}/apply")
    expect(cat, "먼저 올린 업로드 나중 반영 409 UPLOAD_STALE", r, 409, "UPLOAD_STALE")
    check(cat, "STALE 후 활성은 최신(B) 유지·A STALE·파일 삭제",
          m.get("/api/admin/results/current").json()[0]["upload_id"] == ub
          and qc.sql("SELECT status FROM result_uploads WHERE id=:i", i=int(ua)).scalar() == "STALE"
          and not (rdir / f"{ua}.xlsx").exists())
    # 원본 내용으로 복원(이후 분석 기대값용)
    uc = upload(m, valid).json()["upload_id"]
    r = m.post(f"{UP}/{uc}/apply")
    check(cat, "원본으로 재교체 APPLIED", r.status_code == 200 and r.json()["result"] == "APPLIED", r.text[:200])

    # ---- 행 오류 → 201 INVALID
    row_cases = [
        ("numeric_id", "NUMERIC_ID", 2, "station_id"),
        ("duplicate_key", "DUPLICATE_KEY", None, "station_id"),
        ("unknown_station", "STATION_NOT_FOUND", 2, "station_id"),
        ("net_mismatch", "NET_MISMATCH", 2, "net_outflow_count"),
        ("period_mixed", "PERIOD_MIXED", 3, None),
        ("bad_datetime", "INVALID_DATETIME", 2, "hour_start"),
        ("blank_required", "REQUIRED", 2, "station_name"),
        ("negative_count", "NEGATIVE_COUNT", 2, "return_count"),
        ("attr_conflict", "STATION_ATTR_CONFLICT", None, "capacity"),
        ("hour_out_of_period", "HOUR_OUT_OF_PERIOD", 2, "hour_start"),
        ("period_not_commute", "PERIOD_NOT_COMMUTE", 2, "period_start"),
    ]
    invalid_id = None
    for case, code, row_no, col in row_cases:
        r = upload(m, xlsx(case, 30))
        js = r.json()
        # 한 행에 여러 열 오류가 함께 나올 수 있으므로 기대 code 의 첫 오류를 본다(seq 순: 행 → 열 순서)
        e0 = next((e for e in js.get("errors") or [] if e.get("code") == code), {})
        ok = (r.status_code == 201 and js.get("status") == "INVALID" and js.get("can_apply") is False
              and e0.get("code") == code and (row_no is None or e0.get("row") == row_no) and (col is None or e0.get("column") == col))
        check(cat, f"행 오류 {case} → 201 INVALID {code}", ok, f"{r.status_code} {str(js.get('errors'))[:200]}")
        if case == "numeric_id":
            invalid_id = js["upload_id"]
            check(cat, "INVALID 파일 즉시 삭제", not (rdir / f"{invalid_id}.xlsx").exists())
    r = m.post(f"{UP}/{invalid_id}/apply")
    expect(cat, "INVALID 반영 400 UPLOAD_INVALID", r, 400, "UPLOAD_INVALID")
    check(cat, "UPLOAD_INVALID row·field", r.json().get("row") == 2 and r.json().get("field") == "station_id", r.text[:200])
    check(cat, "INVALID 반영 후 활성 그대로", m.get("/api/admin/results/current").json()[0]["upload_id"] == uc)
    r = m.get(f"{UP}/{invalid_id}/errors.csv")
    lines = r.content.decode("utf-8").split("\r\n")
    check(cat, "오류 CSV BOM·헤더·행", r.content.startswith(b"\xef\xbb\xbf") and lines[0] == "﻿upload_id,row_no,column,code,message"
          and lines[1].startswith(f"{invalid_id},2,station_id,NUMERIC_ID,") and lines[-1] == "", repr(lines[:3]))

    # ---- 50,000행(상한 이내, 키 중복 다수) → 오류 저장 상한·TRUNCATED
    r = upload(m, big_xlsx(50_000))
    js = r.json()
    check(cat, "50,000행 통과(TOO_MANY_ROWS 아님)·INVALID", r.status_code == 201 and js.get("row_count") == 50_000
          and js.get("status") == "INVALID", f"{r.status_code} {str(js)[:200]}")
    if r.status_code == 201:
        big_id = js["upload_id"]
        check(cat, "오류 50,000-6,998=43,002건·errors_truncated·errors 100건",
              js["error_count"] == 43_002 and js["errors_truncated"] is True and len(js["errors"]) == 100, f"{js['error_count']} {js['errors_truncated']}")
        check(cat, "오류 저장 상한 10,000건", qc.sql("SELECT COUNT(*) FROM result_upload_errors WHERE upload_id=:i", i=int(big_id)).scalar() == 10_000)
        lines = m.get(f"{UP}/{big_id}/errors.csv").content.decode("utf-8-sig").split("\r\n")
        check(cat, "CSV 10,000행 + TRUNCATED 줄", len(lines) == 10_003 and lines[-2] == f'{big_id},,,TRUNCATED,"오류가 33002건 더 있습니다."'
              or (len(lines) == 10_003 and ",TRUNCATED," in lines[-2]), repr(lines[-2]))
        r = m.get(f"{UP}/{big_id}/errors", params={"page": 2, "size": 5})
        check(cat, "errors 페이지 조회(page 2,size 5)", r.status_code == 200 and r.json()["total"] == 10_000 and len(r.json()["items"]) == 5)

    # ---- 만료
    ue = upload(m, valid).json()["upload_id"]
    qc.sql("UPDATE result_uploads SET uploaded_at = uploaded_at - INTERVAL 25 HOUR WHERE id=:i", i=int(ue))
    r = m.post(f"{UP}/{ue}/apply")
    expect(cat, "24시간 지난 VALID 반영 409 UPLOAD_EXPIRED", r, 409, "UPLOAD_EXPIRED")
    st = qc.sql("SELECT status, file_deleted_at FROM result_uploads WHERE id=:i", i=int(ue)).one()
    check(cat, "만료 처리 EXPIRED·파일 삭제", st[0] == "EXPIRED" and st[1] is not None and not (rdir / f"{ue}.xlsx").exists(), str(st))
    expect(cat, "EXPIRED 재반영 409 UPLOAD_STATE", m.post(f"{UP}/{ue}/apply"), 409, "UPLOAD_STATE")
    expect(cat, "없는 업로드 반영 404", m.post(f"{UP}/999999/apply"), 404, "NOT_FOUND")
    return {"active_upload": uc, "invalid_upload": invalid_id}


def scenario_rows(cl: dict[str, httpx.Client]) -> None:
    cat = "D 분석"
    a = cl["ADMIN"]
    r = a.get("/api/admin/results/rows").json()
    check(cat, "rows total 6998·result 정보", r["total"] == 6998 and r["result"]["period_start"] == P and r["size"] == 20)
    r = a.get("/api/admin/results/rows", params={"station_id": "01167"}).json()
    check(cat, "rows station_id 필터 3행", r["total"] == 3 and all(i["station_id"] == "01167" for i in r["items"]))
    r = a.get("/api/admin/results/rows", params={"sort": "net_outflow_count,desc", "hour": "07"}).json()
    check(cat, "rows 정렬 net desc + hour 07 → 01167 34", r["items"][0]["station_id"] == "01167" and r["items"][0]["net_outflow_count"] == 34, str(r["items"][:1]))
    expect(cat, "rows sort 허용 외 400", a.get("/api/admin/results/rows", params={"sort": "reason,asc"}), 400, "VALIDATION_ERROR")
    expect(cat, "rows period_start 활성 아님 400", a.get("/api/admin/results/rows", params={"period_start": "2026-06-02 07:00:00"}), 400, "VALIDATION_ERROR")


def scenario_analytics(cl: dict[str, httpx.Client]) -> None:
    cat = "D 분석"
    u = cl["USER"]
    r = u.get("/api/results/periods").json()
    check(cat, "periods 1건", len(r) == 1 and r[0]["period_start"] == P and r[0]["period_end"] == "2026-06-01 10:00:00", str(r))
    r = u.get("/api/results/regions").json()
    check(cat, "regions 25개·오름차순", len(r) == 25 and [x["region_id"] for x in r] == sorted(x["region_id"] for x in r))
    d = u.get("/api/dashboard").json()
    k = d["kpi"]
    check(cat, "dashboard KPI 25000/1306/23694/2643/300",
          (k["checkout_count"], k["net_outflow_count"], k["return_count"], k["station_count"], k["candidate_count"]) == (25000, 1306, 23694, 2643, 300), str(k))
    check(cat, "dashboard hourly 3개 값",
          [(h["checkout_count"], h["return_count"], h["net_outflow_count"]) for h in d["hourly"]]
          == [(8661, 6799, 1862), (11125, 11408, -283), (5214, 5487, -273)], str(d["hourly"]))
    check(cat, "ranking 10개·1위 01167 +52", len(d["ranking"]) == 10 and d["ranking"][0]["station_id"] == "01167"
          and d["ranking"][0]["net_outflow_count"] == 52 and d["ranking"][0]["rank"] == 1)
    rk = u.get("/api/dashboard", params={"top": 50}).json()["ranking"]
    ordered = all((rk[i]["net_outflow_count"], -int(rk[i]["station_id"])) >= (rk[i + 1]["net_outflow_count"], -int(rk[i + 1]["station_id"])) for i in range(len(rk) - 1))
    check(cat, "ranking top 50·순유출 desc·동률 station_id asc", len(rk) == 50 and ordered and [x["rank"] for x in rk] == list(range(1, 51)))
    expect(cat, "top 51 → 400", u.get("/api/dashboard", params={"top": 51}), 400)
    d = u.get("/api/dashboard", params={"hour": "07"}).json()
    check(cat, "hour=07 KPI 8661/1862·후보 83·hourly 1개",
          d["kpi"]["checkout_count"] == 8661 and d["kpi"]["net_outflow_count"] == 1862 and d["kpi"]["candidate_count"] == 83
          and len(d["hourly"]) == 1 and d["filter"]["hour"] == "07", str(d["kpi"]))
    exp = qc.sql("SELECT SUM(checkout_count), SUM(net_outflow_count), COUNT(DISTINCT station_id) FROM station_hourly WHERE region_id='강서구'").one()
    d = u.get("/api/dashboard", params={"region_id": "강서구"}).json()
    check(cat, "region 강서구 KPI·순위 같은 조건",
          (d["kpi"]["checkout_count"], d["kpi"]["net_outflow_count"], d["kpi"]["station_count"]) == tuple(int(x) for x in exp)
          and all(x["region_id"] == "강서구" for x in d["ranking"]), f"{d['kpi']} vs {exp}")
    d = u.get("/api/dashboard", params={"station_id": "99999"}).json()
    check(cat, "없는 대여소 필터 has_rows false·kpi null", d["has_rows"] is False and d["kpi"] is None and d["hourly"] == [] and d["result"] is not None)
    # 시간대 하나에만 행이 없는 대여소
    sid, hours = qc.sql(
        "SELECT station_id, GROUP_CONCAT(HOUR(hour_start)) FROM station_hourly GROUP BY station_id HAVING COUNT(*)=1 ORDER BY station_id LIMIT 1"
    ).one()
    missing = next(h for h in ("07", "08", "09") if int(h) != int(hours))
    d = u.get("/api/dashboard", params={"station_id": sid, "hour": missing}).json()
    check(cat, "선택 시간대만 행 없음 → has_rows true·값 0", d["has_rows"] is True and d["kpi"]["checkout_count"] == 0
          and d["hourly"][0]["net_outflow_count"] == 0, str(d.get("kpi")))
    d = u.get("/api/dashboard", params={"station_id": sid}).json()
    check(cat, "없는 시간대 0 채움(hourly 3개)", len(d["hourly"]) == 3 and sum(1 for h in d["hourly"] if h["checkout_count"] == 0 and h["return_count"] == 0) >= 2)
    for name, params, code in [
        ("hour=10", {"hour": "10"}, "INVALID_CHOICE"),
        ("period_start 형식", {"period_start": "2026-06-01T07:00:00"}, "INVALID_DATETIME"),
        ("period_start 활성 아님", {"period_start": "2026-06-02 07:00:00"}, "PERIOD_NOT_FOUND"),
    ]:
        r = u.get("/api/dashboard", params=params)
        js = r.json()
        got = [e.get("code") for e in js.get("errors") or []] + [js.get("code")]
        check(cat, f"dashboard 필터 400 {name} ({code})", r.status_code == 400 and code in got, r.text[:200])
    # compare
    c = u.get("/api/dashboard/compare").json()
    check(cat, "compare 기본 1862 vs -283 diff -2145", c["base"]["value"] == 1862 and c["compare"]["value"] == -283 and c["diff"] == -2145
          and c["unit"] == "건" and c["metric"] == "net_outflow_count", str(c)[:200])
    for name, params, code in [
        ("같은 값", {"base_hour_start": P, "compare_hour_start": P}, "SAME_PERIOD"),
        ("정각 아님", {"base_hour_start": "2026-06-01 07:30:00"}, "INVALID_HOUR"),
        ("범위 밖", {"base_hour_start": "2026-06-01 10:00:00"}, "PERIOD_NOT_FOUND"),
        ("형식 오류", {"compare_hour_start": "2026-06-01 8:00"}, "INVALID_DATETIME"),
    ]:
        r = u.get("/api/dashboard/compare", params=params)
        js = r.json()
        got = [e.get("code") for e in js.get("errors") or []] + [js.get("code")]
        check(cat, f"compare 400 {name} ({code})", r.status_code == 400 and code in got, r.text[:200])
    # stations
    s = u.get("/api/stations").json()
    check(cat, "stations total 2643·기본 순유출 desc 첫 01167·threshold 10",
          s["total"] == 2643 and s["items"][0]["station_id"] == "01167" and s["threshold"] == 10 and s["items"][0]["is_candidate"] is True)
    s = u.get("/api/stations", params={"candidate_only": "true", "size": 100}).json()
    check(cat, "candidate_only=true total 300", s["total"] == 300 and all(i["net_outflow_count"] >= 10 for i in s["items"]))
    expect(cat, "candidate_only=yes 400", u.get("/api/stations", params={"candidate_only": "yes"}), 400)
    expect(cat, "stations sort 허용 외 400", u.get("/api/stations", params={"sort": "hour_start,asc"}), 400)
    s = u.get("/api/stations", params={"station_name": "마곡수명산"}).json()
    check(cat, "station_name 부분 일치", s["total"] >= 1 and all("마곡수명산" in i["station_name"] for i in s["items"]))
    s = u.get("/api/stations", params={"page": 3, "size": 10, "sort": "station_id,asc"}).json()
    check(cat, "stations 페이지·정렬 station_id asc", len(s["items"]) == 10 and s["page"] == 3
          and [i["station_id"] for i in s["items"]] == sorted(i["station_id"] for i in s["items"]))
    # 상세
    d = u.get("/api/stations/01167").json()
    check(cat, "상세 01167 totals 61/9/52·hourly 3·후보",
          (d["totals"]["checkout_count"], d["totals"]["return_count"], d["totals"]["net_outflow_count"]) == (61, 9, 52)
          and len(d["hourly"]) == 3 and d["is_candidate"] is True and d["can_request"] is True, str(d)[:300])
    check(cat, "candidate_reason 형식", d["candidate_reason"] == "2026-06-01 07:00~10:00 순유출 합계 +52건이 점검 기준 +10건 이상입니다.", str(d["candidate_reason"]))
    d = u.get(f"/api/stations/{sid}").json()
    check(cat, "시간대 행 없는 대여소 상세 0 채움", d["has_rows"] is True and len(d["hourly"]) == 3)
    d = u.get("/api/stations/99999").json()
    check(cat, "결과 없는 대여소 상세 200 has_rows false", d["has_rows"] is False and d["station"] is None and d["totals"] is None
          and d["hourly"] == [] and d["is_candidate"] is False and d["candidate_reason"] is None)
    expect(cat, "station_id 21자 400", u.get("/api/stations/" + "1" * 21), 400)
    d = u.get("/api/stations/01167", params={"hour": "09"}).json()
    check(cat, "상세 hour=09 기준 totals 5/2/3·후보 아님", d["totals"]["net_outflow_count"] == 3 and d["is_candidate"] is False
          and d["candidate_reason"] is None, str(d.get("totals")))


def scenario_requests(cl: dict[str, httpx.Client], accs: dict) -> None:
    cat = "D 점검요청"
    u, a, mid = cl["USER"], cl["ADMIN"], cl["MID_ADMIN"]
    url = "/api/stations/01167/requests"
    r = u.post(url, json={"period_start": P, "reason": "출근 시간 순유출이 큽니다."})
    expect(cat, "등록 201", r, 201)
    rq = r.json()
    rid = rq["id"]
    check(cat, "등록 RECEIVED·version 1·사본 값·CREATE 이력",
          rq["status"] == "RECEIVED" and rq["version"] == 1 and rq["net_outflow_count"] == 52 and rq["station_name"]
          and rq["period_end"] == "2026-06-01 10:00:00" and [l["action"] for l in rq["logs"]] == ["CREATE"], str(rq)[:300])
    check(cat, "open_key=1", qc.sql("SELECT open_key FROM inspection_requests WHERE id=:i", i=int(rid)).scalar() == 1)
    expect(cat, "중복 409 DUPLICATE_REQUEST", u.post(url, json={"period_start": P, "reason": "다시"}), 409, "DUPLICATE_REQUEST")
    expect(cat, "사유 공백 400", u.post(url, json={"period_start": P, "reason": "   "}), 400, "VALIDATION_ERROR")
    expect(cat, "사유 501자 400", u.post(url, json={"period_start": P, "reason": "가" * 501}), 400, "VALIDATION_ERROR")
    expect(cat, "추가 필드 400", u.post(url, json={"period_start": P, "reason": "a", "x": 1}), 400, "VALIDATION_ERROR")
    expect(cat, "활성 아닌 기간 400", u.post(url, json={"period_start": "2026-06-02 07:00:00", "reason": "a"}), 400, "VALIDATION_ERROR")
    expect(cat, "결과에 없는 대여소 404", u.post("/api/stations/99999/requests", json={"period_start": P, "reason": "a"}), 404, "NOT_FOUND")
    d = u.get("/api/stations/01167").json()
    check(cat, "등록 후 상세 can_request false·my_requests 1", d["can_request"] is False and len(d["my_requests"]) == 1)
    r = a.post(url, json={"period_start": P, "reason": "관리자도 요청"})
    expect(cat, "다른 사용자 같은 대여소 201", r, 201)
    rid_a = r.json()["id"]
    # 내 요청
    my = u.get("/api/my/requests").json()
    check(cat, "내 목록 본인 것만 1건", my["total"] == 1 and my["items"][0]["id"] == rid)
    expect(cat, "타인 요청 상세 403 FORBIDDEN", u.get(f"/api/my/requests/{rid_a}"), 403, "FORBIDDEN")
    expect(cat, "없는 요청 404", u.get("/api/my/requests/999999"), 404, "NOT_FOUND")
    expect(cat, "my status 필터 잘못 400", u.get("/api/my/requests", params={"status": "X"}), 400)
    # 관리자 목록·필터
    lst = a.get("/api/admin/requests").json()
    check(cat, "관리자 목록 전체 2건·요청자 정보", lst["total"] == 2 and all(i["requester_login_id"] for i in lst["items"]))
    check(cat, "관리자 목록 requester 필터", a.get("/api/admin/requests", params={"requester": accs["USER"]["login_id"]}).json()["total"] == 1)
    check(cat, "관리자 목록 status·station_id·region_id 필터",
          a.get("/api/admin/requests", params={"status": "RECEIVED", "station_id": "01167", "region_id": "강서구"}).json()["total"] == 2
          and a.get("/api/admin/requests", params={"status": "DONE"}).json()["total"] == 0)
    check(cat, "관리자 목록 station_name 부분·기간 필터",
          a.get("/api/admin/requests", params={"station_name": "마곡"}).json()["total"] == 2
          and a.get("/api/admin/requests", params={"requested_from": "2000-01-01 00:00:00", "requested_to": "2000-01-02 00:00:00"}).json()["total"] == 0)
    expect(cat, "관리자 목록 status 잘못 400", a.get("/api/admin/requests", params={"status": "NOPE"}), 400)
    det = a.get(f"/api/admin/requests/{rid}").json()
    check(cat, "관리자 상세 allowed_next·current_metrics",
          det["allowed_next"] == ["IN_REVIEW"] and det["current_metrics"] == {"checkout_count": 61, "return_count": 9, "net_outflow_count": 52}, str(det)[:300])
    put = lambda body, c=a, i=rid: c.put(f"/api/admin/requests/{i}/status", json=body)  # noqa: E731
    r = put({"status": "DONE", "version": 1, "reason": "x", "relocation_qty": None})
    expect(cat, "RECEIVED→DONE 409 INVALID_TRANSITION", r, 409, "INVALID_TRANSITION")
    check(cat, "INVALID_TRANSITION current 포함", (r.json().get("current") or {}).get("status") == "RECEIVED", r.text[:200])
    expect(cat, "같은 상태 RECEIVED→RECEIVED 409", put({"status": "RECEIVED", "version": 1, "reason": None, "relocation_qty": None}), 409, "INVALID_TRANSITION")
    r = put({"status": "IN_REVIEW", "version": 1, "reason": None, "relocation_qty": None})
    check(cat, "RECEIVED→IN_REVIEW 200 version 2·handled", r.status_code == 200 and r.json()["version"] == 2 and r.json()["status"] == "IN_REVIEW"
          and r.json()["handled_by_login_id"] == accs["ADMIN"]["login_id"], r.text[:200])
    r = put({"status": "DONE", "version": 1, "reason": "늦은 처리", "relocation_qty": None}, c=mid)
    expect(cat, "version 불일치 409 VERSION_CONFLICT", r, 409, "VERSION_CONFLICT")
    cur = r.json().get("current") or {}
    check(cat, "VERSION_CONFLICT current{status,version,handled_by_login_id,handled_at}",
          cur.get("status") == "IN_REVIEW" and cur.get("version") == 2 and cur.get("handled_by_login_id") == accs["ADMIN"]["login_id"]
          and cur.get("handled_at"), str(cur))
    expect(cat, "DONE 사유 null 400", put({"status": "DONE", "version": 2, "reason": None, "relocation_qty": None}), 400, "VALIDATION_ERROR")
    r = put({"status": "ON_HOLD", "version": 2, "reason": "   ", "relocation_qty": None})
    check(cat, "ON_HOLD 사유 공백 400 field reason", r.status_code == 400 and r.json().get("field") == "reason", r.text[:200])
    expect(cat, "relocation_qty -1 400", put({"status": "ON_HOLD", "version": 2, "reason": "보류", "relocation_qty": -1}), 400)
    expect(cat, "relocation_qty 1000 400", put({"status": "ON_HOLD", "version": 2, "reason": "보류", "relocation_qty": 1000}), 400)
    expect(cat, "version 0 400", put({"status": "ON_HOLD", "version": 0, "reason": "보류", "relocation_qty": 1}), 400)
    r = put({"status": "ON_HOLD", "version": 2, "reason": "보류", "relocation_qty": 999})
    check(cat, "IN_REVIEW→ON_HOLD qty 999 200", r.status_code == 200 and r.json()["relocation_qty"] == 999 and r.json()["version"] == 3, r.text[:200])
    r = put({"status": "IN_REVIEW", "version": 3, "reason": None, "relocation_qty": None})
    check(cat, "relocation_qty null 이면 기존 값 유지", r.status_code == 200 and r.json()["relocation_qty"] == 999, r.text[:200])
    r = put({"status": "DONE", "version": 4, "reason": "완료", "relocation_qty": 0}, c=mid)
    check(cat, "IN_REVIEW→DONE 200·qty 0·open_key NULL", r.status_code == 200 and r.json()["status"] == "DONE" and r.json()["relocation_qty"] == 0
          and r.json()["allowed_next"] == []
          and qc.sql("SELECT open_key FROM inspection_requests WHERE id=:i", i=int(rid)).scalar() is None, r.text[:200])
    for to in ("RECEIVED", "IN_REVIEW", "ON_HOLD"):
        expect(cat, f"DONE→{to} 409 INVALID_TRANSITION", put({"status": to, "version": 5, "reason": "x", "relocation_qty": None}), 409, "INVALID_TRANSITION")
    expect(cat, "없는 요청 PUT 404", put({"status": "IN_REVIEW", "version": 1, "reason": None, "relocation_qty": None}, i="999999"), 404, "NOT_FOUND")
    expect(cat, "정수 아닌 req_id 400", put({"status": "IN_REVIEW", "version": 1, "reason": None, "relocation_qty": None}, i="abc"), 400)
    logs = qc.sql("SELECT action, from_status, to_status, version_after FROM inspection_request_logs WHERE request_id=:i ORDER BY id", i=int(rid)).all()
    check(cat, "이력 5행(CREATE+STATUS 4)", [tuple(x) for x in logs] == [
        ("CREATE", None, "RECEIVED", 1), ("STATUS", "RECEIVED", "IN_REVIEW", 2), ("STATUS", "IN_REVIEW", "ON_HOLD", 3),
        ("STATUS", "ON_HOLD", "IN_REVIEW", 4), ("STATUS", "IN_REVIEW", "DONE", 5)], str(logs))
    md = u.get(f"/api/my/requests/{rid}").json()
    check(cat, "사용자 상세 이력에 처리자 login_id 없음", len(md["logs"]) == 5 and all("actor_login_id" not in l for l in md["logs"])
          and md["status"] == "DONE" and md["relocation_qty"] == 0)
    expect(cat, "DONE 후 같은 대여소 재등록 201", u.post(url, json={"period_start": P, "reason": "재요청"}), 201)


def scenario_cli(upload_dir: str, m: httpx.Client) -> None:
    cat = "D CLI"
    rdir = results_dir(upload_dir)
    old = time.time() - 25 * 3600
    # 24시간 지난 VALID 업로드, 오래된 .part·고아 파일, APPLIED 파일(오래돼도 유지)
    uv = upload(m, xlsx("valid", 5)).json()["upload_id"]
    qc.sql("UPDATE result_uploads SET uploaded_at = uploaded_at - INTERVAL 25 HOUR WHERE id=:i", i=int(uv))
    for name in ("999001.part", "999002.xlsx"):
        (rdir / name).write_bytes(b"x")
        os.utime(rdir / name, (old, old))
    (rdir / "999003.xlsx").write_bytes(b"x")  # 최근 고아 파일 → 유지
    applied = qc.sql("SELECT upload_id FROM result_active").scalar()
    os.utime(rdir / f"{applied}.xlsx", (old, old))
    p = subprocess.run((["uv", "run", "python"] if shutil.which("uv") else [sys.executable]) + ["-m", "app.cli", "cleanup-uploads"], cwd=str(BACKEND_DIR),
                       env=qc.server_env(upload_dir), capture_output=True, text=True, encoding="utf-8")
    check(cat, "cleanup-uploads 종료 0·출력 형식",
          p.returncode == 0 and re.search(r"정리 완료: 만료 \d+건, 파일 삭제 재시도 \d+건, 임시·고아 파일 \d+건", p.stdout) is not None,
          (p.stdout + p.stderr)[-300:])
    mm = re.search(r"만료 (\d+)건, 파일 삭제 재시도 (\d+)건, 임시·고아 파일 (\d+)건", p.stdout)
    check(cat, "만료 1건·고아 2건", bool(mm) and mm.group(1) == "1" and mm.group(3) == "2", p.stdout.strip())
    st = qc.sql("SELECT status, file_deleted_at FROM result_uploads WHERE id=:i", i=int(uv)).one()
    check(cat, "VALID 24h → EXPIRED·파일 삭제", st[0] == "EXPIRED" and st[1] is not None and not (rdir / f"{uv}.xlsx").exists())
    check(cat, "오래된 .part·고아 삭제, 최근 고아 유지", not (rdir / "999001.part").exists() and not (rdir / "999002.xlsx").exists()
          and (rdir / "999003.xlsx").exists())
    check(cat, "APPLIED 파일 유지", (rdir / f"{applied}.xlsx").exists())
    (rdir / "999003.xlsx").unlink()
    check(cat, "CLI가 테스트 DB 사용(개발 DB 무접속 확인: 만료 대상이 테스트 DB 행)", st[0] == "EXPIRED")


def print_table() -> int:
    cats: dict[str, list[int]] = {}
    for cat, _n, ok, _d in RESULTS:
        cats.setdefault(cat, [0, 0])[0 if ok else 1] += 1
    print("\n=== 요약 ===")
    print("| 분류 | 통과 | 실패 |\n|---|---|---|")
    for cat, (p, f) in cats.items():
        print(f"| {cat} | {p} | {f} |")
    fails = [(c, n, d) for c, n, ok, d in RESULTS if not ok]
    print(f"\n전체 {len(RESULTS)}건, 통과 {len(RESULTS) - len(fails)}, 실패 {len(fails)}")
    for c, n, d in fails:
        print(f"  FAIL {c} | {n} | {d}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve-only", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--upload-dir", default=qc.DEFAULT_UPLOAD_DIR)
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("--keep-server", action="store_true")
    args = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="qa_api_"))
    log_path = tmp / "uvicorn.log"
    qc.test_db_url()  # 개발 DB 가드
    if args.serve_only:
        proc = qc.start_server(args.port, args.upload_dir, log_path)
        print(f"서버 준비: http://127.0.0.1:{args.port} (테스트 DB {qc.test_db_name()}, 로그 {log_path})", flush=True)
        try:
            proc.wait()
        except KeyboardInterrupt:
            qc.stop_server(proc)
        return 0

    if not args.no_reset:
        print("테스트 DB 초기화(downgrade base → upgrade head)·원본 대여소 적재…", flush=True)
        qc.reset_test_db()
        rdir = results_dir(args.upload_dir)
        if rdir.exists():
            for f in rdir.iterdir():
                f.unlink()
    print(f"리비전: {qc.current_revision()}")
    accs = qc.create_accounts("qa")
    proc = qc.start_server(args.port, args.upload_dir, log_path)
    api = Api(f"http://127.0.0.1:{args.port}")
    try:
        scenario_openapi(api)
        scenario_auth(api, accs)
        cl = {role: api.login(acc) for role, acc in accs.items()}
        scenario_permissions(api, cl)
        scenario_no_result(cl)
        scenario_upload(cl, args.upload_dir, tmp)
        scenario_rows(cl)
        scenario_analytics(cl)
        scenario_requests(cl, accs)
        scenario_cli(args.upload_dir, cl["MID_ADMIN"])
    finally:
        if not args.keep_server:
            qc.stop_server(proc)
        errors_in_log = [ln for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines() if "Traceback" in ln or " 500 " in ln]
        print(f"서버 로그 {log_path}: Traceback/500 줄 {len(errors_in_log)}건")
    return print_table()


if __name__ == "__main__":
    sys.exit(main())
