"""Proteções do serviço local: Host allowlist, Origin/CSRF em rotas mutáveis, request id, limite de corpo."""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


class LocalGuardMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, allowed_hosts: list[str], allowed_origins: list[str], max_body: int):  # noqa: ANN001
        super().__init__(app)
        self.allowed_hosts = {h.lower() for h in allowed_hosts}
        self.allowed_origins = set(allowed_origins)
        self.max_body = max_body

    def _err(self, request: Request, status: int, code: str, msg: str) -> Response:
        rid = request.state.request_id
        return JSONResponse({"error": {"code": code, "message": msg, "details": None, "request_id": rid}},
                            status_code=status, headers={"X-Request-ID": rid})

    async def dispatch(self, request: Request, call_next) -> Response:  # noqa: ANN001
        request.state.request_id = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host not in self.allowed_hosts:
            return self._err(request, 400, "invalid_host", "Host não permitido (proteção DNS rebinding)")
        if request.method in MUTATING:
            origin = request.headers.get("origin")
            site = request.headers.get("sec-fetch-site")
            if origin is not None and origin not in self.allowed_origins:
                return self._err(request, 403, "forbidden_origin", "Origin não permitida para escrita")
            if origin is None and site not in (None, "same-origin", "none"):
                return self._err(request, 403, "forbidden_origin", "Requisição cross-site sem Origin bloqueada")
            cl = request.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) > self.max_body:
                return self._err(request, 413, "payload_too_large", f"corpo excede {self.max_body} bytes")
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        return response
