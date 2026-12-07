"""애플리케이션 설정. 프로젝트 루트의 .env 를 읽는다(키 목록은 루트 .env.example, 값은 로그·출력 금지)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ 디렉터리와 프로젝트 루트 (실행 위치와 무관하게 .env 를 찾기 위해 절대 경로 사용)
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = ""
    test_database_url: str = ""
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    # D-039 세션 만료 수치(2026-12-07 변경): ACCESS 8시간, REFRESH 유휴 24시간(마지막 발급 기준)
    access_token_minutes: int = 480
    refresh_idle_minutes: int = 1440
    upload_dir: str = "storage/uploads"

    # 최초 최고관리자 시드용 (선택)
    seed_admin_login_id: str = ""
    seed_admin_password: str = ""
    seed_admin_email: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


def upload_root() -> Path:
    """업로드 저장소 경로. UPLOAD_DIR 이 상대 경로면 backend/ 기준으로 해석한다(docs/06 2.1)."""
    path = Path(get_settings().upload_dir or "storage/uploads")
    return path if path.is_absolute() else BACKEND_DIR / path
