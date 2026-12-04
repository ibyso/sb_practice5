"""DB 엔진·세션. 연결마다 time_zone 을 KST(+09:00)로 고정한다."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def make_engine(url: str) -> Engine:
    """time_zone 고정 이벤트가 걸린 엔진을 만든다."""
    if not url:
        raise RuntimeError("DB URL 이 설정되지 않았습니다. 프로젝트 루트 .env 를 확인하세요.")
    # hide_parameters: 예외 문자열·로그에 SQL 파라미터(비밀번호 해시·토큰 해시 등)를 남기지 않는다
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=3600, hide_parameters=True)

    @event.listens_for(engine, "connect")
    def _set_time_zone(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        try:
            cur.execute("SET time_zone = '+09:00'")
        finally:
            cur.close()

    return engine


def configure(url: str) -> Engine:
    """앱이 사용할 DB 를 지정한다(테스트에서는 TEST_DATABASE_URL 로 호출)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = make_engine(url)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, autoflush=False)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        configure(get_settings().database_url)
    assert _engine is not None
    return _engine


def new_session() -> Session:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory()


# MariaDB(innodb_snapshot_isolation=1, REPEATABLE READ) 에서 일반 SELECT 로 스냅샷을 연 뒤
# 다른 트랜잭션이 커밋한 행을 잠금 읽기하면 1020(Record has changed since last read)이 난다.
LOCK_CONFLICT_ERRNOS = {1020, 1213}  # 1020 스냅샷 충돌, 1213 교착


def begin_locking(db: Session) -> None:
    """잠금 읽기(SELECT … FOR UPDATE) 직전에 호출한다. 인증·권한 확인용 일반 SELECT 가 연 스냅샷을 끝내고
    새 트랜잭션을 잠금 읽기로 시작하게 한다. 대기 중인 변경이 있으면 안 된다(호출 위치에서 보장).
    expire_on_commit=False 이므로 이미 읽은 ORM 객체(행위자 등)는 그대로 쓸 수 있다."""
    if db.new or db.dirty or db.deleted:
        raise RuntimeError("begin_locking 전에 저장되지 않은 변경이 있습니다.")
    db.commit()


def is_lock_conflict(exc: BaseException) -> bool:
    orig = getattr(exc, "orig", None)
    args = getattr(orig, "args", None) or ()
    return bool(args) and args[0] in LOCK_CONFLICT_ERRNOS
