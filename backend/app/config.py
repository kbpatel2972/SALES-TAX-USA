import os
import secrets


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


class Settings:
    database_url = os.getenv("DATABASE_URL", "postgresql+psycopg://salt:salt@localhost:5432/salt")
    # Without SECRET_KEY a random key is used, so sessions end when the server restarts.
    secret_key = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)
    session_hours = int(os.getenv("SESSION_HOURS", "10"))
    cookie_secure = _bool("COOKIE_SECURE", False)
    # When set, the first administrator can only be created by someone who knows it.
    setup_token = os.getenv("SETUP_TOKEN", "")
    anthropic_api_key = os.getenv("ANTHROPIC_API_KEY", "")
    assistant_model = os.getenv("ASSISTANT_MODEL", "claude-opus-5-6")
    max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "10"))


settings = Settings()
