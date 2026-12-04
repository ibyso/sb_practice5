"""관리 명령. 사용: uv run python -m app.cli seed-admin | cleanup-uploads

최초 최고관리자 생성 (docs/01_auth.md 8절). 비밀번호는 출력·로그하지 않는다.
"""

import argparse
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import db as db_module
from app.core.constants import SUPER_ADMIN
from app.core.errors import AppError
from app.core.settings import get_settings
from app.models import User
from app.schemas.common import Email, LoginId, Password
from app.services import users as user_service


def _setting(env_name: str, settings_value: str) -> str:
    return os.environ.get(env_name) or settings_value or ""


def _validate(adapter_type, value: str, label: str) -> str:
    try:
        return TypeAdapter(adapter_type).validate_python(value)
    except ValidationError as exc:
        raise SystemExit(f"{label} 값이 올바르지 않습니다: {exc.errors()[0]['msg']}") from None


def seed_admin(db: Session, login_id: str, email: str, password: str) -> bool:
    """최고관리자를 만든다. 같은 login_id 가 있으면 아무것도 바꾸지 않고 False."""
    if db.execute(select(User.id).where(User.login_id == login_id)).first() is not None:
        return False
    user_service.create_user(
        db,
        login_id=login_id,
        display_name="최고관리자",
        email=email,
        phone=None,
        password=password,
        signup_source="SEED",
        role_code=SUPER_ADMIN,
    )
    db.commit()
    return True


def cmd_seed_admin() -> int:
    s = get_settings()
    login_raw = _setting("SEED_ADMIN_LOGIN_ID", s.seed_admin_login_id) or input("최고관리자 아이디: ")
    login_id = _validate(LoginId, login_raw, "아이디")

    session = db_module.new_session()
    try:
        if session.execute(select(User.id).where(User.login_id == login_id)).first() is not None:
            print(f"이미 존재하는 아이디입니다: {login_id} (변경하지 않음)")
            return 0
        email_raw = _setting("SEED_ADMIN_EMAIL", s.seed_admin_email) or input("최고관리자 이메일: ")
        email = _validate(Email, email_raw, "이메일")
        password = _setting("SEED_ADMIN_PASSWORD", s.seed_admin_password)
        if not password:
            password = getpass.getpass("비밀번호(12~128자): ")
            confirm = getpass.getpass("비밀번호 확인: ")
            if password != confirm:
                print("비밀번호 확인이 일치하지 않습니다.", file=sys.stderr)
                return 1
        password = _validate(Password, password, "비밀번호")
        try:
            created = seed_admin(session, login_id, email, password)
        except AppError as exc:
            print(f"생성 실패: {exc.message}", file=sys.stderr)
            return 1
        print(f"최고관리자를 만들었습니다: {login_id}" if created else f"이미 존재하는 아이디입니다: {login_id}")
        return 0
    finally:
        session.close()


def cmd_cleanup_uploads() -> int:
    """결과 업로드 정리(docs/06_results.md 2.8): 24시간 지난 VALID 만료, 남은 파일·임시 파일 삭제."""
    from app.core.datetime_kst import now_kst
    from app.services.results import cleanup_result_uploads

    session = db_module.new_session()
    try:
        counts = cleanup_result_uploads(session, now_kst())
    finally:
        session.close()
    print(f"정리 완료: 만료 {counts['expired']}건, 파일 삭제 재시도 {counts['retried']}건, 임시·고아 파일 {counts['orphans']}건")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed-admin", help="최초 최고관리자 생성")
    sub.add_parser("cleanup-uploads", help="결과 업로드 임시·이전 파일 정리")
    args = parser.parse_args(argv)
    if args.command == "seed-admin":
        return cmd_seed_admin()
    if args.command == "cleanup-uploads":
        return cmd_cleanup_uploads()
    return 2


if __name__ == "__main__":
    sys.exit(main())
