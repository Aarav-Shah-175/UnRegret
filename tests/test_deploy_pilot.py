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
    """Verify Procfile, .python-version, DEPLOY.md, and PILOT_CHECKLIST.md include essentials."""
    procfile = (BASE_DIR / "Procfile").read_text(encoding="utf-8")
    assert "python manage.py migrate --noinput" in procfile
    assert "python manage.py collectstatic --noinput" in procfile
    assert "gunicorn config.wsgi:application" in procfile

    python_version = (BASE_DIR / ".python-version").read_text(encoding="utf-8").strip()
    assert python_version.startswith("3.12")

    deploy_doc = (BASE_DIR / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
    for required_token in (
        "config.settings.prod",
        "DATABASE_URL",
        "CSRF_TRUSTED_ORIGINS",
        "SCHEDULER_TOKEN",
        "/accounts/google/login/callback/",
        "/gmail/callback/",
        "smtp-relay.brevo.com",
    ):
        assert required_token in deploy_doc

    pilot_doc = (BASE_DIR / "docs" / "PILOT_CHECKLIST.md").read_text(encoding="utf-8")
    for required_token in ("18+", "gmail.readonly", "100", "7 days", "/settings/export.json"):
        assert required_token in pilot_doc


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
