"""Production Django settings with strict security defaults."""

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False
SECRET_KEY: str = env.str("SECRET_KEY")

_raw_hosts: list[str] = [h.strip() for h in env.list("ALLOWED_HOSTS", default=[]) if h.strip()]
# Translate "*.onrender.com" env convenience syntax to Django's leading-dot ".onrender.com"
ALLOWED_HOSTS: list[str] = [f".{h[2:]}" if h.startswith("*.") else h for h in _raw_hosts]
RENDER_EXTERNAL_HOSTNAME: str = env.str("RENDER_EXTERNAL_HOSTNAME", default="").strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set ALLOWED_HOSTS (or RENDER_EXTERNAL_HOSTNAME) in production.")

SECURE_SSL_REDIRECT: bool = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT: list[str] = [r"^health/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14

_csrf_origins: list[str] = [
    origin.strip() for origin in env.list("CSRF_TRUSTED_ORIGINS", default=[]) if origin.strip()
]
if RENDER_EXTERNAL_HOSTNAME:
    _render_origin = f"https://{RENDER_EXTERNAL_HOSTNAME}"
    if _render_origin not in _csrf_origins:
        _csrf_origins.append(_render_origin)
CSRF_TRUSTED_ORIGINS: list[str] = _csrf_origins

SECURE_HSTS_SECONDS: int = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
TRUST_PROXY_IP_HEADERS: bool = env.bool("TRUST_PROXY_IP_HEADERS", default=True)
WHITENOISE_MAX_AGE: int = env.int("WHITENOISE_MAX_AGE", default=86400)

# Share rate-limit counters, Allauth throttling, and AI token budgets across workers/restarts.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "unregret_cache",
        "TIMEOUT": 3600,
        "OPTIONS": {
            "MAX_ENTRIES": 5000,
            "CULL_FREQUENCY": 4,
        },
    }
}

# Render Free blocks outbound SMTP ports (25/465/587): use Brevo HTTP API when BREVO_API_KEY is set
if not env.str("EMAIL_BACKEND", default="").strip() and BREVO_API_KEY:
    MAILERS = {
        "default": build_default_mailer(
            backend="notifications.email_backends.BrevoApiEmailBackend",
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
