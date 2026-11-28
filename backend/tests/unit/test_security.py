import logging
import re
import subprocess
from pathlib import Path

from app.core.logging import JsonFormatter, redact
from app.services.csv_safety import looks_like_formula, neutralize_formula, validate_public_url

ROOT = Path(__file__).resolve().parents[3]


def test_redaction():
    s = redact('{"apiKey": "CJ1234@api@abcdef", "CJ-Access-Token": "tok123", "password=hunter2"}')
    assert "abcdef" not in s and "tok123" not in s and "hunter2" not in s


def test_json_formatter_redacts_ctx():
    rec = logging.LogRecord("x", logging.INFO, "f", 1, "token access_token=zzz", None, None)
    rec.ctx = {"refresh_token": "secret-value"}
    out = JsonFormatter().format(rec)
    assert "zzz" not in out and "secret-value" not in out


def test_formula_neutralization():
    assert neutralize_formula("=1+1") == "'=1+1" and neutralize_formula("@SUM") == "'@SUM"
    assert neutralize_formula("-2") == "'-2" and neutralize_formula("ok") == "ok" and neutralize_formula(5) == 5
    assert looks_like_formula("=cmd") and looks_like_formula("+A1") and not looks_like_formula("-2.5")


def test_ssrf_url_validation():
    assert validate_public_url("https://www.cjdropshipping.com/x") is None
    for bad in ("file:///etc/passwd", "http://169.254.169.254/latest", "http://10.0.0.1", "http://[::1]/",
                "ftp://example.com", "http://printer.local/"):
        assert validate_public_url(bad), bad


def test_gitignore_protects_secrets_and_data():
    gi = (ROOT / ".gitignore").read_text()
    for pat in (".env", "data/*.db", "data/exports/", "data/demo/*.db", "data/backups/"):
        assert pat in gi, pat


def test_no_secrets_committed():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    pattern = re.compile(r"CJ\d+@api@[A-Za-z0-9]{8,}")
    for f in files:
        p = ROOT / f
        if p.suffix in {".png", ".jpg", ".ico", ".lock"} or not p.is_file():
            continue
        assert not pattern.search(p.read_text(errors="ignore")), f
    assert ".env" not in files


def test_env_example_defaults_are_conservative():
    env = (ROOT / ".env.example").read_text()
    for line in ("APP_HOST=127.0.0.1", "DEMO_MODE=false", "CJ_ENABLED=false", "CJ_API_KEY=", "ALLOW_PAID_APIS=false",
                 "AI_PROVIDER=none", "TELEGRAM_ENABLED=false", "MAX_PRODUCTS_PER_RUN=50"):
        assert line in env, line
