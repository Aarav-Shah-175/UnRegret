"""Tests for Phase 7 scheduler, cadence, quiet hours, etiquette, inbox, and emails."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from ai.models import MemoryNote
from gmail_sync.crypto import encrypt_refresh_token
from gmail_sync.models import GmailConnection
from gmail_sync.services import GMAIL_READONLY_SCOPE, GmailSyncOutcome
from ledger.models import Commitment, PromisePlan, UsageEvent
from ledger.services import summarize_user_dashboard
from notifications.cadence import interval_days_for_profile, is_within_quiet_hours
from notifications.models import Notification, PromptLog
from notifications.services import run_scheduled_jobs

User = get_user_model()
UTC = ZoneInfo("UTC")


def _signed_in_client(email: str) -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.age_confirmed = True
    user.profile.monthly_budget = Decimal("5000.00")
    user.profile.quiet_hours_start = time(22, 0)
    user.profile.quiet_hours_end = time(8, 0)
    user.profile.save()
    return client, user


def test_cadence_and_quiet_hours_pure_helpers() -> None:
    """Verify cadence intervals, ask-less doubling, and overnight/daytime quiet hours."""
    assert interval_days_for_profile("daily") == 1
    assert interval_days_for_profile("every_2_days") == 2
    assert interval_days_for_profile("every_5_days") == 5
    assert interval_days_for_profile("weekly") == 7
    assert interval_days_for_profile("custom", 10) == 10
    assert interval_days_for_profile("daily", ask_less=True) == 2
    assert interval_days_for_profile("weekly", ask_less=True) == 14

    # Overnight quiet window 22:00 -> 08:00
    assert is_within_quiet_hours(time(23, 15), time(22, 0), time(8, 0)) is True
    assert is_within_quiet_hours(time(7, 59), time(22, 0), time(8, 0)) is True
    assert is_within_quiet_hours(time(8, 0), time(22, 0), time(8, 0)) is False
    assert is_within_quiet_hours(time(14, 0), time(22, 0), time(8, 0)) is False

    # Same-day quiet window 13:00 -> 15:00
    assert is_within_quiet_hours(time(14, 15), time(13, 0), time(15, 0)) is True
    assert is_within_quiet_hours(time(15, 0), time(13, 0), time(15, 0)) is False


@pytest.mark.django_db
def test_question_etiquette_caps_cooldowns_and_skip_checkin() -> None:
    """Dashboard etiquette enforces skip cooldowns, no consecutive repeat, and daily caps."""
    client, user = _signed_in_client("etiquette@example.com")
    gym = Commitment.objects.create(
        user=user,
        merchant="AlphaGym",
        category="Fitness",
        amount=Decimal("1000.00"),
        billing_cycle="monthly",
    )
    notes = Commitment.objects.create(
        user=user,
        merchant="BetaNotes",
        category="Productivity",
        amount=Decimal("400.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=gym, promised_uses_per_month=10)
    PromisePlan.objects.create(commitment=notes, promised_uses_per_month=10)

    # First dashboard load shows a valid candidate (ordered by next_due, -updated_at, merchant)
    dash1 = summarize_user_dashboard(user)
    assert dash1.checkin_candidate is not None
    first = dash1.checkin_candidate.commitment
    other = notes if first.pk == gym.pk else gym

    # Tapping "Skip for now" logs skipped PromptLog without UsageEvent and switches to the other
    skip_resp = client.post(
        f"/ledger/{first.pk}/checkin/",
        {"choice": "skip", "surface": "dashboard"},
        HTTP_HX_REQUEST="true",
    )
    assert skip_resp.status_code == 200
    assert UsageEvent.objects.filter(commitment=first).count() == 0
    assert PromptLog.objects.filter(user=user, skipped=True).count() == 1

    dash2 = summarize_user_dashboard(user)
    assert dash2.checkin_candidate is not None
    assert dash2.checkin_candidate.commitment.pk == other.pk

    # Second prompt today ("yes" on other) hits default max 2/day limit
    client.post(
        f"/ledger/{other.pk}/checkin/",
        {"choice": "yes", "surface": "dashboard"},
    )
    dash3 = summarize_user_dashboard(user)
    assert dash3.checkin_candidate is None
    assert "caught up" in dash3.checkin_paused_message.lower()

    dash_html = client.get("/").content.decode("utf-8")
    assert "All caught up for now" in dash_html
    assert "Start tracking your first commitment" not in dash_html

    # Ask-less tightens daily limit to 1/day
    user.profile.ask_less = True
    user.profile.save()
    PromptLog.objects.filter(user=user).first().delete()  # leave 1 log today
    dash_ask_less = summarize_user_dashboard(user)
    assert dash_ask_less.checkin_candidate is None


@pytest.mark.django_db
def test_scheduler_idempotent_checkin_regret_renewal_and_console_email() -> None:
    """run_scheduled_jobs sends calm digest email and avoids duplicates across 15-min runs."""
    _, user = _signed_in_client("sched@example.com")
    ref_now = datetime(2026, 12, 10, 14, 0, tzinfo=UTC)
    today = ref_now.date()

    gym = Commitment.objects.create(
        user=user,
        merchant="CityFit Gym",
        category="Fitness",
        amount=Decimal("1200.00"),
        billing_cycle="monthly",
        next_due=today + timedelta(days=4),
        cancel_deadline=today + timedelta(days=5),
    )
    PromisePlan.objects.create(commitment=gym, promised_uses_per_month=12)
    UsageEvent.objects.create(commitment=gym, date=today, count=1)

    report1 = run_scheduled_jobs(now=ref_now, user_id=user.pk)
    assert report1.users_scanned == 1
    assert report1.checkins_created == 1
    assert report1.regret_alerts_created == 1
    assert report1.renewals_created == 1
    assert report1.emails_sent == 1
    assert len(mail.outbox) == 1
    assert "CityFit Gym" in mail.outbox[0].body
    assert "Guidance only" in mail.outbox[0].body

    user.profile.refresh_from_db()
    assert user.profile.next_reminder_at == ref_now + timedelta(days=2)

    # Simulate 15 minutes later -> completely idempotent (0 new notifications, 0 emails)
    report2 = run_scheduled_jobs(now=ref_now + timedelta(minutes=15), user_id=user.pk)
    assert report2.checkins_created == 0
    assert report2.regret_alerts_created == 0
    assert report2.renewals_created == 0
    assert report2.emails_sent == 0
    assert len(mail.outbox) == 1
    assert Notification.objects.filter(user=user).count() == 3


@pytest.mark.django_db
def test_quiet_hours_defers_notifications_and_settings_disables_email() -> None:
    """Quiet hours hold emails until awake hours, and email toggle switches to in-app only."""
    client, user = _signed_in_client("quiet@example.com")
    night_now = datetime(2026, 12, 10, 23, 30, tzinfo=UTC)
    morning_now = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)
    today = night_now.date()

    item = Commitment.objects.create(
        user=user,
        merchant="StreamBox",
        category="Streaming",
        amount=Decimal("649.00"),
        billing_cycle="monthly",
        cancel_deadline=today + timedelta(days=7),
    )
    PromisePlan.objects.create(commitment=item, promised_uses_per_month=8)

    night_report = run_scheduled_jobs(now=night_now, user_id=user.pk)
    assert night_report.checkins_created == 0
    assert night_report.regret_alerts_created == 1
    assert night_report.emails_sent == 0
    assert night_report.quiet_deferred == 1
    assert len(mail.outbox) == 0
    assert Notification.objects.get(user=user, kind=Notification.Kind.REGRET_WINDOW).sent_at is None

    morning_report = run_scheduled_jobs(now=morning_now, user_id=user.pk)
    assert morning_report.checkins_created == 1
    assert morning_report.emails_sent == 1
    assert len(mail.outbox) == 1
    assert (
        Notification.objects.get(user=user, kind=Notification.Kind.REGRET_WINDOW).sent_at
        is not None
    )

    # Turn off email reminders via Settings form
    settings_resp = client.post(
        "/settings/",
        {
            "role": user.profile.role,
            "currency": user.profile.currency,
            "locale": user.profile.locale,
            "check_in_frequency": user.profile.check_in_frequency,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "08:00",
            "age_confirmed": "on",
        },
    )
    assert settings_resp.status_code == 302
    user.profile.refresh_from_db()
    assert user.profile.email_reminders_enabled is False

    # Turn email toggle off -> in-app created & marked sent, 0 emails dispatched
    Commitment.objects.create(
        user=user,
        merchant="CloudDrive",
        category="Software",
        amount=Decimal("200.00"),
        billing_cycle="monthly",
        next_due=morning_now.date() + timedelta(days=2),
    )
    no_email_report = run_scheduled_jobs(now=morning_now + timedelta(minutes=30), user_id=user.pk)
    assert no_email_report.renewals_created == 1
    assert no_email_report.emails_sent == 0
    assert len(mail.outbox) == 1


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_scheduled_memory_and_gmail_respect_flags_and_cooldowns() -> None:
    """Memory refreshes with AI off via templates; Gmail sync & expiry respect flags/cooldowns."""
    _, user = _signed_in_client("syncsched@example.com")
    ref_now = datetime(2026, 12, 1, 14, 0, tzinfo=UTC)

    MemoryNote.objects.create(user=user, kind=MemoryNote.Kind.GOAL, text="Keep under ₹3000/mo")
    MemoryNote.objects.create(
        user=user, kind=MemoryNote.Kind.PREFERENCE, text="Prefers morning gym"
    )
    MemoryNote.objects.create(user=user, kind=MemoryNote.Kind.CUSTOM, text="Travels monthly")

    rep1 = run_scheduled_jobs(now=ref_now, user_id=user.pk)
    assert rep1.memory_summaries_refreshed == 1
    assert rep1.gmail_syncs_run == 0
    assert MemoryNote.objects.filter(user=user, kind=MemoryNote.Kind.SUMMARY).exists()

    # Cooldown prevents immediate re-summary on subsequent 15-min runs
    rep2 = run_scheduled_jobs(now=ref_now + timedelta(minutes=15), user_id=user.pk)
    assert rep2.memory_summaries_refreshed == 0

    with override_settings(GMAIL_ENABLED=True, FERNET_KEY="a" * 44):
        from cryptography.fernet import Fernet

        fkey = Fernet.generate_key().decode("utf-8")
        with override_settings(FERNET_KEY=fkey):
            conn = GmailConnection.objects.create(
                user=user,
                encrypted_refresh_token=encrypt_refresh_token("1//tok"),
                scope=GMAIL_READONLY_SCOPE,
                status=GmailConnection.Status.CONNECTED,
                last_sync=ref_now - timedelta(hours=8),
            )
            with patch(
                "notifications.services.sync_user_gmail",
                return_value=GmailSyncOutcome(
                    queued_count=2,
                    skipped_duplicates=0,
                    scanned_messages=4,
                    token_expired=True,
                    status_message="Expired mid-sync",
                ),
            ) as mock_sync:
                rep_gmail = run_scheduled_jobs(
                    now=ref_now + timedelta(hours=1),
                    user_id=user.pk,
                    skip_memory=True,
                )
                mock_sync.assert_called_once()
                assert rep_gmail.gmail_syncs_run == 1
                assert rep_gmail.gmail_items_queued == 2
                assert Notification.objects.filter(
                    user=user,
                    kind=Notification.Kind.GMAIL_RECONNECT,
                ).exists()
                conn.delete()


@pytest.mark.django_db
def test_dry_run_command_inbox_mark_read_and_cross_user_isolation() -> None:
    """CLI dry-run rolls back cleanly; Inbox/HTMX mark-read enforces strict request.user 404."""
    client_a, user_a = _signed_in_client("inbox-a@example.com")
    client_b, _ = _signed_in_client("inbox-b@example.com")
    ref_now = timezone.now().replace(hour=14, minute=0, second=0, microsecond=0)

    Commitment.objects.create(
        user=user_a,
        merchant="InboxItem",
        amount=Decimal("500.00"),
        billing_cycle="monthly",
        next_due=ref_now.date() + timedelta(days=2),
    )

    call_command(
        "run_scheduled_jobs",
        now=ref_now.isoformat(),
        user_id=user_a.pk,
        dry_run=True,
    )
    assert Notification.objects.filter(user=user_a).count() == 0
    assert len(mail.outbox) == 0

    call_command("run_scheduled_jobs", now=ref_now.isoformat(), user_id=user_a.pk)
    notifs = list(Notification.objects.filter(user=user_a))
    assert len(notifs) >= 1

    # User B cannot see or mark User A's notification
    inbox_b = client_b.get("/notifications/").content.decode("utf-8")
    assert "InboxItem" not in inbox_b
    assert client_b.post(f"/notifications/{notifs[0].pk}/read/").status_code == 404

    # User A marks one via HTMX then marks rest via mark-all-read
    inbox_a = client_a.get("/notifications/").content.decode("utf-8")
    assert "InboxItem" in inbox_a

    htmx_read = client_a.post(
        f"/notifications/{notifs[0].pk}/read/",
        HTTP_HX_REQUEST="true",
    )
    assert htmx_read.status_code == 200
    body = htmx_read.content.decode("utf-8")
    assert "Read" in body
    assert 'hx-swap-oob="outerHTML"' in body
    assert 'id="header-alerts-label"' in body

    mark_all = client_a.post("/notifications/mark-all-read/")
    assert mark_all.status_code == 302
    assert Notification.objects.filter(user=user_a, read_at__isnull=True).count() == 0


def test_django_mailer_builds_console_and_brevo_smtp_backends() -> None:
    """MAILERS['default'] accepts console offline and Brevo SMTP options cleanly."""
    from django.core import mail

    from config.settings.base import _build_default_mailer

    console_cfg = _build_default_mailer(
        backend="django.core.mail.backends.console.EmailBackend",
        host="smtp-relay.brevo.com",
        port=587,
        username="",
        password="",
        use_tls=True,
        use_ssl=False,
        timeout=15,
    )
    assert console_cfg == {"BACKEND": "django.core.mail.backends.console.EmailBackend"}

    smtp_cfg = _build_default_mailer(
        backend="django.core.mail.backends.smtp.EmailBackend",
        host="smtp-relay.brevo.com",
        port=587,
        username="relay-login@smtp-brevo.com",
        password="test-smtp-placeholder",
        use_tls=True,
        use_ssl=False,
        timeout=15,
    )
    assert smtp_cfg["BACKEND"] == "django.core.mail.backends.smtp.EmailBackend"
    assert smtp_cfg["OPTIONS"]["host"] == "smtp-relay.brevo.com"
    assert smtp_cfg["OPTIONS"]["port"] == 587
    assert smtp_cfg["OPTIONS"]["use_tls"] is True

    with override_settings(MAILERS={"default": console_cfg}):
        console_conn = mail.mailers["default"]
        assert console_conn.__class__.__name__ == "EmailBackend"

    with override_settings(MAILERS={"default": smtp_cfg}):
        smtp_conn = mail.mailers["default"]
        assert smtp_conn.host == "smtp-relay.brevo.com"
        assert smtp_conn.port == 587
        assert smtp_conn.username == "relay-login@smtp-brevo.com"
        assert smtp_conn.use_tls is True

    api_cfg = _build_default_mailer(
        backend="notifications.email_backends.BrevoApiEmailBackend",
        host="smtp-relay.brevo.com",
        port=587,
        username="",
        password="",
        use_tls=True,
        use_ssl=False,
        timeout=15,
        brevo_api_key="xkeysib-test-key",  # noqa: S106
        brevo_api_url="https://api.brevo.com/v3/smtp/email",
    )
    assert api_cfg["BACKEND"] == "notifications.email_backends.BrevoApiEmailBackend"
    assert api_cfg["OPTIONS"]["api_key"] == "xkeysib-test-key"  # noqa: S106
    assert api_cfg["OPTIONS"]["api_url"] == "https://api.brevo.com/v3/smtp/email"

    with override_settings(MAILERS={"default": api_cfg}):
        api_conn = mail.mailers["default"]
        assert api_conn.__class__.__name__ == "BrevoApiEmailBackend"
        assert api_conn.api_key == "xkeysib-test-key"  # noqa: S106


def test_brevo_api_email_backend_sends_payload_and_handles_errors() -> None:
    """BrevoApiEmailBackend posts Brevo v3 JSON over HTTPS and respects fail_silently."""
    import json
    from urllib.error import HTTPError

    from django.core.mail import EmailMultiAlternatives

    from notifications.email_backends import BrevoApiEmailBackend

    captured: dict[str, object] = {}

    class _FakeResp:
        status = 201

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    def _fake_urlopen(request, timeout=15):
        captured["url"] = request.full_url
        captured["method"] = request.get_method()
        captured["headers"] = {k.lower(): v for k, v in request.header_items()}
        captured["body"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _FakeResp()

    msg = EmailMultiAlternatives(
        subject="UnRegret check-in",
        body="Plain calm reminder.",
        from_email="UnRegret <noreply@example.com>",
        to=["Aarav <aarav@example.com>"],
        reply_to=["support@example.com"],
    )
    msg.attach_alternative("<p>HTML calm reminder.</p>", "text/html")

    backend = BrevoApiEmailBackend(
        api_key="xkeysib-live-placeholder",  # noqa: S106
        timeout=12,
    )
    with patch("notifications.email_backends.urlopen", side_effect=_fake_urlopen):
        sent = backend.send_messages([msg])

    assert sent == 1
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["method"] == "POST"
    assert captured["headers"]["api-key"] == "xkeysib-live-placeholder"
    assert captured["headers"]["content-type"] == "application/json"
    assert captured["body"]["sender"] == {"email": "noreply@example.com", "name": "UnRegret"}
    assert captured["body"]["to"] == [{"email": "aarav@example.com", "name": "Aarav"}]
    assert captured["body"]["replyTo"] == {"email": "support@example.com"}
    assert captured["body"]["textContent"] == "Plain calm reminder."
    assert captured["body"]["htmlContent"] == "<p>HTML calm reminder.</p>"

    def _raise_http_error(*_args, **_kwargs):
        raise HTTPError(
            "https://api.brevo.com/v3/smtp/email",
            401,
            "Unauthorized",
            hdrs=None,
            fp=None,
        )

    with (
        patch("notifications.email_backends.urlopen", side_effect=_raise_http_error),
        pytest.raises(RuntimeError, match="HTTP 401"),
    ):
        backend.send_messages([msg])

    silent_backend = BrevoApiEmailBackend(
        fail_silently=True,
        api_key="xkeysib-live-placeholder",  # noqa: S106
    )
    with patch("notifications.email_backends.urlopen", side_effect=_raise_http_error):
        assert silent_backend.send_messages([msg]) == 0


@pytest.mark.django_db
@override_settings(SCHEDULER_TOKEN="cron-test-token-500")
def test_cron_view_returns_clean_json_500_on_unexpected_exception(client: Client) -> None:
    """Unhandled scheduler failures return JSON 500 without leaking Python tracebacks."""
    with patch("notifications.views.run_scheduled_jobs", side_effect=RuntimeError("db timeout")):
        resp = client.post(
            "/notifications/cron/",
            HTTP_X_SCHEDULER_TOKEN="cron-test-token-500",
        )
    assert resp.status_code == 500
    assert resp["Content-Type"].startswith("application/json")
    body = resp.json()
    assert body["status"] == "error"
    assert "db timeout" not in resp.content.decode("utf-8")
    assert "Traceback" not in resp.content.decode("utf-8")
