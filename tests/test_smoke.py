"""Smoke tests verifying project setup, feature flags, and basic routes."""

import importlib
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings as django_settings
from django.template.loader import get_template
from django.test import Client, override_settings


def test_required_apps_installed() -> None:
    """All domain Django apps are registered cleanly."""
    expected = {"accounts", "ledger", "ai", "gmail_sync", "reports", "notifications"}
    installed = {cfg.name for cfg in apps.get_app_configs()}
    assert expected.issubset(installed)


def test_home_renders_without_ai_or_gmail(client: Client) -> None:
    """Landing status page renders cleanly when AI and Gmail are disabled."""
    response = client.get("/")
    assert response.status_code == 200
    body = response.content.decode("utf-8")
    assert "UnRegret" in body
    assert "favicon.svg" in body
    assert "favicon-32.png" in body
    assert '<meta name="description"' in body
    assert 'property="og:title"' in body
    assert 'property="og:description"' in body
    assert 'property="og:image"' in body
    assert "og-preview.png" in body
    assert body.count("accounts/login/") == 2
    assert "does not provide financial, legal, or" in body


def test_favicon_does_not_404(client: Client) -> None:
    """Legacy /favicon.ico serves bundled PNG/SVG favicon cleanly."""
    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response["Content-Type"].startswith(("image/png", "image/svg+xml"))


@pytest.mark.django_db
def test_health_endpoint_defaults(client: Client) -> None:
    """Health endpoint returns expected JSON payload with feature flags."""
    response = client.get("/health/")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "app": "UnRegret",
        "ai_enabled": False,
        "gmail_enabled": False,
    }


@pytest.mark.django_db
@override_settings(APP_NAME="CalmLedger")
def test_app_name_is_configurable(client: Client) -> None:
    """Changing APP_NAME updates rendered output and health response."""
    assert client.get("/health/").json()["app"] == "CalmLedger"
    assert "CalmLedger" in client.get("/").content.decode("utf-8")


def test_prod_settings_enforce_security_and_required_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production settings require SECRET_KEY/ALLOWED_HOSTS and harden cookies/HTTPS."""
    monkeypatch.setenv("SECRET_KEY", "prod-test-secret-value-long-enough")
    monkeypatch.setenv("ALLOWED_HOSTS", "unregret.example.com")
    prod = importlib.import_module("config.settings.prod")
    importlib.reload(prod)
    assert prod.DEBUG is False
    assert prod.SESSION_COOKIE_SECURE is True
    assert prod.CSRF_COOKIE_SECURE is True
    assert prod.SECURE_SSL_REDIRECT is True
    assert prod.X_FRAME_OPTIONS == "DENY"


def test_all_django_templates_compile_cleanly() -> None:
    """Every HTML template compiles without TemplateSyntaxError (catches split tags)."""
    templates_dir = Path(django_settings.BASE_DIR) / "templates"
    for path in sorted(templates_dir.rglob("*.html")):
        rel = path.relative_to(templates_dir).as_posix()
        get_template(rel)


def test_ui_polish_assets_and_reduced_motion_rules_present(client: Client) -> None:
    """Smooth transitions, accessible fallbacks, and chevron SVG asset are wired cleanly."""
    base_dir = Path(django_settings.BASE_DIR)
    chevron_svg = base_dir / "static" / "img" / "chevron-down.svg"
    app_css = (base_dir / "static" / "css" / "app.css").read_text(encoding="utf-8")
    app_js = (base_dir / "static" / "js" / "app.js").read_text(encoding="utf-8")

    assert chevron_svg.exists()
    assert "@view-transition" in app_css
    assert "@starting-style" in app_css
    assert "transition-behavior: allow-discrete" in app_css
    assert "::details-content" in app_css
    assert "appearance: base-select" in app_css
    assert "prefers-reduced-motion: reduce" in app_css
    assert "initRequestFeedback" in app_js
    assert "initDialogEnhancements" in app_js

    home_html = client.get("/").content.decode("utf-8")
    assert 'id="route-progress"' in home_html
    assert '<meta name="color-scheme" content="light dark">' in home_html
    assert "js/theme.js" in home_html
    assert "data-theme-toggle" in home_html


def test_dark_mode_tokens_icons_and_charts_wiring() -> None:
    """Theme script, adaptive SVG tokens, sun/moon icons, and dynamic Chart.js palette exist."""
    base_dir = Path(django_settings.BASE_DIR)
    tokens_css = (base_dir / "static" / "css" / "tokens.css").read_text(encoding="utf-8")
    theme_js = (base_dir / "static" / "js" / "theme.js").read_text(encoding="utf-8")
    charts_js = (base_dir / "static" / "js" / "charts.js").read_text(encoding="utf-8")
    icon_html = (base_dir / "templates" / "partials" / "icon.html").read_text(encoding="utf-8")

    assert "--color-cream-dark" in tokens_css
    assert 'html[data-theme="light"]' in tokens_css
    assert "prefers-color-scheme: dark" in tokens_css
    assert "light-dark(" in tokens_css
    assert "unregret:themechange" in theme_js
    assert "unregret:themechange" in charts_js
    assert "getComputedStyle(probe).color" in charts_js
    assert "--color-teal" in charts_js
    assert 'name == "sun"' in icon_html
    assert 'name == "moon"' in icon_html
