"""Configuração por ambiente (12-factor). Segredos só via variáveis de ambiente / .env local."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    tz: str = Field(default="America/Recife", alias="TZ")
    db_path: Path = DATA_DIR / "global_hunter.db"
    demo_db_path: Path = DATA_DIR / "demo" / "demo.db"
    exports_dir: Path = DATA_DIR / "exports"
    imports_dir: Path = DATA_DIR / "imports"
    demo_mode: bool = False

    cors_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    allowed_hosts: str = "127.0.0.1,localhost,testserver"

    cj_enabled: bool = False
    cj_api_key: SecretStr = SecretStr("")
    cj_base_url: str = "https://developers.cjdropshipping.com/api2.0/v1"
    cj_daily_points_budget: int = 5000
    cj_timeout_seconds: float = 20.0

    fx_bcb_enabled: bool = True
    google_ads_enabled: bool = False
    trends_api_enabled: bool = False
    tiktok_enabled: bool = False
    meta_enabled: bool = False
    ai_provider: str = "none"
    telegram_enabled: bool = False
    allow_paid_apis: bool = False

    max_products_per_run: int = Field(default=50, ge=1, le=500)
    max_quoted_candidates: int = Field(default=10, ge=0, le=50)
    max_markets_per_candidate: int = Field(default=5, ge=1, le=15)
    schedule_cron: str = "0 6 * * *"
    scheduler_enabled: bool = True
    max_upload_bytes: int = 5 * 1024 * 1024
    log_level: str = "INFO"

    @field_validator("ai_provider")
    @classmethod
    def _ai_provider(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in {"none", "ollama"}:
            # Provedores pagos exigem opt-in explícito fora do escopo P0.
            raise ValueError("AI_PROVIDER aceita apenas 'none' ou 'ollama' no P0")
        return v

    @property
    def active_db_path(self) -> Path:
        return self.demo_db_path if self.demo_mode else self.db_path

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def cj_has_credentials(self) -> bool:
        return bool(self.cj_api_key.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
