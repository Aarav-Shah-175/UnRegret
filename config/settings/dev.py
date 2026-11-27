"""Development Django settings for local work and tests."""

from .base import *

DEBUG: bool = env.bool("DEBUG", default=True)
SECRET_KEY: str = env.str(
    "SECRET_KEY",
    default="dev-only-insecure-secret-key-replace-in-prod",
)
ALLOWED_HOSTS: list[str] = env.list(
    "ALLOWED_HOSTS",
    default=["localhost", "127.0.0.1", "testserver"],
)

WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}
