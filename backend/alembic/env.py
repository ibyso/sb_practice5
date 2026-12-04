"""Alembic 실행 환경.

대상 DB 선택:
- 기본: 루트 .env 의 DATABASE_URL
- `uv run alembic -x target=test upgrade head`: TEST_DATABASE_URL
- 코드에서 호출 시 config.attributes["db_url"] 로 직접 지정 (테스트 conftest)
"""

from logging.config import fileConfig

from alembic import context

from app.core.db import make_engine
from app.core.settings import get_settings
from app.models import Base

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _db_url() -> str:
    url = config.attributes.get("db_url")
    if url:
        return url
    settings = get_settings()
    target = context.get_x_argument(as_dictionary=True).get("target", "app")
    if target == "test":
        return settings.test_database_url
    if target != "app":
        raise RuntimeError("-x target 값은 app 또는 test 만 허용합니다.")
    return settings.database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_db_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(_db_url())
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
