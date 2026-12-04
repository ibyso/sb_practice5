"""FastAPI 앱: CORS, 예외 핸들러, 라우터 등록. 실행: uvicorn app.main:app"""

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from app.api import admin_members, admin_permissions, admin_raw, admin_results, analytics, auth, me, menus, requests
from app.core.errors import internal_error_response, register_exception_handlers
from app.core.settings import get_settings
from app.schemas.common import ErrorResponse

logging.basicConfig(level=logging.INFO)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="공공자전거 재배치 점검 API", version="0.1.0")

    register_exception_handlers(app)

    # 처리되지 않은 예외 → 500 공통 형식(trace_id). CORS 보다 안쪽에 두어 오류 응답에도 CORS 헤더가 붙게 한다.
    @app.middleware("http")
    async def _catch_unhandled(request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:  # noqa: BLE001
            return internal_error_response(exc)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
        # 파일 다운로드(오류 행 CSV)의 파일명을 프런트가 읽을 수 있게 노출(docs/06 9.1)
        expose_headers=["Content-Disposition"],
    )

    error_responses = {
        400: {"model": ErrorResponse, "description": "입력 오류"},
        401: {"model": ErrorResponse, "description": "인증 필요·만료"},
        403: {"model": ErrorResponse, "description": "권한 없음"},
    }
    for module in (auth, me, admin_members, admin_permissions, menus, admin_raw, admin_results, analytics, requests):
        app.include_router(module.router, responses=error_responses)

    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
        # RequestValidationError 는 400 으로 응답하므로 자동 생성된 422 항목을 제거
        for path_item in schema.get("paths", {}).values():
            for op in path_item.values():
                if isinstance(op, dict):
                    op.get("responses", {}).pop("422", None)
        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
    return app


app = create_app()
