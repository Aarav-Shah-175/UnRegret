"""Base Django settings shared across all environments."""

from pathlib import Path

import dj_database_url
import environ
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    AI_ENABLED=(bool, False),
    GMAIL_ENABLED=(bool, False),
    ALLOWED_HOSTS=(list, []),
)

env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

APP_NAME: str = env.str("APP_NAME", default="UnRegret")
APP_OPERATOR_NAME: str = env.str("APP_OPERATOR_NAME", default="Aarav Shah")
SUPPORT_EMAIL: str = env.str("SUPPORT_EMAIL", default="support@unregret.app")
LEGAL_EFFECTIVE_DATE: str = env.str("LEGAL_EFFECTIVE_DATE", default="December 10, 2026")
AI_ENABLED: bool = env.bool("AI_ENABLED", default=False)
GMAIL_ENABLED: bool = env.bool("GMAIL_ENABLED", default=False)

GROQ_API_KEY: str = env.str("GROQ_API_KEY", default="")
GROQ_MODEL_FAST: str = env.str("GROQ_MODEL_FAST", default="")
GROQ_MODEL_QUALITY: str = env.str("GROQ_MODEL_QUALITY", default="")
AI_USER_RPM_LIMIT: int = env.int("AI_USER_RPM_LIMIT", default=12)
AI_USER_DAILY_LIMIT: int = env.int("AI_USER_DAILY_LIMIT", default=40)
AI_GLOBAL_DAILY_TOKEN_BUDGET: int = env.int("AI_GLOBAL_DAILY_TOKEN_BUDGET", default=150000)
AI_CACHE_TTL_SECONDS: int = env.int("AI_CACHE_TTL_SECONDS", default=3600)
AI_MAX_MEMORY_TOKENS: int = env.int("AI_MAX_MEMORY_TOKENS", default=600)
AUTH_RATE_LIMIT_RPM: int = env.int("AUTH_RATE_LIMIT_RPM", default=20)
AI_HTTP_RPM_LIMIT: int = env.int("AI_HTTP_RPM_LIMIT", default=15)
FORM_RATE_LIMIT_RPM: int = env.int("FORM_RATE_LIMIT_RPM", default=60)
TRUST_PROXY_IP_HEADERS: bool = env.bool("TRUST_PROXY_IP_HEADERS", default=False)
DEMO_LOGIN_ENABLED: bool = env.bool("DEMO_LOGIN_ENABLED", default=False)
DEMO_LOGIN_EMAIL: str = env.str("DEMO_LOGIN_EMAIL", default="demo@unregret.local")
DEMO_LOGIN_PASSWORD: str = env.str("DEMO_LOGIN_PASSWORD", default="")
FERNET_KEY: str = env.str("FERNET_KEY", default="")
GOOGLE_CLIENT_ID: str = env.str("GOOGLE_CLIENT_ID", default="")
GOOGLE_CLIENT_SECRET: str = env.str("GOOGLE_CLIENT_SECRET", default="")
GOOGLE_OAUTH_CONFIGURED: bool = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)

SITE_ID = 1

INSTALLED_APPS: list[str] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    # Authentication (Google Sign-In with basic openid/email/profile scopes only)
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    # Local domain apps (engine/ is pure Python and intentionally excluded here)
    "accounts",
    "ledger",
    "ai",
    "gmail_sync",
    "reports",
    "notifications",
]

MIDDLEWARE: list[str] = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "config.ratelimit.RateLimitMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

SECURE_CSP: dict[str, list[str]] = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    "form-action": [CSP.SELF, "https://accounts.google.com"],
}
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

AUTHENTICATION_BACKENDS: list[str] = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/accounts/post-login/"
LOGOUT_REDIRECT_URL = "/accounts/login/"

ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]
ACCOUNT_EMAIL_VERIFICATION = "none"
ACCOUNT_LOGOUT_ON_GET = False
SOCIALACCOUNT_ONLY = True
SOCIALACCOUNT_EMAIL_VERIFICATION = "none"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True

_google_provider: dict[str, object] = {
    "SCOPE": ["openid", "email", "profile"],
    "AUTH_PARAMS": {"access_type": "online"},
}
if GOOGLE_OAUTH_CONFIGURED:
    _google_provider["APP"] = {
        "client_id": GOOGLE_CLIENT_ID,
        "secret": GOOGLE_CLIENT_SECRET,
        "key": "",
    }

SOCIALACCOUNT_PROVIDERS = {"google": _google_provider}

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.app_settings",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

_default_db = dj_database_url.config(
    default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    conn_max_age=env.int("DB_CONN_MAX_AGE", default=600),
    conn_health_checks=True,
)
_database_url_set = bool(env.str("DATABASE_URL", default="").strip())
_database_ssl_require = env.bool("DATABASE_SSL_REQUIRE", default=_database_url_set)
if _database_ssl_require and _default_db.get("ENGINE") == "django.db.backends.postgresql":
    _db_options = dict(_default_db.get("OPTIONS") or {})
    _db_options.setdefault("sslmode", "require")
    _default_db["OPTIONS"] = _db_options

DATABASES = {"default": _default_db}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}


def build_default_mailer(
    *,
    backend: str,
    host: str,
    port: int,
    username: str,
    password: str,
    use_tls: bool,
    use_ssl: bool,
    timeout: int,
    brevo_api_key: str = "",
    brevo_api_url: str = "https://api.brevo.com/v3/smtp/email",
) -> dict[str, object]:
    """Build Django 6.1 MAILERS['default'] config supporting console, SMTP, and Brevo HTTP API."""
    cfg: dict[str, object] = {"BACKEND": backend}
    if backend == "django.core.mail.backends.smtp.EmailBackend":
        smtp_options: dict[str, object] = {
            "host": host,
            "port": port,
            "username": username,
            "password": password,
            "timeout": timeout,
        }
        if use_ssl:
            smtp_options["use_ssl"] = True
        else:
            smtp_options["use_tls"] = use_tls
        cfg["OPTIONS"] = smtp_options
    elif backend == "notifications.email_backends.BrevoApiEmailBackend":
        cfg["OPTIONS"] = {
            "api_key": brevo_api_key,
            "api_url": brevo_api_url,
            "timeout": timeout,
        }
    return cfg


_build_default_mailer = build_default_mailer

BREVO_API_KEY: str = env.str("BREVO_API_KEY", default="")
BREVO_API_URL: str = env.str("BREVO_API_URL", default="https://api.brevo.com/v3/smtp/email")
_configured_email_backend: str = env.str("EMAIL_BACKEND", default="").strip()
_default_email_backend: str = (
    _configured_email_backend or "django.core.mail.backends.console.EmailBackend"
)

MAILERS = {
    "default": build_default_mailer(
        backend=_default_email_backend,
        host=env.str("EMAIL_HOST", default="smtp-relay.brevo.com"),
        port=env.int("EMAIL_PORT", default=587),
        username=env.str("EMAIL_HOST_USER", default=""),
        password=env.str("EMAIL_HOST_PASSWORD", default=""),
        use_tls=env.bool("EMAIL_USE_TLS", default=True),
        use_ssl=env.bool("EMAIL_USE_SSL", default=False),
        timeout=env.int("EMAIL_TIMEOUT", default=15),
        brevo_api_key=BREVO_API_KEY,
        brevo_api_url=BREVO_API_URL,
    )
}
DEFAULT_FROM_EMAIL: str = env.str("DEFAULT_FROM_EMAIL", default="noreply@example.com")
SCHEDULER_TOKEN: str = env.str("SCHEDULER_TOKEN", default="")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {
            "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "simple",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}
