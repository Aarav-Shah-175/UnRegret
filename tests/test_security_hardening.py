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
    """Privacy, terms, 404 page, and git-tracked secret hygiene pass."""
    priv_html = client.get("/privacy/").content.decode("utf-8")
    assert "Google Limited Use" in priv_html
    assert "gmail.readonly" in priv_html
    assert 'href="/memory/"' in priv_html
    assert "Effective" in priv_html
    assert "How long data is kept" in priv_html
    assert "mailto:" in priv_html

    terms_resp = client.get("/terms/")
    assert terms_resp.status_code == 200
    assert "Terms of Service" in terms_resp.content.decode("utf-8")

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


@pytest.mark.django_db
def test_social_only_disables_signup_reset_and_proxy_ratelimit_isolates_clients() -> None:
    """Google-only auth disables email signup/reset routes; proxy IP & form throttling enforce."""
    anon = Client()
    for blocked_path in ("/accounts/signup/", "/accounts/password/reset/"):
        assert anon.get(blocked_path).status_code == 404
        assert anon.post(blocked_path, {"email": "test@example.com"}).status_code == 404

    # When proxy headers are untrusted (default local/dev), spoofed XFF cannot bypass REMOTE_ADDR
    with override_settings(DEBUG=True, AUTH_RATE_LIMIT_RPM=1, TRUST_PROXY_IP_HEADERS=False):
        r1 = anon.post(
            "/accounts/dev-login/",
            {"email": "spoof1@example.com"},
            REMOTE_ADDR="198.51.100.10",
            HTTP_X_FORWARDED_FOR="203.0.113.1",
        )
        assert r1.status_code == 302
        r2 = anon.post(
            "/accounts/dev-login/",
            {"email": "spoof2@example.com"},
            REMOTE_ADDR="198.51.100.10",
            HTTP_X_FORWARDED_FOR="203.0.113.2",
        )
        assert r2.status_code == 429

    # Behind Render's trusted reverse proxy, distinct XFF client IPs get independent buckets
    with override_settings(DEBUG=True, AUTH_RATE_LIMIT_RPM=1, TRUST_PROXY_IP_HEADERS=True):
        c1 = anon.post(
            "/accounts/dev-login/",
            {"email": "real1@example.com"},
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.21, 10.0.0.1",
        )
        assert c1.status_code == 302
        c2 = anon.post(
            "/accounts/dev-login/",
            {"email": "real2@example.com"},
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.22, 10.0.0.1",
        )
        assert c2.status_code == 302
        c2_repeat = anon.post(
            "/accounts/dev-login/",
            {"email": "real2b@example.com"},
            REMOTE_ADDR="10.0.0.1",
            HTTP_X_FORWARDED_FOR="203.0.113.22, 10.0.0.1",
        )
        assert c2_repeat.status_code == 429

    # Form POST endpoints enforce FORM_RATE_LIMIT_RPM cleanly
    form_client, _ = _signed_in_client("formlimit@example.com")
    with override_settings(FORM_RATE_LIMIT_RPM=2):
        assert (
            form_client.post(
                "/ledger/period-mode/", {"period_tracking_mode": "calendar_month"}
            ).status_code
            == 302
        )
        assert (
            form_client.post(
                "/ledger/period-mode/", {"period_tracking_mode": "billing_cycle"}
            ).status_code
            == 302
        )
        throttled = form_client.post(
            "/ledger/period-mode/", {"period_tracking_mode": "calendar_month"}
        )
        assert throttled.status_code == 429
        assert "Retry-After" in throttled.headers


@pytest.mark.django_db
def test_error_templates_and_htmx_error_handler_present() -> None:
    """Custom 400/403/404/429/500 templates exist cleanly and app.js handles HTMX errors."""
    from django.template.loader import render_to_string

    for tpl in ("400.html", "403.html", "404.html", "429.html", "500.html"):
        rendered = render_to_string(tpl, {"app_name": "UnRegret"})
        assert "UnRegret" in rendered

    app_js = (_BASE_DIR / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "htmx:responseError" in app_js
    assert "htmx-error-banner" in app_js


@pytest.mark.django_db
def test_list_views_paginate_cleanly_and_keep_queries_bounded() -> None:
    """Ledger, queue, memory, and notifications paginate large lists without N+1 explosions."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client, user = _signed_in_client("paginated@example.com")
    now_dt = timezone.now()

    for i in range(15):
        item = Commitment.objects.create(
            user=user,
            merchant=f"Service-{i:02d}",
            category="Software",
            amount=Decimal("499.00"),
            billing_cycle="monthly",
        )
        PromisePlan.objects.create(commitment=item, promised_uses_per_month=8)
        Commitment.objects.create(
            user=user,
            merchant=f"Draft-{i:02d}",
            category="Other",
            amount=Decimal("199.00"),
            billing_cycle="monthly",
            confirmed=False,
        )

    for i in range(24):
        MemoryNote.objects.create(user=user, kind="custom", text=f"Memory note #{i:02d}")
        Notification.objects.create(
            user=user,
            kind=Notification.Kind.CHECKIN,
            due_at=now_dt - timedelta(minutes=i),
            payload={"title": f"Alert #{i:02d}", "body": "Reminder"},
            idempotency_key=f"pag:{user.pk}:{i}",
        )

    with CaptureQueriesContext(connection) as ledger_q:
        p1 = client.get("/ledger/?status=active").content.decode("utf-8")
    assert len(ledger_q) <= 22
    assert "Page 1 of 2" in p1
    assert "status=active&amp;page=2" in p1
    assert len(re.findall(r'id="ledger-card-\d+"', p1)) == 12

    p2 = client.get("/ledger/?status=active&page=2").content.decode("utf-8")
    assert "Page 2 of 2" in p2
    assert len(re.findall(r'id="ledger-card-\d+"', p2)) == 3

    with CaptureQueriesContext(connection) as q_ctx:
        q1 = client.get("/check/").content.decode("utf-8")
    assert len(q_ctx) <= 12
    assert "Waiting for your tap (15)" in q1
    assert "Page 1 of 2" in q1

    m1 = client.get("/memory/").content.decode("utf-8")
    assert "Saved memory items (24)" in m1
    assert "Page 1 of 2" in m1

    with CaptureQueriesContext(connection) as notif_q:
        n1 = client.get("/notifications/").content.decode("utf-8")
    assert len(notif_q) <= 10
    assert "Page 1 of 2" in n1
    n2 = client.get("/notifications/?page=2").content.decode("utf-8")
    assert "Page 2 of 2" in n2
    assert "Alert #23" in n2
