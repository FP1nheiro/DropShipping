"""Lock entre processos via SQLite (escrita serializada).

O dono renova o prazo a cada commit da execução; um lock cujo processo dono (mesmo host) não existe mais é
considerado abandonado e liberado imediatamente, sem esperar o prazo expirar.
"""

from __future__ import annotations

import os
import socket
import sys
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import AppLock


def owner_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # Nunca usar os.kill no Windows: qualquer sinal diferente de CTRL_* chama TerminateProcess.
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED: existe, mas é de outro usuário
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def owner_alive(owner: str) -> bool | None:
    """True/False quando o dono é um processo deste host; None quando não dá para saber (outro host/formato)."""
    parts = owner.split(":")
    if len(parts) < 2 or parts[0] != socket.gethostname() or not parts[1].isdigit():
        return None
    return _pid_alive(int(parts[1]))


def _is_stale(lock: AppLock, now: datetime) -> bool:
    return lock.expires_at < now or owner_alive(lock.owner) is False


def reap(db: Session, name: str) -> bool:
    """Remove o lock se expirou ou se o processo dono morreu. Retorna True se removeu."""
    lock = db.get(AppLock, name)
    if lock is None or not _is_stale(lock, utcnow()):
        return False
    db.delete(lock)
    db.commit()
    return True


def acquire(db: Session, name: str, owner: str, ttl: timedelta = timedelta(hours=2)) -> bool:
    reap(db, name)
    now = utcnow()
    try:
        with db.begin_nested():
            db.add(AppLock(name=name, owner=owner, acquired_at=now, expires_at=now + ttl))
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def refresh(db: Session, name: str, owner: str, ttl: timedelta = timedelta(hours=2), *, commit: bool = True) -> None:
    lock = db.get(AppLock, name)
    if lock and lock.owner == owner:
        lock.expires_at = utcnow() + ttl
        if commit:
            db.commit()


def release(db: Session, name: str, owner: str) -> None:
    db.execute(delete(AppLock).where(AppLock.name == name, AppLock.owner == owner))
    db.commit()


def holder(db: Session, name: str) -> str | None:
    lock = db.scalar(select(AppLock).where(AppLock.name == name))
    return lock.owner if lock and not _is_stale(lock, utcnow()) else None
