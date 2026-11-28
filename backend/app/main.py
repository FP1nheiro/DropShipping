"""Aplicação FastAPI. Bind padrão 127.0.0.1; CORS e Host restritos."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.common import DecimalJSONResponse, error_body
from app.api.routes_core import router as core_router
from app.api.routes_ops import router as ops_router
from app.api.security import LocalGuardMiddleware
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.db.migrate import upgrade
from app.db.session import session_scope
from app.jobs.pipeline import recover_abandoned_runs

log = logging.getLogger("app")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        upgrade(settings.active_db_path)
        with session_scope(settings.active_db_path) as db:
            recover_abandoned_runs(db)
        log.info("api iniciada", extra={"ctx": {"mode": "demo" if settings.demo_mode else "real",
                                                "db": str(settings.active_db_path)}})
        yield

    app = FastAPI(title="Global Hunter AI", version=__version__, lifespan=lifespan,
                  default_response_class=DecimalJSONResponse,
                  description="API local de inteligência comercial (somente leitura de fornecedores; sem compras/anúncios).")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-Request-ID"])
    app.add_middleware(LocalGuardMiddleware, allowed_hosts=settings.allowed_host_list,
                       allowed_origins=settings.cors_origin_list, max_body=settings.max_upload_bytes + 64 * 1024)

    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return DecimalJSONResponse(error_body(exc.code, exc.message, request, exc.details), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        details = [{"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]
        return DecimalJSONResponse(error_body("validation_failed", "requisição inválida", request, details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException):
        return DecimalJSONResponse(error_body(f"http_{exc.status_code}", str(exc.detail), request), status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("erro não tratado", extra={"ctx": {"path": request.url.path}})
        return DecimalJSONResponse(error_body("internal_error", "erro interno; veja os logs", request), status_code=500)

    app.include_router(core_router)
    app.include_router(ops_router)
    return app


app = create_app()
