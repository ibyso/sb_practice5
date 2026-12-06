"""0006 스키마 대조 (ROADMAP 6.3 B, D-066).

실행: cd backend && PYTHONPATH=. uv run python ../tools/qa/qa_schema.py [--roundtrip] [--no-dev]

- docs/12_table_spec.md 7절(0006 테이블 6개)의 컬럼·자료형·필수(NULL)·키 이름(PK/IX/UQ/FK)을 읽어
  information_schema 와 대조한다.
- 대상: 테스트 DB(쓰기 가능) + 개발 DB(조회 전용, --no-dev 면 생략). 개발 DB 에는 SELECT 만 한다.
- --roundtrip: 테스트 DB 에서 alembic downgrade base → (남은 테이블 확인) → upgrade head 를 먼저 수행한다.
- 접속 정보는 출력하지 않는다. 종료 코드: 모두 일치 0, 불일치 1.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import make_url, text  # noqa: E402

import qa_common as qc  # noqa: E402
from app.core.db import make_engine  # noqa: E402
from app.core.settings import PROJECT_ROOT, get_settings  # noqa: E402

TABLES = [
    "result_uploads",
    "result_upload_errors",
    "result_active",
    "station_hourly",
    "inspection_requests",
    "inspection_request_logs",
]


def parse_doc() -> dict[str, dict]:
    """docs/12 7절 표 → {table: {cols: {name: (type, nullable)}, keys: set(names)}}"""
    doc = (PROJECT_ROOT / "docs" / "12_table_spec.md").read_text(encoding="utf-8")
    sec = doc.split("## 7. 전처리 결과", 1)[1].split("## 8.", 1)[0]
    out: dict[str, dict] = {}
    for block in re.split(r"\n### 7\.\d+ ", sec)[1:]:
        table = re.match(r"`(\w+)`", block).group(1)
        cols: dict[str, tuple[str, bool]] = {}
        keys: set[str] = set()
        for line in block.splitlines():
            m = re.match(r"^\|\s*(\w+)\s*\|\s*([^|]+?)\s*\|\s*([YN])\s*\|\s*([^|]*?)\s*\|", line)
            if not m:
                continue
            name, typ, req, key = m.groups()
            typ = typ.strip().split(" (")[0].replace(" AUTO_INCREMENT", "")
            cols[name] = (typ, req == "N")
            keys.update(re.findall(r"(?:IX|UQ) `(\w+)`", key))
            keys.update(re.findall(r"\(`(fk_\w+)`\)", key))
            if "PK" in key:
                keys.add("PRIMARY")
        out[table] = {"cols": cols, "keys": keys}
    return out


def norm_type(column_type: str) -> str:
    t = column_type.upper()
    return {"BIGINT(20)": "BIGINT", "INT(11)": "INT", "SMALLINT(6)": "SMALLINT", "TINYINT(1)": "TINYINT(1)"}.get(t, t)


def read_db(url: str) -> dict[str, dict]:
    eng = make_engine(url)
    name = make_url(url).database
    out: dict[str, dict] = {}
    try:
        with eng.connect() as conn:
            for t in TABLES:
                cols = {
                    r.COLUMN_NAME: (norm_type(r.COLUMN_TYPE), r.IS_NULLABLE == "YES")
                    for r in conn.execute(
                        text(
                            "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS "
                            "WHERE TABLE_SCHEMA=:s AND TABLE_NAME=:t ORDER BY ORDINAL_POSITION"
                        ),
                        {"s": name, "t": t},
                    )
                }
                idx: dict[str, list[str]] = {}
                for r in conn.execute(
                    text(
                        "SELECT INDEX_NAME, COLUMN_NAME, NON_UNIQUE FROM information_schema.STATISTICS "
                        "WHERE TABLE_SCHEMA=:s AND TABLE_NAME=:t ORDER BY INDEX_NAME, SEQ_IN_INDEX"
                    ),
                    {"s": name, "t": t},
                ):
                    idx.setdefault(r.INDEX_NAME, []).append(r.COLUMN_NAME)
                fks = {
                    r.CONSTRAINT_NAME: f"{r.COLUMN_NAME}->{r.REFERENCED_TABLE_NAME}.{r.REFERENCED_COLUMN_NAME}"
                    for r in conn.execute(
                        text(
                            "SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME "
                            "FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=:s AND TABLE_NAME=:t "
                            "AND REFERENCED_TABLE_NAME IS NOT NULL"
                        ),
                        {"s": name, "t": t},
                    )
                }
                opts = conn.execute(
                    text(
                        "SELECT ENGINE, TABLE_COLLATION FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA=:s AND TABLE_NAME=:t"
                    ),
                    {"s": name, "t": t},
                ).first()
                out[t] = {"cols": cols, "idx": idx, "fks": fks, "opts": tuple(opts) if opts else None}
            out["_revision"] = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            out["_table_count"] = conn.execute(
                text("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=:s"), {"s": name}
            ).scalar()
    finally:
        eng.dispose()
    return out


def compare(label: str, doc: dict, db: dict) -> list[str]:
    problems: list[str] = []
    for t in TABLES:
        d, a = doc[t], db[t]
        if not a["cols"]:
            problems.append(f"{label} {t}: 테이블 없음")
            continue
        if list(d["cols"]) != list(a["cols"]):
            problems.append(f"{label} {t}: 컬럼 목록/순서 차이 doc={list(d['cols'])} db={list(a['cols'])}")
        for c, (typ, nullable) in d["cols"].items():
            if c not in a["cols"]:
                continue
            atyp, anull = a["cols"][c]
            if atyp != typ.upper():
                problems.append(f"{label} {t}.{c}: 타입 doc={typ} db={atyp}")
            if anull != nullable:
                problems.append(f"{label} {t}.{c}: NULL doc={nullable} db={anull}")
        db_keys = set(a["idx"]) | set(a["fks"])
        missing = d["keys"] - db_keys
        if missing:
            problems.append(f"{label} {t}: 문서의 키가 DB에 없음 {sorted(missing)}")
        extra_idx = set(a["idx"]) - d["keys"] - set(a["fks"])
        if extra_idx:
            problems.append(f"{label} {t}: 문서에 없는 인덱스 {sorted(extra_idx)}")
        if a["opts"] != ("InnoDB", "utf8mb4_unicode_ci"):
            problems.append(f"{label} {t}: 테이블 옵션 {a['opts']}")
    return problems


def roundtrip() -> None:
    from alembic import command

    cfg = qc.alembic_cfg()
    command.downgrade(cfg, "base")
    with qc.engine().connect() as conn:
        left = [r[0] for r in conn.execute(text("SHOW TABLES"))]
    print(f"downgrade base 후 남은 테이블: {left}")
    command.upgrade(cfg, "head")
    print(f"upgrade head 후 리비전: {qc.current_revision()}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roundtrip", action="store_true")
    ap.add_argument("--no-dev", action="store_true")
    args = ap.parse_args()
    if args.roundtrip:
        roundtrip()
    doc = parse_doc()
    print(f"docs/12 7절 테이블 {len(doc)}개, 컬럼 {sum(len(v['cols']) for v in doc.values())}개, "
          f"키 이름 {sum(len(v['keys']) for v in doc.values())}개")
    targets = [("테스트DB", qc.test_db_url())]
    if not args.no_dev and get_settings().database_url:
        targets.append(("개발DB(조회)", get_settings().database_url))
    all_problems: list[str] = []
    dbs = {}
    for label, url in targets:
        db = read_db(url)
        dbs[label] = db
        print(f"[{label}] 리비전 {db['_revision']}, 테이블 수 {db['_table_count']}")
        for t in TABLES:
            auto = sorted(set(db[t]["idx"]) - doc[t]["keys"])
            print(f"  {t}: 컬럼 {len(db[t]['cols'])}, 인덱스 {sorted(db[t]['idx'])}, FK {sorted(db[t]['fks'])}"
                  + (f" (문서 외: {auto})" if auto else ""))
        all_problems += compare(label, doc, db)
    if len(dbs) == 2:
        a, b = dbs.values()
        for t in TABLES:
            if a[t] != b[t]:
                all_problems.append(f"테스트DB와 개발DB의 {t} 정의가 다름")
    print("\n결과:", "일치" if not all_problems else f"불일치 {len(all_problems)}건")
    for p in all_problems:
        print("  -", p)
    return 0 if not all_problems else 1


if __name__ == "__main__":
    sys.exit(main())
