"""URL routes for accounts, onboarding, settings, and delete-my-data."""

from django.urls import URLPattern, path

from accounts.views import (
    delete_data_view,
    demo_login_view,
    dev_login_view,
    export_data_view,
    login_view,
    logout_view,
    onboarding_view,
    post_login_view,
    privacy_view,
    settings_view,
    terms_view,
)

app_name = "accounts"

urlpatterns: list[URLPattern] = [
    path("accounts/login/", login_view, name="login"),
    path("accounts/logout/", logout_view, name="logout"),
    path("accounts/demo-login/", demo_login_view, name="demo_login"),
    path("accounts/dev-login/", dev_login_view, name="dev_login"),
    path("accounts/post-login/", post_login_view, name="post_login"),
    path("onboarding/", onboarding_view, name="onboarding"),
    path("settings/", settings_view, name="settings"),
    path("settings/export.json", export_data_view, name="export_data"),
    path("settings/delete-data/", delete_data_view, name="delete_data"),
    path("privacy/", privacy_view, name="privacy"),
    path("terms/", terms_view, name="terms"),
]
