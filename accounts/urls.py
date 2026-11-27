"""URL routes for accounts, onboarding, settings, and delete-my-data."""

from django.conf import settings
from django.urls import URLPattern, path

from accounts.views import (
    delete_data_view,
    dev_login_view,
    login_view,
    logout_view,
    onboarding_view,
    post_login_view,
    settings_view,
)

app_name = "accounts"

urlpatterns: list[URLPattern] = [
    path("accounts/login/", login_view, name="login"),
    path("accounts/logout/", logout_view, name="logout"),
    path("accounts/post-login/", post_login_view, name="post_login"),
    path("onboarding/", onboarding_view, name="onboarding"),
    path("settings/", settings_view, name="settings"),
    path("settings/delete-data/", delete_data_view, name="delete_data"),
]

if settings.DEBUG:
    urlpatterns.append(path("accounts/dev-login/", dev_login_view, name="dev_login"))
