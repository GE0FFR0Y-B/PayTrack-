from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration par variables d'environnement (préfixe PAYTRACK_)."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="PAYTRACK_", extra="ignore")

    env: str = "development"
    database_url: str = "postgresql+psycopg2://paytrack:paytrack@localhost:5432/paytrack"
    secret_key: str = "change-me-in-production"
    file_encryption_key: str = ""  # clé Fernet ; dérivée de secret_key si vide (dev uniquement)
    storage_dir: str = "./data/files"

    session_ttl_minutes: int = 720
    session_idle_minutes: int = 120
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cors_origins: str = "http://localhost:5173"
    app_base_url: str = "http://localhost:5173"

    max_upload_mb: int = 25
    max_uncompressed_mb: int = 200
    preview_rows: int = 200

    job_runner: str = "queue"  # queue (worker séparé) | inline (synchrone, tests/démo)
    job_stale_seconds: int = 300
    job_max_attempts: int = 3

    login_max_failures: int = 5
    login_window_minutes: int = 15
    reset_token_ttl_minutes: int = 60
    invitation_ttl_hours: int = 72
    allow_self_registration: bool = True
    expose_dev_links: bool = False  # renvoie les liens d'invitation/réinitialisation dans la réponse (dev uniquement)

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "PayTrack <no-reply@paytrack.local>"
    smtp_starttls: bool = True

    export_ttl_hours: int = 24
    download_url_ttl_seconds: int = 120
    default_language: str = "fr"
    rate_limit_per_minute: int = 600
    trust_proxy_headers: bool = False  # true uniquement derrière un reverse proxy de confiance (X-Forwarded-For)
    json_logs: bool = True
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @model_validator(mode="after")
    def _check_production(self) -> "Settings":
        if self.is_production:
            problems = []
            if self.secret_key.startswith("change-me") or len(self.secret_key) < 32:
                problems.append("PAYTRACK_SECRET_KEY doit être un secret aléatoire d'au moins 32 caractères")
            if not self.cookie_secure:
                problems.append("PAYTRACK_COOKIE_SECURE doit être true en production (HTTPS)")
            if self.expose_dev_links:
                problems.append("PAYTRACK_EXPOSE_DEV_LINKS doit être false en production")
            if not self.file_encryption_key:
                problems.append("PAYTRACK_FILE_ENCRYPTION_KEY est obligatoire en production")
            if problems:
                raise ValueError("Configuration de production invalide : " + " ; ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
