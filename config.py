import os
import secrets
from dotenv import load_dotenv
from wifi_manager import load_wifi_config

load_dotenv()


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _env_list(name, default=""):
    return tuple(value.strip() for value in os.environ.get(name, default).split(",") if value.strip())


_ENVIRONMENT = os.environ.get("APP_ENV", os.environ.get("FLASK_ENV", "development")).strip().lower()
_IS_PRODUCTION = _ENVIRONMENT == "production"


class Config:
    ENVIRONMENT = _ENVIRONMENT
    IS_PRODUCTION = _IS_PRODUCTION
    DEBUG = _env_bool("FLASK_DEBUG", False)

    SECRET_KEY = os.environ.get("SECRET_KEY")
    DATABASE_URL = os.environ.get("DATABASE_URL")
    REDIS_URL = os.environ.get("REDIS_URL")

    if IS_PRODUCTION:
        missing = [
            name for name, value in (
                ("SECRET_KEY", SECRET_KEY),
                ("DATABASE_URL", DATABASE_URL),
                ("REDIS_URL", REDIS_URL),
            ) if not value
        ]
        if missing:
            raise RuntimeError(
                "Missing required production environment variables: " + ", ".join(missing)
            )
    elif not SECRET_KEY:
        SECRET_KEY = secrets.token_hex(32)
        print("[Config] WARNING: Using a development-only random SECRET_KEY.")

    FLASK_HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
    FLASK_PORT = int(os.environ.get("FLASK_PORT", 5001))

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", IS_PRODUCTION)
    PERMANENT_SESSION_LIFETIME = 8 * 60 * 60
    MAX_CONTENT_LENGTH = 1024 * 1024
    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"

    ENABLE_DEBUG_ENDPOINTS = _env_bool("ENABLE_DEBUG_ENDPOINTS", False)
    ALLOW_JSON_FALLBACK = _env_bool("ALLOW_JSON_FALLBACK", not IS_PRODUCTION)

    # Observability / operations
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
    # Optional shared secret that allows a monitoring probe to read full
    # /health/ready diagnostics (database + cache status) without a user
    # session. Sent as the X-Health-Token request header. Empty disables it.
    HEALTH_CHECK_TOKEN = os.environ.get("HEALTH_CHECK_TOKEN", "")
    ALLOW_LOCALHOST_WIFI = _env_bool("ALLOW_LOCALHOST_WIFI", not IS_PRODUCTION)
    PROFESSOR_REGISTRATION_CODE = os.environ.get("PROFESSOR_REGISTRATION_CODE", "")

    # Only official MANIT email domains may register. Students must use their
    # @stu.manit.ac.in address; professors must use @manit.ac.in. Anything else
    # is rejected at registration, so the site is effectively MANIT-only.
    STUDENT_EMAIL_DOMAIN = os.environ.get("STUDENT_EMAIL_DOMAIN", "stu.manit.ac.in").strip().lower()
    PROFESSOR_EMAIL_DOMAIN = os.environ.get("PROFESSOR_EMAIL_DOMAIN", "manit.ac.in").strip().lower()

    # Email verification (OTP) via the Brevo (Sendinblue) transactional email API.
    # The API key and sender address are ALWAYS read from the environment — never
    # hardcoded. When BREVO_API_KEY (or SENDER_MAIL) is empty, OTPs are logged to
    # the server console instead of being emailed (dev fallback), so registration
    # still works without email.
    BREVO_API_KEY = os.environ.get("BREVO_API_KEY", "")
    SENDER_MAIL = os.environ.get("SENDER_MAIL", "")
    SENDER_NAME = os.environ.get("SENDER_NAME", "MANIT Attendance")
    OTP_EXPIRY_MINUTES = max(2, int(os.environ.get("OTP_EXPIRY_MINUTES", "10")))
    # Master switch: when false, registration skips OTP entirely (accounts are
    # created verified). Useful if email is not yet configured.
    ENABLE_EMAIL_VERIFICATION = _env_bool("ENABLE_EMAIL_VERIFICATION", True)
    CORS_ORIGINS = _env_list(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:5001,http://127.0.0.1:5001,"
        "https://ce-94gz.onrender.com,https://manit-attendance-94gz.onrender.com",
    )

    # Forwarded headers are ignored unless the immediate peer is an explicit trusted proxy.
    TRUST_PROXY_HEADERS = _env_bool("TRUST_PROXY_HEADERS", False)
    TRUSTED_PROXY_IPS = _env_list("TRUSTED_PROXY_IPS")
    TRUSTED_PROXY_COUNT = max(1, int(os.environ.get("TRUSTED_PROXY_COUNT", "1")))
    TRUST_CLOUDFLARE = _env_bool("TRUST_CLOUDFLARE", False)

    # Rate limiting
    RATELIMIT_ENABLED = _env_bool("RATELIMIT_ENABLED", True)
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI") or REDIS_URL or "memory://"
    RATELIMIT_FAIL_OPEN = _env_bool("RATELIMIT_FAIL_OPEN", not IS_PRODUCTION)
    RATELIMIT_DEFAULT = os.environ.get("RATELIMIT_DEFAULT", "120/minute")

    # Caching TTLs (seconds)
    CACHE_TTL_SUBJECTS = max(5, int(os.environ.get("CACHE_TTL_SUBJECTS", "60")))
    CACHE_TTL_DASHBOARD = max(5, int(os.environ.get("CACHE_TTL_DASHBOARD", "30")))
    CACHE_TTL_HISTORY = max(5, int(os.environ.get("CACHE_TTL_HISTORY", "15")))
    CACHE_TTL_STUDENTS = max(5, int(os.environ.get("CACHE_TTL_STUDENTS", "30")))

    _wifi_cfg = load_wifi_config()
    NETWORK_ONLY = _wifi_cfg.get("enforce_wifi_restriction", True)
    ALLOWED_NETWORK = _wifi_cfg.get("allowed_ip_or_subnet", "")
    WIFI_SSID = os.environ.get("WIFI_SSID", _wifi_cfg.get("wifi_ssid", "MANIT"))
    WIFI_PASSWORD = os.environ.get("WIFI_PASSWORD", _wifi_cfg.get("wifi_password", ""))

    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    SQLITE_PATH = os.environ.get("SQLITE_PATH", os.path.join(BASE_DIR, "attendance.db"))
    DATABASE_SSLMODE = os.environ.get("DATABASE_SSLMODE", "require")
    DATABASE_CONNECT_TIMEOUT = max(3, int(os.environ.get("DATABASE_CONNECT_TIMEOUT", "10")))
    DB_POOL_MIN = max(1, int(os.environ.get("DB_POOL_MIN", "1")))
    DB_POOL_MAX = max(DB_POOL_MIN, int(os.environ.get("DB_POOL_MAX", "15")))

    QR_EXPIRY_MINUTES = 1
    ACADEMIC_YEAR = 26
