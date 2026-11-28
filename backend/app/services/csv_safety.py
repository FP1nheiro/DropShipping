"""Validações de segurança para dados importados/exportados (SSRF, fórmulas)."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "＝", "＋", "－", "＠")


def neutralize_formula(value: object) -> object:
    """Prefixa apóstrofo em células que planilhas interpretariam como fórmula (CSV injection)."""
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value


def looks_like_formula(value: str) -> bool:
    v = value.strip()
    if not v:
        return False
    if v[0] in "=@\uff1d\uff20":
        return True
    return v[0] in "+-" and len(v) > 1 and not (v[1].isdigit() or v[1] == ".")


def validate_public_url(url: str) -> str | None:
    """Retorna mensagem de erro ou None. O sistema não busca essas URLs; ainda assim
    bloqueamos esquemas perigosos, credenciais embutidas e hosts privados (defesa contra SSRF)."""
    if len(url) > 2048:
        return "URL longa demais"
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return "URL inválida"
    if parts.scheme not in ("http", "https"):
        return "somente http/https"
    if parts.username or parts.password:
        return "URL com credenciais não é permitida"
    host = (parts.hostname or "").lower()
    if not host:
        return "URL sem host"
    if host in ("localhost",) or host.endswith((".localhost", ".local", ".internal")):
        return "host privado não permitido"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
        return "IP privado/reservado não permitido"
    return None
