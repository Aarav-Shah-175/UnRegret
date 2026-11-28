"""Security, CSP, rate limiting, cross-user isolation, privacy, and performance tests."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from datetime import timedelta
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from ai.models import MemoryNote
from gmail_sync.crypto import encrypt_refresh_token
from gmail_sync.models import GmailConnection
from gmail_sync.services import GMAIL_READONLY_SCOPE
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.models import Notification
from reports.models import MonthlyReview

User = get_user_model()
_BASE_DIR = pathlib.Path(__file__).resolve().parent.parent


def _signed_in_client(email: str) -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.age_confirmed = True
    user.profile.monthly_budget = Decimal("6000.00")
    user.profile.save()
    return client, user


@pytest.mark.django_db
def test_strict_csp_headers_security_headers_and_zero_inline_scripts(client: Client) -> None:
    """Strict CSP blocks inline JS; zero executable inline scripts or inline handlers exist."""
    for url in ("/accounts/login/", "/privacy/"):
        resp = client.get(url)
        assert resp.status_code == 200
        csp = resp.headers.get("Content-Security-Policy", "")
        assert "script-src 'self'" in csp
        assert "script-src 'self' 'unsafe-inline'" not in csp
        assert "'unsafe-eval'" not in csp
        assert "object-src 'none'" in csp
        assert "frame-ancestors 'none'" in csp
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    inline_script_re = re.compile(r"<script(?![^>]*\bsrc=)(?![^>]*type=[\"']application/json[\"'])")
    inline_handler_re = re.compile(r"\bon(?:click|change|submit|load|error|input)\s*=", re.I)
    for tpl in (_BASE_DIR / "templates").rglob("*.html"):
        raw = tpl.read_text(encoding="utf-8")
        assert not inline_script_re.search(raw), f"Inline script found in {tpl}"
        assert not inline_handler_re.search(raw), f"Inline JS handler found in {tpl}"


@pytest.mark.django_db
def test_dev_login_disabled_without_debug_and_prod_deploy_check_passes() -> None:
    """Dev login returns 404 when DEBUG=False; prod deploy check runs cleanly."""
    anon = Client()
    with override_settings(DEBUG=False):
        assert anon.post("/accounts/dev-login/", {"email": "hacker@example.com"}).status_code == 404

    env = os.environ.copy()
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.prod",
            "SECRET_KEY": "prod-check-test-secret-key-with-plenty-entropy-0123456789",
            "ALLOWED_HOSTS": "unregret.example.com",
        }
    )
    proc = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy"],
        cwd=str(_BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout


@pytest.mark.django_db
def test_auth_and_ai_http_rate_limiting_returns_429() -> None:
    """Auth and AI HTTP POST endpoints enforce configured RPM limits calmly with HTTP 429."""
    anon = Client()
    with override_settings(DEBUG=True, AUTH_RATE_LIMIT_RPM=3):
        for i in range(3):
            resp = anon.post("/accounts/dev-login/", {"email": f"rl{i}@example.com"})
            assert resp.status_code == 302
        blocked = anon.post("/accounts/dev-login/", {"email": "rl3@example.com"})
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        assert "Slowing down" in blocked.content.decode("utf-8")

    auth_client, _ = _signed_in_client("airl@example.com")
    with override_settings(AI_HTTP_RPM_LIMIT=2):
        for _ in range(2):
            ok = auth_client.post(
                "/check/paste/",
                {"receipt_text": "StreamBox ₹649/month receipt"},
            )
            assert ok.status_code == 302
        ai_blocked = auth_client.post(
            "/check/paste/",
            {"receipt_text": "StreamBox ₹649/month receipt"},
        )
        assert ai_blocked.status_code == 429


@pytest.mark.django_db
def test_cross_user_isolation_across_every_resource_and_export() -> None:
    """User B gets 404 and zero data leaks across every user-owned resource & export."""
    _, user_a = _signed_in_client("iso-a@example.com")
    client_b, _ = _signed_in_client("iso-b@example.com")
    today = timezone.localdate()

    fkey = Fernet.generate_key().decode("utf-8")
    with override_settings(FERNET_KEY=fkey):
        GmailConnection.objects.create(
            user=user_a,
            encrypted_refresh_token=encrypt_refresh_token("1//top-secret-refresh-token"),
            scope=GMAIL_READONLY_SCOPE,
            status=GmailConnection.Status.CONNECTED,
        )

    item_a = Commitment.objects.create(
        user=user_a,
        merchant="PrivateVaultService",
        category="Security",
        amount=Decimal("1500.00"),
        billing_cycle="monthly",
        next_due=today + timedelta(days=5),
        cancel_deadline=today + timedelta(days=3),
    )
    PromisePlan.objects.create(commitment=item_a, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=item_a, date=today, count=2)

    draft_a = Commitment.objects.create(
        user=user_a,
        merchant="PrivatePendingReceipt",
        amount=Decimal("499.00"),
        billing_cycle="monthly",
        source=Commitment.Source.GMAIL,
        confirmed=False,
        sender_domain="private-sender.example",
        evidence_snippet="Private receipt snippet",
    )
    note_a = MemoryNote.objects.create(user=user_a, kind=MemoryNote.Kind.GOAL, text="Private goal")
    notif_a = Notification.objects.create(
        user=user_a,
        kind=Notification.Kind.CHECKIN,
        due_at=timezone.now(),
        payload={"title": "Private Alert Item", "body": "Only for A"},
        idempotency_key=f"iso:{user_a.pk}:1",
    )
    MonthlyReview.objects.create(
        user=user_a,
        commitment=item_a,
        month=today.replace(day=1),
        actual_use=2,
        verdict=MonthlyReview.Verdict.OKAY,
        renew_decision=MonthlyReview.RenewDecision.RENEW,
    )

    isolated_gets = [
        f"/ledger/{item_a.pk}/",
        f"/ledger/{item_a.pk}/edit/",
        f"/ledger/{item_a.pk}/promise/",
        f"/check/{draft_a.pk}/edit/",
    ]
    isolated_posts = [
        (f"/ledger/{item_a.pk}/checkin/", {"choice": "yes"}),
        (f"/ledger/{item_a.pk}/close/", {"status": "cancelled"}),
        (f"/ledger/{item_a.pk}/rate/", {"user_rating": "5"}),
        (f"/ledger/{item_a.pk}/note-reply/", {"question": "Keep?"}),
        (f"/check/{draft_a.pk}/confirm/", {}),
        (f"/check/{draft_a.pk}/dismiss/", {}),
        (f"/memory/{note_a.pk}/edit/", {"kind": "goal", "text": "Tampered"}),
        (f"/memory/{note_a.pk}/delete/", {}),
        (f"/notifications/{notif_a.pk}/read/", {}),
    ]

    for url in isolated_gets:
        assert client_b.get(url).status_code == 404
    for url, data in isolated_posts:
        assert client_b.post(url, data).status_code == 404

    for list_url in (
        "/",
        "/ledger/",
        "/check/",
        "/memory/",
        "/notifications/",
        "/reports/",
        "/reports/export.csv",
        "/settings/export.json",
    ):
        text = client_b.get(list_url).content.decode("utf-8")
        assert "PrivateVaultService" not in text
        assert "PrivatePendingReceipt" not in text
        assert "Private goal" not in text
        assert "Private Alert Item" not in text

    # User A's own JSON export must include their data cleanly while omitting encrypted secrets
    client_a, _ = _signed_in_client("iso-a@example.com")
    export_resp = client_a.get("/settings/export.json")
    assert export_resp.status_code == 200
    assert 'filename="unregret-data-export.json"' in export_resp["Content-Disposition"]
    raw_json = export_resp.content.decode("utf-8")
    assert "top-secret-refresh-token" not in raw_json
    assert "encrypted_refresh_token" not in raw_json
    parsed = json.loads(raw_json)
    assert parsed["gmail_connection"]["status"] == "connected"
    assert len(parsed["commitments"]) == 2
    assert len(parsed["monthly_reviews"]) == 1


@pytest.mark.django_db
def test_privacy_error_templates_and_repo_secret_hygiene(client: Client) -> None:
    """Privacy page, friendly 404 page, and git-tracked secret hygiene pass."""
    priv_html = client.get("/privacy/").content.decode("utf-8")
    assert "Google Limited Use" in priv_html
    assert "gmail.readonly" in priv_html

    missing = client.get("/this-route-does-not-exist-404/")
    assert missing.status_code == 404
    assert "We couldn't find that page" in missing.content.decode("utf-8")

    gitignore = (_BASE_DIR / ".gitignore").read_text(encoding="utf-8")
    for required_pattern in (".env", "db.sqlite3", "*.pem"):
        assert required_pattern in gitignore

    git_bin = shutil.which("git")
    assert git_bin is not None
    tracked = subprocess.run(  # noqa: S603 - hardcoded safe command args
        [git_bin, "ls-files"],
        cwd=str(_BASE_DIR),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert ".env" not in tracked
    assert "db.sqlite3" not in tracked


@pytest.mark.django_db
def test_seed_demo_idempotent_and_dashboard_queries_bounded() -> None:
    """seed_demo runs idempotently offline; dashboard stays under strict query budget."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    call_command("seed_demo")
    call_command("seed_demo")  # second call must stay idempotent

    demo_user = User.objects.get(email="demo@unregret.local")
    assert Commitment.objects.filter(user=demo_user, confirmed=True).count() == 4
    assert Commitment.objects.filter(user=demo_user, confirmed=False).count() == 1
    assert MemoryNote.objects.filter(user=demo_user).exists()

    client, _ = _signed_in_client("demo@unregret.local")
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get("/")
        assert resp.status_code == 200
    assert len(ctx) <= 22
