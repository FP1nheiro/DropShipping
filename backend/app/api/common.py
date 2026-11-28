"""Utilidades da API: JSON com Decimal como string, paginação, erros estruturados."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.services.registry import Registry, get_registry


def _default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat() + ("Z" if o.tzinfo is None else "")
    if isinstance(o, date):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(f"não serializável: {type(o).__name__}")


class DecimalJSONResponse(JSONResponse):
    """Dinheiro nunca vira float na API: Decimal é serializado como string."""

    def render(self, content: Any) -> bytes:
        return json.dumps(content, default=_default, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def ok(data: Any, status_code: int = 200) -> DecimalJSONResponse:
    return DecimalJSONResponse(content=data, status_code=status_code)


def error_body(code: str, message: str, request: Request, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details,
                      "request_id": getattr(request.state, "request_id", None)}}


def get_db(settings: Settings = Depends(get_settings)) -> Iterator[Session]:
    session = get_session_factory(settings.active_db_path)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def registry_dep(settings: Settings = Depends(get_settings)) -> Registry:
    return get_registry(settings)


class Page:
    def __init__(self, page: int = Query(1, ge=1, le=10000), page_size: int = Query(25, ge=1, le=100)):
        self.page, self.page_size = page, page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def wrap(self, items: list[Any], total: int) -> dict[str, Any]:
        return {"items": items, "page": self.page, "page_size": self.page_size, "total": total}
