"""qa 스크립트 공통 도구 (ROADMAP 6.3 통합 재검증, D-066). 단독 실행하지 않는다.

- 테스트 DB(settings.test_database_url)만 사용한다. 개발 DB 와 이름이 같으면 즉시 중단한다.
- 접속 정보·비밀번호는 출력·저장하지 않는다. 계정 비밀번호는 실행마다 무작위로 만들어 메모리에만 둔다.
- qa_api.py · qa_browser.py 가 import 한다(실행 위치: backend/, PYTHONPATH=.).
"""

from __future__ import annotations

import importlib.util
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import make_url, text

from app.core import db as db_module
from app.core.settings import BACKEND_DIR, PROJECT_ROOT, get_settings

DATA_DIR = PROJECT_ROOT / "datas"
SRC_CSV = DATA_DIR / "station_hourly.csv"
DEFAULT_UPLOAD_DIR = "storage/qa_uploads"  # backend 기준 상대 경로(Git 제외 backend/storage/ 아래)
ROLES = ["SUPER_ADMIN", "MID_ADMIN", "ADMIN", "USER"]


def load_module(name: str, path: Path):
    """tools/ 아래 스크립트를 모듈로 불러온다."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_db_url() -> str:
    """테스트 DB URL 을 돌려준다(값은 출력하지 않음). 개발 DB 와 같으면 중단."""
    s = get_settings()
    url = s.test_database_url
    if not url:
        raise SystemExit("TEST_DATABASE_URL 이 설정되지 않았습니다.")
    if s.database_url and make_url(url).database == make_url(s.database_url).database:
        raise SystemExit("TEST_DATABASE_URL 이 개발 DB 와 같습니다. 중단합니다.")
    return url


def test_db_name() -> str:
    return make_url(test_db_url()).database or ""


def engine():
    """테스트 DB 엔진(앱 db 모듈도 테스트 DB 로 지정)."""
    return db_module.configure(test_db_url())


def upload_dir_abs(upload_dir: str) -> Path:
    p = Path(upload_dir)
    return p if p.is_absolute() else BACKEND_DIR / p


def server_env(upload_dir: str) -> dict[str, str]:
    """테스트 DB·qa 업로드 폴더로 앱을 띄우기 위한 환경변수(값은 출력 금지)."""
    env = dict(os.environ)
    env["DATABASE_URL"] = test_db_url()
    env["UPLOAD_DIR"] = str(upload_dir_abs(upload_dir))
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def alembic_cfg():
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["db_url"] = test_db_url()
    cfg.attributes["configure_logger"] = False
    return cfg


def current_revision() -> str | None:
    with engine().connect() as conn:
        row = conn.execute(text("SELECT version_num FROM alembic_version")).first()
        return row[0] if row else None


def reset_test_db(load_stations: bool = True) -> None:
    """테스트 DB 를 downgrade base → upgrade head 로 초기화하고 원본 대여소(master.csv)를 적재한다."""
    from alembic import command

    cfg = alembic_cfg()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    if load_stations:
        load_raw = load_module("load_raw", PROJECT_ROOT / "tools" / "load_raw.py")
        spec = next(s for s in load_raw.SPECS if s.kind == "STATIONS")
        res = load_raw.load_file(engine(), spec, DATA_DIR / "master.csv", replace=False)
        if res.status != "LOADED":
            raise SystemExit(f"원본 대여소 적재 실패: {res.status}")


def create_accounts(prefix: str = "qa") -> dict[str, dict]:
    """역할별 계정 4개를 테스트 DB 에 만든다. {role: {login_id, password, id}} (비밀번호는 메모리에만)."""
    from app.services.users import create_user

    engine()
    tag = secrets.token_hex(3)
    short = {"SUPER_ADMIN": "sup", "MID_ADMIN": "mid", "ADMIN": "adm", "USER": "usr"}
    out: dict[str, dict] = {}
    for role in ROLES:
        login_id = f"{prefix}{short[role]}_{tag}"
        password = secrets.token_urlsafe(18)
        session = db_module.new_session()
        try:
            user = create_user(
                session,
                login_id=login_id,
                display_name=f"QA {short[role]}",
                email=f"{login_id}@example.com",
                phone=None,
                password=password,
                signup_source="SEED",
                role_code=role,
            )
            session.commit()
            out[role] = {"login_id": login_id, "password": password, "id": user.id}
        finally:
            session.close()
    return out


def sql(statement: str, **params):
    with engine().begin() as conn:
        return conn.execute(text(statement), params)


def port_open(port: int) -> bool:
    """IPv4(127.0.0.1)·IPv6(::1) 중 하나라도 리슨 중이면 True (vite 는 ::1 에만 뜰 수 있음)."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                if s.connect_ex((host, port)) == 0:
                    return True
        except OSError:
            pass
    return False


def start_server(port: int, upload_dir: str, log_path: Path) -> subprocess.Popen:
    """테스트 DB 로 uvicorn 을 띄우고 준비될 때까지 기다린다."""
    if port_open(port):
        raise SystemExit(f"포트 {port} 가 이미 사용 중입니다.")
    upload_dir_abs(upload_dir).mkdir(parents=True, exist_ok=True)
    log = open(log_path, "w", encoding="utf-8")  # noqa: SIM115
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND_DIR),
        env=server_env(upload_dir),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    import httpx

    deadline = time.time() + 40
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"서버가 종료되었습니다(로그 {log_path}).")
        try:
            if httpx.get(f"http://127.0.0.1:{port}/openapi.json", timeout=2).status_code == 200:
                return proc
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    proc.terminate()
    raise SystemExit("서버 준비 시간 초과")


def stop_server(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
