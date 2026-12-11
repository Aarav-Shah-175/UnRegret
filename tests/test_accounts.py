"""Tests for Phase 2 models, Google auth config, dev login, onboarding, settings, and isolation."""

from datetime import date, time
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.utils import timezone

from accounts.models import PreferenceWeight, UserProfile
from accounts.services import format_money
from ai.models import AiNote, MemoryNote
from gmail_sync.models import GmailConnection
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.models import Notification, PromptLog
from reports.models import MonthlyReview

User = get_user_model()


def test_format_money_indian_and_western() -> None:
    """Currency formatter applies Indian lakh/crore grouping for INR and standard for USD."""
    assert format_money(123456, "INR", "en-IN") == "₹1,23,456"
    assert format_money(Decimal("123456.50"), "INR", "en-IN") == "₹1,23,456.50"
    assert format_money(123456, "USD", "en-US") == "$123,456"


def test_google_oauth_uses_basic_scopes_only() -> None:
    """Sign-in Google config requests only openid, email, and profile (never Gmail)."""
    from django.conf import settings

    google_cfg = settings.SOCIALACCOUNT_PROVIDERS["google"]
    assert set(google_cfg["SCOPE"]) == {"openid", "email", "profile"}
    assert "gmail" not in " ".join(google_cfg["SCOPE"]).lower()


@pytest.mark.django_db
def test_user_creation_provisions_profile_automatically() -> None:
    """Creating a User auto-creates a UserProfile via post_save signal."""
    user = User.objects.create_user(username="maya", email="maya@example.com")
    assert hasattr(user, "profile")
    assert user.profile.role == UserProfile.Role.EMPLOYEE
    assert user.profile.age_confirmed is False


@pytest.mark.django_db
def test_dev_login_works_in_debug_and_redirects_to_onboarding(client: Client) -> None:
    """DEBUG-only dev login creates/signs in user and starts onboarding."""
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": "student@example.com"})
        assert resp.status_code == 302
        assert resp.url == "/accounts/post-login/"

        follow = client.get(resp.url)
        assert follow.status_code == 302
        assert follow.url == "/onboarding/"


@pytest.mark.django_db
def test_dev_login_disabled_when_debug_false(client: Client) -> None:
    """Dev login must return 404 when DEBUG is False."""
    with override_settings(DEBUG=False):
        resp = client.post("/accounts/dev-login/", {"email": "attacker@example.com"})
        assert resp.status_code == 404


@pytest.mark.django_db
def test_onboarding_persists_answers_and_skips(client: Client) -> None:
    """Onboarding saves step answers, supports skips, and updates dashboard modules."""
    with override_settings(DEBUG=True):
        client.post("/accounts/dev-login/", {"email": "onboard@example.com"})

    # Step 1: Role = Student
    r1 = client.post("/onboarding/?step=1", {"step": "1", "role": "student", "action": "next"})
    assert r1.status_code == 302
    assert r1.url == "/onboarding/?step=2"

    # Step 2: Skip budget
    r2 = client.post("/onboarding/?step=2", {"step": "2", "action": "skip"})
    assert r2.status_code == 302
    assert r2.url == "/onboarding/?step=3"

    # Step 3: Purposes = track + worth
    r3 = client.post(
        "/onboarding/?step=3",
        {"step": "3", "purposes": ["track", "worth"], "action": "next"},
    )
    assert r3.status_code == 302
    assert r3.url == "/onboarding/?step=4"

    # Step 4: Frequency + quiet hours + under 18 (age_confirmed unchecked)
    r4 = client.post(
        "/onboarding/?step=4",
        {
            "step": "4",
            "check_in_frequency": "weekly",
            "quiet_hours_start": "23:00",
            "quiet_hours_end": "07:00",
            "action": "next",
        },
    )
    assert r4.status_code == 302
    assert r4.url == "/"

    user = User.objects.get(email="onboard@example.com")
    profile = user.profile
    assert profile.role == "student"
    assert profile.monthly_budget is None
    assert profile.purposes == ["track", "worth"]
    assert profile.check_in_frequency == "weekly"
    assert profile.age_confirmed is False
    assert profile.can_connect_gmail is False
    assert profile.onboarding_completed is True

    dash = client.get("/")
    assert dash.status_code == 200
    body = dash.content.decode("utf-8")
    assert "Manual-entry mode active" in body
    assert "Keep track of money" in body
    assert "Calm renewal nudges" not in body


@pytest.mark.django_db
def test_settings_update_and_custom_interval_validation(client: Client) -> None:
    """Settings validates custom cadence days and persists updates cleanly."""
    with override_settings(DEBUG=True):
        client.post("/accounts/dev-login/", {"email": "prefs@example.com"})

    bad = client.post(
        "/settings/",
        {
            "role": "business",
            "currency": "INR",
            "locale": "en-IN",
            "monthly_budget": "123456",
            "purposes": ["track", "advice"],
            "check_in_frequency": "custom",
            "quiet_hours_start": "22:30",
            "quiet_hours_end": "07:30",
            "ask_less": "on",
            "age_confirmed": "on",
        },
    )
    assert bad.status_code == 200
    assert "Enter how many days between check-ins" in bad.content.decode("utf-8")

    ok = client.post(
        "/settings/",
        {
            "role": "business",
            "currency": "INR",
            "locale": "en-IN",
            "monthly_budget": "123456",
            "purposes": ["track", "advice"],
            "check_in_frequency": "custom",
            "custom_check_in_days": "4",
            "quiet_hours_start": "22:30",
            "quiet_hours_end": "07:30",
            "ask_less": "on",
            "age_confirmed": "on",
        },
    )
    assert ok.status_code == 302
    profile = User.objects.get(email="prefs@example.com").profile
    assert profile.role == "business"
    assert profile.monthly_budget == Decimal("123456.00")
    assert profile.custom_check_in_days == 4
    assert profile.ask_less is True
    assert profile.age_confirmed is True
    assert profile.can_connect_gmail is True

    page = client.get("/settings/").content.decode("utf-8")
    assert "₹1,23,456" in page


@pytest.mark.django_db
def test_cross_user_isolation_and_delete_my_data(client: Client) -> None:
    """User A sees only their own profile and deleting User A preserves User B completely."""
    user_a = User.objects.create_user(username="user_a", email="a@example.com")
    user_b = User.objects.create_user(username="user_b", email="b@example.com")

    user_a.profile.role = UserProfile.Role.STUDENT
    user_a.profile.monthly_budget = Decimal("5000.00")
    user_a.profile.save()

    user_b.profile.role = UserProfile.Role.BUSINESS
    user_b.profile.monthly_budget = Decimal("99999.00")
    user_b.profile.quiet_hours_start = time(21, 0)
    user_b.profile.save()

    comm_a = Commitment.objects.create(
        user=user_a, merchant="Gym A", amount=Decimal("1000"), billing_cycle="monthly"
    )
    PromisePlan.objects.create(commitment=comm_a, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=comm_a, date=date(2026, 11, 20), count=2)
    PreferenceWeight.objects.create(user=user_a, commitment=comm_a, weight=4)
    MonthlyReview.objects.create(
        user=user_a, commitment=comm_a, month=date(2026, 11, 1), actual_use=2, verdict="regret"
    )
    MemoryNote.objects.create(user=user_a, kind="goal", text="User A private note")
    AiNote.objects.create(commitment=comm_a, text="Sample", facts_used={"uses": 2})
    GmailConnection.objects.create(user=user_a, encrypted_refresh_token=b"enc-a", status="revoked")
    PromptLog.objects.create(user=user_a, question_key="q1", skipped=False)
    Notification.objects.create(
        user=user_a,
        kind="checkin",
        due_at=timezone.now(),
        payload={"msg": "a"},
        idempotency_key="notif-a-1",
    )

    comm_b = Commitment.objects.create(
        user=user_b, merchant="Secret B", amount=Decimal("7777"), billing_cycle="monthly"
    )
    MemoryNote.objects.create(user=user_b, kind="goal", text="User B secret note")
    Notification.objects.create(
        user=user_b,
        kind="checkin",
        due_at=timezone.now(),
        payload={"msg": "b"},
        idempotency_key="notif-b-1",
    )

    # User A logs in and never sees User B's budget or data
    client.force_login(user_a)
    settings_html = client.get("/settings/").content.decode("utf-8")
    assert "₹5,000" in settings_html
    assert "99,999" not in settings_html
    assert Commitment.objects.filter(user=user_a).count() == 1
    assert Commitment.objects.filter(user=user_a, merchant="Secret B").count() == 0

    # Wrong confirmation word does not delete User A
    bad_del = client.post("/settings/delete-data/", {"confirmation": "nope"})
    assert bad_del.status_code == 200
    assert User.objects.filter(pk=user_a.pk).exists()

    # Exact DELETE erases all of User A's records and leaves User B untouched
    ok_del = client.post("/settings/delete-data/", {"confirmation": "DELETE"})
    assert ok_del.status_code == 302
    assert ok_del.url == "/accounts/login/?deleted=1"

    assert not User.objects.filter(pk=user_a.pk).exists()
    assert not Commitment.objects.filter(pk=comm_a.pk).exists()
    assert not MemoryNote.objects.filter(text="User A private note").exists()
    assert not Notification.objects.filter(idempotency_key="notif-a-1").exists()

    # User B remains completely intact
    assert User.objects.filter(pk=user_b.pk).exists()
    assert Commitment.objects.filter(pk=comm_b.pk, user=user_b).exists()
    assert MemoryNote.objects.filter(user=user_b, text="User B secret note").exists()
    assert Notification.objects.filter(user=user_b, idempotency_key="notif-b-1").exists()


@pytest.mark.django_db
def test_env_gated_demo_login_requires_flag_and_valid_passcode(client: Client) -> None:
    """Demo login stays 404 unless DEMO_LOGIN_ENABLED + DEMO_LOGIN_PASSWORD are both set."""
    # Disabled by default
    with override_settings(DEBUG=False, DEMO_LOGIN_ENABLED=False, DEMO_LOGIN_PASSWORD=""):
        assert "Preview workspace" not in client.get("/accounts/login/").content.decode("utf-8")
        assert client.post("/accounts/demo-login/", {"passcode": "anything"}).status_code == 404

    # Flag enabled without passcode must stay closed (404)
    with override_settings(DEBUG=False, DEMO_LOGIN_ENABLED=True, DEMO_LOGIN_PASSWORD=""):
        assert "Preview workspace" not in client.get("/accounts/login/").content.decode("utf-8")
        assert client.post("/accounts/demo-login/", {"passcode": ""}).status_code == 404

    # Enabled with passcode in prod mode (DEBUG=False): wrong passcode -> 403, right -> 302 + seeded
    with override_settings(
        DEBUG=False,
        DEMO_LOGIN_ENABLED=True,
        DEMO_LOGIN_EMAIL="demo-prod@unregret.local",
        DEMO_LOGIN_PASSWORD="correct-demo-passcode",  # noqa: S106
    ):
        assert client.get("/accounts/demo-login/").status_code == 405
        login_html = client.get("/accounts/login/").content.decode("utf-8")
        assert "Preview workspace" in login_html
        assert 'id="id_demo_passcode"' in login_html
        assert 'data-password-toggle="id_demo_passcode"' in login_html
        assert 'aria-controls="id_demo_passcode"' in login_html
        assert 'aria-pressed="false"' in login_html
        assert 'aria-label="Show access code"' in login_html

        bad = client.post("/accounts/demo-login/", {"passcode": "wrong-pass"})
        assert bad.status_code == 403
        assert "did not match" in bad.content.decode("utf-8")

        ok = client.post("/accounts/demo-login/", {"passcode": "correct-demo-passcode"})
        assert ok.status_code == 302
        assert ok.url == "/"

        dash_html = client.get("/").content.decode("utf-8")
        assert "CityFit Gym" in dash_html
        demo_user = User.objects.get(email="demo-prod@unregret.local")
        assert Commitment.objects.filter(user=demo_user, confirmed=True).count() == 4
