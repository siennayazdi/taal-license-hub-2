"""Settings, read from environment variables each time so tests can change them."""
import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file() -> None:
    """For local runs: read KEY=value lines from backend/.env (or $ENV_FILE; empty disables) into the environment.
    Variables already set win, so Docker/hosting settings and tests are never overridden. The file is not in git
    and not copied into the Docker image (only app/ is)."""
    path = os.environ.get("ENV_FILE", str(Path(__file__).resolve().parent.parent / ".env"))
    if not path or not os.path.isfile(path):
        return
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


_load_env_file()

DEFAULT_JWT_SECRET = "dev-secret-change-me-dev-secret-change-me"
DEFAULT_INTEGRATION_KEY = "dev-integration-key"


@dataclass
class Settings:
    app_env: str
    database_url: str
    jwt_secret: str
    allow_dev_header: bool
    integration_api_key: str
    taal_api_base_url: str
    taal_api_token: str
    taal_login_name: str
    taal_login_password: str
    taal_cache_seconds: int
    auth_mode: str  # "taal": sign in with TA'AL editor accounts; "local": hub passwords (automated tests only)
    cookie_secure: bool
    expiring_days: int
    vat_rate: float
    payments_provider: str  # "fake" (tests and demos) or "stripe"
    stripe_secret_key: str
    stripe_publishable_key: str
    stripe_webhook_secret: str
    stripe_api_base: str
    app_base_url: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_starttls: bool
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_sms_from: str
    twilio_whatsapp_from: str
    twilio_api_base: str
    uptime_targets: str  # comma-separated URLs to check
    upload_dir: str
    max_upload_bytes: int
    auto_renew_days_before: int
    ada_reviewed_by: str
    ada_reviewed_on: str
    ada_wording_file: str
    pdf_font_path: str

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def get_settings() -> Settings:
    env = os.environ.get("APP_ENV", "development")
    return Settings(
        app_env=env,
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./license_hub.db"),
        jwt_secret=os.environ.get("JWT_SECRET", DEFAULT_JWT_SECRET),
        allow_dev_header=_flag("ALLOW_DEV_HEADER", False),
        integration_api_key=os.environ.get("INTEGRATION_API_KEY", DEFAULT_INTEGRATION_KEY),
        taal_api_base_url=os.environ.get("TAAL_API_BASE_URL", ""),
        taal_api_token=os.environ.get("TAAL_API_TOKEN", ""),
        taal_login_name=os.environ.get("TAAL_LOGIN_NAME", ""),
        taal_login_password=os.environ.get("TAAL_LOGIN_PASSWORD", ""),
        taal_cache_seconds=int(os.environ.get("TAAL_CACHE_SECONDS", "45")),
        auth_mode=os.environ.get("AUTH_MODE", "taal").strip().lower(),
        cookie_secure=_flag("COOKIE_SECURE", env == "production"),
        expiring_days=int(os.environ.get("EXPIRING_DAYS", "30")),
        vat_rate=float(os.environ.get("VAT_RATE", "0.18")),
        payments_provider=os.environ.get("PAYMENTS_PROVIDER", "fake"),
        stripe_secret_key=os.environ.get("STRIPE_SECRET_KEY", ""),
        stripe_publishable_key=os.environ.get("STRIPE_PUBLISHABLE_KEY", ""),
        stripe_webhook_secret=os.environ.get("STRIPE_WEBHOOK_SECRET", ""),
        stripe_api_base=os.environ.get("STRIPE_API_BASE", "https://api.stripe.com"),
        app_base_url=os.environ.get("APP_BASE_URL", "").rstrip("/"),
        smtp_host=os.environ.get("SMTP_HOST", ""),
        smtp_port=int(os.environ.get("SMTP_PORT", "587")),
        smtp_user=os.environ.get("SMTP_USER", ""),
        smtp_password=os.environ.get("SMTP_PASSWORD", ""),
        smtp_from=os.environ.get("SMTP_FROM", ""),
        smtp_starttls=_flag("SMTP_STARTTLS", True),
        twilio_account_sid=os.environ.get("TWILIO_ACCOUNT_SID", ""),
        twilio_auth_token=os.environ.get("TWILIO_AUTH_TOKEN", ""),
        twilio_sms_from=os.environ.get("TWILIO_SMS_FROM", ""),
        twilio_whatsapp_from=os.environ.get("TWILIO_WHATSAPP_FROM", ""),
        twilio_api_base=os.environ.get("TWILIO_API_BASE", "https://api.twilio.com"),
        uptime_targets=os.environ.get("UPTIME_TARGETS", ""),
        upload_dir=os.environ.get("UPLOAD_DIR", "./uploads"),
        max_upload_bytes=int(os.environ.get("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))),
        auto_renew_days_before=int(os.environ.get("AUTO_RENEW_DAYS_BEFORE", "7")),
        ada_reviewed_by=os.environ.get("ADA_WORDING_REVIEWED_BY", ""),
        ada_reviewed_on=os.environ.get("ADA_WORDING_REVIEWED_ON", ""),
        ada_wording_file=os.environ.get("ADA_WORDING_FILE", ""),
        pdf_font_path=os.environ.get("PDF_FONT_PATH", ""),
    )


def check_production_settings() -> None:
    """Refuse to start in production with unsafe settings."""
    s = get_settings()
    if not s.is_production:
        return
    problems = []
    if s.allow_dev_header:
        problems.append("ALLOW_DEV_HEADER must be false")
    if s.jwt_secret == DEFAULT_JWT_SECRET or len(s.jwt_secret) < 32:
        problems.append("JWT_SECRET must be a long random value (32+ characters)")
    if s.integration_api_key == DEFAULT_INTEGRATION_KEY:
        problems.append("INTEGRATION_API_KEY must not be the default")
    if not (s.taal_api_base_url and (s.taal_api_token or (s.taal_login_name and s.taal_login_password))):
        problems.append("TA'AL is not configured: set TAAL_API_BASE_URL and TAAL_LOGIN_NAME + TAAL_LOGIN_PASSWORD")
    if s.auth_mode != "taal":
        problems.append("AUTH_MODE must be 'taal' (sign in with TA'AL editor accounts); 'local' is for automated tests only")
    if s.payments_provider == "fake":
        problems.append("PAYMENTS_PROVIDER=fake never charges anyone; set PAYMENTS_PROVIDER=stripe")
    if s.payments_provider == "stripe" and not (s.stripe_secret_key and s.stripe_webhook_secret):
        problems.append("PAYMENTS_PROVIDER=stripe needs STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET")
    if problems:
        raise RuntimeError("Unsafe production settings: " + "; ".join(problems))
