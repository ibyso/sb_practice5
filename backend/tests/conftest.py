"""pytest 공통 설정.

- DB 테스트는 TEST_DATABASE_URL 의 DB 만 사용한다(개발 DB 사용 금지 가드 포함).
- 세션 시작 시 테스트 DB 의 테이블을 모두 지우고 Alembic 으로 head 까지 생성한다.
- 각 DB 테스트 전에 변경 가능한 테이블을 비우고 메뉴·초기 권한을 마이그레이션 직후 상태로 되돌린다.
- TEST_DATABASE_URL 이 없으면 DB 테스트는 skip 된다(단위 테스트만 실행).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, make_url, select, text, update

from app.core import db as db_module
from app.core.settings import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
PW = "correct horse battery"  # 테스트용 비밀번호(12자 이상)

MUTABLE_TABLES = [
    "inspection_request_logs",
    "inspection_requests",
    "station_hourly",
    "result_active",
    "result_upload_errors",
    "result_uploads",
    "raw_bike_returns",
    "raw_bike_checkouts",
    "raw_stations",
    "raw_import_files",
    "member_change_logs",
    "permission_change_logs",
    "delegations",
    "auth_tokens",
    "auth_sessions",
    "users",
]
SNAPSHOT_TABLES = ["menus", "role_menu_access", "role_function_grants"]

_state: dict = {}


# ---- 개발 DB 사용 차단 가드 ----
# 테스트 중 어떤 경로(앱 엔진 지연 생성, Alembic env.py 등)로든 개발 DB(DATABASE_URL 의 DB 이름)에
# 엔진을 만들려 하면 즉시 실패시킨다. URL 값은 출력하지 않는다.
_DEV_DB_NAME = make_url(get_settings().database_url).database if get_settings().database_url else None
_original_make_engine = db_module.make_engine


def _guarded_make_engine(url: str):
    if url and _DEV_DB_NAME and make_url(url).database == _DEV_DB_NAME:
        raise RuntimeError("테스트에서 개발 DB 접속이 시도되었습니다. TEST_DATABASE_URL 만 사용해야 합니다.")
    return _original_make_engine(url)


db_module.make_engine = _guarded_make_engine


def _test_url() -> str:
    settings = get_settings()
    url = settings.test_database_url
    if not url:
        pytest.skip("TEST_DATABASE_URL 이 설정되지 않아 DB 테스트를 건너뜁니다.")
    if settings.database_url and make_url(url).database == make_url(settings.database_url).database:
        pytest.exit("TEST_DATABASE_URL 이 개발 DB 와 같습니다. 테스트를 중단합니다.", returncode=2)
    return url


@pytest.fixture(scope="session")
def engine():
    from alembic import command
    from alembic.config import Config

    url = _test_url()
    eng = db_module.configure(url)
    with eng.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for (table,) in conn.execute(text("SHOW TABLES")).all():
            conn.execute(text(f"DROP TABLE `{table}`"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["db_url"] = url
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")

    from app.models import Base

    with eng.connect() as conn:
        _state["snapshot"] = {
            t: [dict(r._mapping) for r in conn.execute(select(Base.metadata.tables[t])).all()] for t in SNAPSHOT_TABLES
        }
    yield eng


@pytest.fixture
def clean_db(engine):
    from app.models import Base

    with engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for t in MUTABLE_TABLES + SNAPSHOT_TABLES:
            conn.execute(text(f"TRUNCATE TABLE `{t}`"))
        for t in SNAPSHOT_TABLES:
            rows = _state["snapshot"][t]
            if rows:
                conn.execute(insert(Base.metadata.tables[t]), rows)
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    yield engine


@pytest.fixture
def db(clean_db):
    session = db_module.new_session()
    yield session
    session.close()


@pytest.fixture
def app(clean_db):
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_user(clean_db):
    """make_user(login_id, role="USER", status="ACTIVE", password=PW, email=None) -> user id"""
    from app.models import User
    from app.services.users import create_user

    def _make(login_id: str, role: str = "USER", status: str = "ACTIVE", password: str = PW, email: str | None = None):
        session = db_module.new_session()
        try:
            user = create_user(
                session,
                login_id=login_id,
                display_name=f"{login_id} 이름",
                email=email or f"{login_id}@example.com",
                phone=None,
                password=password,
                signup_source="SEED",
                role_code=role,
            )
            if status != "ACTIVE":
                session.execute(update(User).where(User.id == user.id).values(status=status))
            session.commit()
            return user.id
        finally:
            session.close()

    return _make


@pytest.fixture
def login(app):
    """login(login_id, password=PW) -> 로그인된 TestClient (속성 csrf 에 CSRF 토큰)."""
    clients: list[TestClient] = []

    def _login(login_id: str, password: str = PW) -> TestClient:
        c = TestClient(app)
        clients.append(c)
        r = c.post("/api/auth/login", json={"login_id": login_id, "password": password})
        assert r.status_code == 200, r.text
        r = c.get("/api/auth/csrf")
        assert r.status_code == 200, r.text
        c.csrf = r.json()["csrf_token"]  # type: ignore[attr-defined]
        c.headers["X-CSRF-Token"] = c.csrf  # type: ignore[attr-defined]
        return c

    yield _login
    for c in clients:
        c.close()


def sql(engine, statement: str, **params):
    """테스트용 직접 SQL 실행 헬퍼."""
    with engine.begin() as conn:
        return conn.execute(text(statement), params)
