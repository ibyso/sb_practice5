"""공통 DTO 타입과 입력 검증기 (docs/00_common.md, docs/01_auth.md 7절)."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, TypeVar

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, PlainSerializer
from pydantic_core import PydanticCustomError

from app.core.datetime_kst import format_kst

# ---- 응답 직렬화 타입 ----
KstDateTime = Annotated[datetime, PlainSerializer(format_kst, return_type=str)]
IdStr = Annotated[int, PlainSerializer(lambda v: str(v), return_type=str)]
DecimalNumber = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float)]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


class ErrorItem(BaseModel):
    field: str | None = None
    code: str
    message: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    field: str | None = None
    errors: list[ErrorItem] | None = None
    row: int | None = None
    # 409 상태 충돌 시 현재 상태(선택, docs/06 Q-18)
    current: dict[str, Any] | None = None
    trace_id: str | None = None


class StrictInput(BaseModel):
    """수정·등록 요청 공통: 허용 필드 외는 400."""

    model_config = ConfigDict(extra="forbid")


# ---- 입력 검증기 (허용된 정규화만 수행) ----
_LOGIN_ID_RE = re.compile(r"^[a-z][a-z0-9_]{3,19}$")
_PHONE_RE = re.compile(r"^\d{10,11}$")


def _login_id(v: str) -> str:
    v = v.strip().lower()
    if not _LOGIN_ID_RE.match(v):
        raise PydanticCustomError(
            "INVALID_FORMAT", "아이디는 영문 소문자로 시작하고 영문 소문자·숫자·_ 4~20자여야 합니다."
        )
    return v


def _display_name(v: str) -> str:
    v = v.strip()
    if not v:
        raise PydanticCustomError("REQUIRED", "이름을 입력하세요.")
    if len(v) > 50:
        raise PydanticCustomError("TOO_LONG", "이름은 50자 이하여야 합니다.")
    return v


def _email(v: str) -> str:
    v = v.strip().lower()
    if not v or len(v) > 254:
        raise PydanticCustomError("INVALID_FORMAT", "이메일 형식이 올바르지 않습니다.")
    try:
        validate_email(v, check_deliverability=False)
    except EmailNotValidError:
        raise PydanticCustomError("INVALID_FORMAT", "이메일 형식이 올바르지 않습니다.") from None
    return v


def _phone(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.replace(" ", "").replace("-", "")
    if v == "":
        return None
    if not _PHONE_RE.match(v):
        raise PydanticCustomError("INVALID_FORMAT", "휴대전화는 숫자 10~11자리여야 합니다.")
    return v


def _password(v: str) -> str:
    # 비밀번호는 가공하지 않는다(공백 포함 그대로).
    if len(v) < 12:
        raise PydanticCustomError("TOO_SHORT", "비밀번호는 12자 이상이어야 합니다.")
    if len(v) > 128:
        raise PydanticCustomError("TOO_LONG", "비밀번호는 128자 이하여야 합니다.")
    return v


LoginId = Annotated[str, AfterValidator(_login_id)]
DisplayName = Annotated[str, AfterValidator(_display_name)]
Email = Annotated[str, AfterValidator(_email)]
Phone = Annotated[str | None, AfterValidator(_phone)]
Password = Annotated[str, AfterValidator(_password)]


def json_summary(data: dict[str, Any], limit: int) -> str:
    """변경 기록용 JSON 요약 문자열(길이 제한 내)."""
    import json

    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text if len(text) <= limit else text[: limit - 3] + "..."
