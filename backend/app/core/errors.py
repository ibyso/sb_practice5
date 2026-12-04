"""공통 오류 형식과 예외 핸들러 (docs/00_common.md 4절)."""

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")

INTERNAL_MESSAGE = "일시적인 오류가 발생했습니다. 잠시 후 다시 시도하세요."


class AppError(Exception):
    """업무 오류. 핸들러가 공통 JSON 으로 바꾼다."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        field: str | None = None,
        errors: list[dict[str, Any]] | None = None,
        row: int | None = None,
        clear_auth_cookies: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.field = field
        self.errors = errors
        self.row = row
        self.clear_auth_cookies = clear_auth_cookies
        # 공통 형식에 덧붙일 선택 필드(예: 409 의 current, docs/06 Q-18). 없으면 기존 응답과 같다.
        self.extra = extra


def field_error(status_code: int, code: str, message: str, field: str, top_code: str | None = None) -> AppError:
    """필드 하나에 대한 오류(errors 목록 포함)."""
    return AppError(
        status_code,
        top_code or code,
        message,
        field=field,
        errors=[{"field": field, "code": code, "message": message}],
    )


def validation_error(field: str, code: str, message: str) -> AppError:
    return field_error(400, code, message, field, top_code="VALIDATION_ERROR")


def invalid_datetime(field: str) -> AppError:
    return field_error(400, "INVALID_DATETIME", "일시는 'YYYY-MM-DD HH:mm:ss' 형식의 올바른 날짜여야 합니다.", field)


def invalid_range(field: str) -> AppError:
    return field_error(400, "INVALID_RANGE", "범위의 시작이 끝보다 클 수 없습니다.", field)


def not_found(message: str = "대상을 찾을 수 없습니다.") -> AppError:
    return AppError(404, "NOT_FOUND", message)


def _body(code: str, message: str, *, field=None, errors=None, row=None, trace_id=None, extra=None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if field is not None:
        body["field"] = field
    if errors is not None:
        body["errors"] = errors
    if row is not None:
        body["row"] = row
    if extra:
        for key, value in extra.items():
            if key not in body and key != "trace_id":
                body[key] = value
    body["trace_id"] = trace_id
    return body


# Pydantic 기본 오류 type → 계약 오류 code
_PYDANTIC_CODE_MAP = {
    "missing": "REQUIRED",
    "extra_forbidden": "NOT_ALLOWED",
    "string_too_long": "TOO_LONG",
    "too_long": "TOO_LONG",
    "string_too_short": "TOO_SHORT",
    "too_short": "TOO_SHORT",
}
_CODE_MESSAGES = {
    "REQUIRED": "필수 입력 항목입니다.",
    "NOT_ALLOWED": "허용되지 않은 항목입니다.",
    "TOO_LONG": "입력이 너무 깁니다.",
    "TOO_SHORT": "입력이 너무 짧습니다.",
    "INVALID_FORMAT": "형식이 올바르지 않습니다.",
}
_LOC_PREFIXES = {"body", "query", "path", "header", "cookie"}


def _convert_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    result = []
    for err in exc.errors():
        loc = err.get("loc", ())
        etype = str(err.get("type", ""))
        if etype == "json_invalid":
            # 본문 JSON 자체가 깨진 경우 loc 의 두 번째 값은 필드가 아니라 문자 위치이므로 field 를 두지 않는다.
            parts = []
        else:
            parts = [str(p) for i, p in enumerate(loc) if not (i == 0 and p in _LOC_PREFIXES)]
        field = ".".join(parts) if parts else None
        if etype and etype.isupper():
            # 프로젝트 검증기에서 PydanticCustomError(code, message) 로 만든 오류
            code, message = etype, str(err.get("msg", ""))
        else:
            code = _PYDANTIC_CODE_MAP.get(etype, "INVALID_FORMAT")
            message = _CODE_MESSAGES[code]
        item: dict[str, Any] = {"field": field, "code": code, "message": message}
        result.append(item)
    return result


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_request: Request, exc: AppError) -> JSONResponse:
        resp = JSONResponse(
            status_code=exc.status_code,
            content=_body(
                exc.code, exc.message, field=exc.field, errors=exc.errors, row=exc.row, extra=exc.extra
            ),
        )
        if exc.clear_auth_cookies:
            from app.core.cookies import clear_auth_cookies

            clear_auth_cookies(resp)
        return resp

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = _convert_validation_errors(exc)
        first_field = next((e["field"] for e in errors if e["field"]), None)
        return JSONResponse(
            status_code=400,
            content=_body("VALIDATION_ERROR", "입력값을 확인하세요.", field=first_field, errors=errors),
        )

    from sqlalchemy.exc import DBAPIError

    from app.core.db import is_lock_conflict

    @app.exception_handler(DBAPIError)
    async def _db_error(_request: Request, exc: DBAPIError) -> JSONResponse:
        # 동시 변경 잠금 충돌(1020·1213)은 재시도 가능한 409 CONFLICT, 그 외는 500
        if is_lock_conflict(exc):
            logger.warning("동시 변경 잠금 충돌: %s", type(exc.orig).__name__)
            return JSONResponse(
                status_code=409,
                content=_body("CONFLICT", "다른 변경과 동시에 처리되었습니다. 잠시 후 다시 시도하세요."),
            )
        return internal_error_response(exc)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        mapping = {
            404: ("NOT_FOUND", "대상을 찾을 수 없습니다."),
            405: ("METHOD_NOT_ALLOWED", "허용되지 않은 요청 방식입니다."),
            401: ("AUTH_REQUIRED", "로그인이 필요합니다."),
            403: ("FORBIDDEN", "권한이 없습니다."),
        }
        code, message = mapping.get(exc.status_code, ("HTTP_ERROR", "요청을 처리할 수 없습니다."))
        return JSONResponse(status_code=exc.status_code, content=_body(code, message))


def internal_error_response(exc: BaseException) -> JSONResponse:
    """500 응답. 상세는 로그에만 남긴다."""
    trace_id = str(uuid.uuid4())
    logger.error("처리되지 않은 오류 trace_id=%s", trace_id, exc_info=exc)
    return JSONResponse(status_code=500, content=_body("INTERNAL_ERROR", INTERNAL_MESSAGE, trace_id=trace_id))
