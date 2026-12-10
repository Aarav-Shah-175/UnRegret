"""Phase 10 tests for production deployment assets, WSGI/collectstatic, and cron webhook."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from django.test import override_settings

BASE_DIR = Path(django_settings.BASE_DIR)


def test_deploy_and_pilot_artifacts_exist() -> None:
    """Verify Render build.sh, Procfile, .python-version, .env.example, and pilot docs."""
    procfile = (BASE_DIR / "Procfile").read_text(encoding="utf-8")
    assert "python manage.py migrate --noinput" in procfile
    assert "python manage.py collectstatic --noinput" in procfile
    assert "gunicorn config.wsgi:application" in procfile

    build_sh = (BASE_DIR / "build.sh").read_text(encoding="utf-8")
    assert "set -o errexit" in build_sh
    assert "pip install -r requirements.txt" in build_sh
    assert "python manage.py collectstatic --noinput" in build_sh
    assert "python manage.py migrate --noinput" in build_sh

    python_version = (BASE_DIR / ".python-version").read_text(encoding="utf-8").strip()
    assert python_version == "3.12.10"

    env_example = (BASE_DIR / ".env.example").read_text(encoding="utf-8")
    for token in (
        "BREVO_API_KEY",
        "DATABASE_SSL_REQUIRE",
        "RENDER_EXTERNAL_HOSTNAME",
        "SCHEDULER_TOKEN",
    ):
        assert token in env_example

    deploy_doc = (BASE_DIR / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
    for required_token in (
        "config.settings.prod",
        "DATABASE_URL",
        "DATABASE_SSL_REQUIRE",
        "CSRF_TRUSTED_ORIGINS",
        "SCHEDULER_TOKEN",
        "BREVO_API_KEY",
        "https://api.brevo.com/v3/smtp/email",
        "./build.sh",
        "Neon",
        "Supabase",
        "/accounts/google/login/callback/",
        "/gmail/callback/",
    ):
        assert required_token in deploy_doc

    pilot_doc = (BASE_DIR / "docs" / "PILOT_CHECKLIST.md").read_text(encoding="utf-8")
    for required_token in ("18+", "gmail.readonly", "100", "7 days", "/settings/export.json"):
        assert required_token in pilot_doc


def test_prod_render_hosts_postgres_ssl_and_brevo_api_auto_config() -> None:
    """Verify prod settings handle *.onrender.com, Render hostname, Neon SSL, and Brevo API."""
    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.prod",
            "SECRET_KEY": (
                "prod-render-test-key-0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
            ),
            "ALLOWED_HOSTS": "*.onrender.com",
            "RENDER_EXTERNAL_HOSTNAME": "unregret-pilot.onrender.com",
            "CSRF_TRUSTED_ORIGINS": "https://*.onrender.com",
            "DATABASE_URL": "postgresql://demo:pass@ep-demo.us-east-2.aws.neon.tech/unregret",
            "EMAIL_BACKEND": "",
            "BREVO_API_KEY": "xkeysib-test-placeholder-value",
        }
    )
    script = (
        "import django; django.setup(); "
        "from django.conf import settings; "
        "assert '.onrender.com' in settings.ALLOWED_HOSTS; "
        "assert 'unregret-pilot.onrender.com' in settings.ALLOWED_HOSTS; "
        "assert 'https://*.onrender.com' in settings.CSRF_TRUSTED_ORIGINS; "
        "assert 'https://unregret-pilot.onrender.com' in settings.CSRF_TRUSTED_ORIGINS; "
        "assert settings.DATABASES['default']['ENGINE'] == 'django.db.backends.postgresql'; "
        "assert settings.DATABASES['default']['OPTIONS']['sslmode'] == 'require'; "
        "mailer = settings.MAILERS['default']; "
        "assert mailer['BACKEND'] == 'notifications.email_backends.BrevoApiEmailBackend'; "
        "assert mailer['OPTIONS']['api_key'] == 'xkeysib-test-placeholder-value'"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


def test_prod_wsgi_and_collectstatic_build_manifest(tmp_path: Path) -> None:
    """Verify config.wsgi loads cleanly and CompressedManifestStaticFilesStorage succeeds."""
    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.prod",
            "SECRET_KEY": "prod-deploy-smoke-secret-key-at-least-32-chars",
            "ALLOWED_HOSTS": "pilot.example.com",
            "TEST_STATIC_ROOT": str(tmp_path),
        }
    )
    script = (
        "import os; from pathlib import Path; "
        "import django; from django.conf import settings; "
        "from django.core.management import call_command; "
        "from config.wsgi import application; "
        "assert callable(application); "
        "django.setup(); "
        "settings.STATIC_ROOT = Path(os.environ['TEST_STATIC_ROOT']); "
        "call_command('collectstatic', interactive=False, verbosity=0); "
        "assert (Path(settings.STATIC_ROOT) / 'staticfiles.json').exists()"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    assert (tmp_path / "staticfiles.json").exists()
    assert (tmp_path / "css" / "tokens.css").exists()


@pytest.mark.django_db
def test_notification_cron_endpoint_security_and_execution(client, monkeypatch) -> None:
    """Verify /notifications/cron/ stays 404 when unset, validates token, and returns counts."""
    cache.clear()
    try:
        with override_settings(SCHEDULER_TOKEN=""):
            disabled_resp = client.post("/notifications/cron/")
            assert disabled_resp.status_code == 404

        with override_settings(SCHEDULER_TOKEN="secret-cron-token-123"):  # noqa: S106
            get_resp = client.get("/notifications/cron/")
            assert get_resp.status_code == 405

            missing_resp = client.post("/notifications/cron/")
            assert missing_resp.status_code == 403

            wrong_resp = client.post(
                "/notifications/cron/",
                HTTP_X_SCHEDULER_TOKEN="wrong-token",  # noqa: S106
            )
            assert wrong_resp.status_code == 403

            calls: list[str] = []

            class _Report:
                users_scanned = 2
                checkins_created = 1
                regret_alerts_created = 0
                renewals_created = 1
                monthly_reports_created = 0
                gmail_syncs_run = 0
                gmail_items_queued = 0
                memory_summaries_refreshed = 1
                emails_sent = 1
                quiet_deferred = 0
                dry_run = False
                duration_ms = 12

            def _fake_run_scheduled_jobs():
                calls.append("ran")
                from dataclasses import dataclass

                @dataclass(frozen=True)
                class _R:
                    users_scanned: int = _Report.users_scanned
                    checkins_created: int = _Report.checkins_created
                    regret_alerts_created: int = _Report.regret_alerts_created
                    renewals_created: int = _Report.renewals_created
                    monthly_reports_created: int = _Report.monthly_reports_created
                    gmail_syncs_run: int = _Report.gmail_syncs_run
                    gmail_items_queued: int = _Report.gmail_items_queued
                    memory_summaries_refreshed: int = _Report.memory_summaries_refreshed
                    emails_sent: int = _Report.emails_sent
                    quiet_deferred: int = _Report.quiet_deferred
                    dry_run: bool = _Report.dry_run
                    duration_ms: int = _Report.duration_ms

                return _R()

            monkeypatch.setattr("notifications.views.run_scheduled_jobs", _fake_run_scheduled_jobs)

            header_resp = client.post(
                "/notifications/cron/",
                HTTP_X_SCHEDULER_TOKEN="secret-cron-token-123",  # noqa: S106
            )
            assert header_resp.status_code == 200
            payload = header_resp.json()
            assert payload["status"] == "ok"
            assert payload["users_scanned"] == 2
            assert payload["emails_sent"] == 1
            assert "email" not in "".join(payload.keys()).replace("emails_sent", "")

            bearer_resp = client.post(
                "/notifications/cron/",
                HTTP_AUTHORIZATION="Bearer secret-cron-token-123",
            )
            assert bearer_resp.status_code == 200
            assert len(calls) == 2

            # Remaining 6 of the 10-request/min IP quota (2 invalid + 2 valid + 6 = 10)
            for _ in range(6):
                ok = client.post(
                    "/notifications/cron/",
                    HTTP_X_SCHEDULER_TOKEN="secret-cron-token-123",  # noqa: S106
                )
                assert ok.status_code == 200

            throttled = client.post(
                "/notifications/cron/",
                HTTP_X_SCHEDULER_TOKEN="secret-cron-token-123",  # noqa: S106
            )
            assert throttled.status_code == 429
            assert "Retry-After" in throttled
    finally:
        cache.clear()


@pytest.mark.django_db
def test_production_ui_omits_demo_and_flag_badges(client) -> None:
    """User-facing views omit Demo skin links, footer AI/Gmail status, and env names."""
    banned_tokens = (
        "Demo skin",
        "Explore sample demo",
        "AI: On",
        "AI: Off",
        "Gmail: On",
        "Gmail: Off",
        "AI assist on",
        "Offline rules mode",
        "Fill sample receipt",
        "GMAIL_ENABLED",
        "AI_ENABLED",
        "FERNET_KEY",
        "/skin/",
    )

    with override_settings(AI_ENABLED=True, GMAIL_ENABLED=True):
        for path in ("/", "/accounts/login/", "/privacy/"):
            html = client.get(path).content.decode("utf-8")
            for token in banned_tokens:
                assert token not in html, f"Unexpected {token!r} on {path}"

        with override_settings(DEBUG=True):
            assert (
                client.post("/accounts/dev-login/", {"email": "ui-clean@example.com"}).status_code
                == 302
            )

        for path in ("/", "/check/", "/settings/", "/gmail/connect/"):
            html = client.get(path).content.decode("utf-8")
            for token in banned_tokens:
                assert token not in html, f"Unexpected {token!r} on {path}"

    # Verify /skin/* routes are unmounted in production (DEBUG=False)
    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.prod",
            "SECRET_KEY": ("prod-skin-gate-check-key-0123456789abcdefghijklmnopqrstuvwxyz"),
            "ALLOWED_HOSTS": "pilot.example.com",
        }
    )
    script = (
        "import django; django.setup(); "
        "from django.urls import reverse, NoReverseMatch; "
        "import pytest; "
        "raised = False\n"
        "try:\n"
        "    reverse('skin_dashboard')\n"
        "except NoReverseMatch:\n"
        "    raised = True\n"
        "assert raised"
    )
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"


@pytest.mark.django_db
def test_render_yaml_blueprint_and_health_db_probe_and_ssl_exempt(client, monkeypatch) -> None:
    """Verify render.yaml fields, /health/ 503 on DB error, and SSL redirect exemption."""
    render_yaml = (BASE_DIR / "render.yaml").read_text(encoding="utf-8")
    for token in (
        "type: web",
        "runtime: python",
        "plan: free",
        "buildCommand: ./build.sh",
        "--workers 1 --threads 4",
        "healthCheckPath: /health/",
        "unregret.onrender.com",
    ):
        assert token in render_yaml

    with override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^health/$"]):
        ok_resp = client.get("/health/")
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "ok"

    def _broken_cursor():
        raise RuntimeError("postgres unreachable postgresql://secret:pass@host/db")

    monkeypatch.setattr("config.views.connection.cursor", _broken_cursor)
    err_resp = client.get("/health/")
    assert err_resp.status_code == 503
    assert err_resp.json() == {"status": "error", "detail": "Database unavailable."}
    assert "secret:pass" not in err_resp.content.decode("utf-8")

    readme = (BASE_DIR / "README.md").read_text(encoding="utf-8")
    for doc_section in (
        "https://unregret.onrender.com",
        "## Tech Stack",
        "## Architecture Overview",
        "## Environment Variables",
        "SECRET_KEY",
        "DATABASE_URL",
        "DEMO_LOGIN_ENABLED",
    ):
        assert doc_section in readme
