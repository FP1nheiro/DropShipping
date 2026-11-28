"""Lock entre processos via SQLite (escrita serializada). Expira para recuperar de quedas."""

from __future__ import annotations

import os
import socket
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import AppLock


def owner_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def acquire(db: Session, name: str, owner: str, ttl: timedelta = timedelta(hours=2)) -> bool:
    now = utcnow()
    db.execute(delete(AppLock).where(AppLock.name == name, AppLock.expires_at < now))
    try:
        with db.begin_nested():
            db.add(AppLock(name=name, owner=owner, acquired_at=now, expires_at=now + ttl))
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def refresh(db: Session, name: str, owner: str, ttl: timedelta = timedelta(hours=2)) -> None:
    lock = db.get(AppLock, name)
    if lock and lock.owner == owner:
        lock.expires_at = utcnow() + ttl
        db.commit()


def release(db: Session, name: str, owner: str) -> None:
    db.execute(delete(AppLock).where(AppLock.name == name, AppLock.owner == owner))
    db.commit()


def holder(db: Session, name: str) -> str | None:
    lock = db.scalar(select(AppLock).where(AppLock.name == name))
    return lock.owner if lock and lock.expires_at >= utcnow() else None
