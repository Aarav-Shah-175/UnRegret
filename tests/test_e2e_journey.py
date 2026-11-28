"""End-to-end integration test covering the complete main UnRegret user journey."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, override_settings
from django.utils import timezone

from ledger.models import Commitment
from notifications.models import Notification
from reports.models import MonthlyReview

User = get_user_model()


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_complete_user_journey_end_to_end() -> None:
    """Sign-in -> Onboarding -> Ledger -> Check-in -> Queue -> Scheduler -> Report -> Delete."""
    client = Client()
    email = "journey@example.com"
    today = timezone.localdate()

    # 1. Dev sign-in (new user starts onboarding)
    with override_settings(DEBUG=True):
        login_resp = client.post("/accounts/dev-login/", {"email": email})
        assert login_resp.status_code == 302
        assert login_resp.url == "/accounts/post-login/"
    assert client.get("/accounts/post-login/").url == "/onboarding/"

    # 2. Complete 4-step onboarding
    assert client.post("/onboarding/?step=1", {"role": "employee"}).status_code == 302
    assert (
        client.post(
            "/onboarding/?step=2",
            {"monthly_budget": "10000", "currency": "INR"},
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/onboarding/?step=3",
            {"purposes": ["track", "worth", "advice"]},
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/onboarding/?step=4",
            {
                "check_in_frequency": "daily",
                "quiet_hours_start": "22:00",
                "quiet_hours_end": "08:00",
                "age_confirmed": "on",
            },
        ).status_code
        == 302
    )

    user = User.objects.get(email=email)
    assert user.profile.onboarding_completed is True

    # 3. Add manual recurring commitment + monthly promise goal
    add_resp = client.post(
        "/ledger/add/",
        {
            "merchant": "CityFit Gym",
            "category": "Fitness",
            "amount": "1500.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "next_due": (today + timedelta(days=4)).isoformat(),
            "cancel_deadline": (today + timedelta(days=3)).isoformat(),
            "status": "active",
        },
    )
    gym = Commitment.objects.get(user=user, merchant="CityFit Gym")
    assert add_resp.status_code == 302
    assert add_resp.url == f"/ledger/{gym.pk}/promise/"

    assert (
        client.post(
            f"/ledger/{gym.pk}/promise/",
            {"action": "save", "promised_uses_per_month": "10"},
        ).status_code
        == 302
    )

    # 4. Log 1-tap HTMX check-in
    checkin_resp = client.post(
        f"/ledger/{gym.pk}/checkin/",
        {"choice": "yes", "surface": "dashboard"},
        HTTP_HX_REQUEST="true",
    )
    assert checkin_resp.status_code == 200
    assert "CityFit Gym" in checkin_resp.content.decode("utf-8")

    # 5. Paste a receipt offline (rules parser) and confirm into Regret Ledger
    assert (
        client.post(
            "/check/paste/",
            {"receipt_text": "StreamBox Cinema renewal ₹649/month billed Dec 15"},
        ).status_code
        == 302
    )
    draft = Commitment.objects.get(user=user, confirmed=False)
    assert (
        client.post(
            f"/check/{draft.pk}/confirm/",
            HTTP_HX_REQUEST="true",
        ).status_code
        == 200
    )
    draft.refresh_from_db()
    assert draft.confirmed is True

    # 6. Run scheduled jobs outside quiet hours & mark notification read in inbox
    day_now = timezone.now().replace(hour=14, minute=0, second=0, microsecond=0)
    call_command("run_scheduled_jobs", now=day_now.isoformat(), user_id=user.pk)
    notif = Notification.objects.filter(user=user).first()
    assert notif is not None
    assert client.post(f"/notifications/{notif.pk}/read/").status_code == 302
    notif.refresh_from_db()
    assert notif.read_at is not None

    # 7. Rate worthiness & persist allocation sliders
    assert (
        client.post(
            f"/ledger/{gym.pk}/rate/",
            {"user_rating": "4", "preference_weight": "5"},
        ).status_code
        == 302
    )
    assert (
        client.post(
            "/ledger/allocation/",
            {"discretionary_budget": "5000", f"weight_{gym.pk}": "5"},
        ).status_code
        == 302
    )

    # 8. Submit month-end review & download CSV report
    month_iso = today.strftime("%Y-%m")
    assert (
        client.post(
            f"/reports/?month={month_iso}",
            {
                f"actual_{gym.pk}": "8",
                f"rating_{gym.pk}": "4",
                f"verdict_{gym.pk}": "worth_it",
                f"renew_{gym.pk}": "renew",
            },
        ).status_code
        == 302
    )
    assert MonthlyReview.objects.filter(
        user=user,
        commitment=gym,
        renew_decision="renew",
    ).exists()

    csv_text = client.get(f"/reports/export.csv?month={month_iso}").content.decode("utf-8")
    assert "CityFit Gym" in csv_text
    assert "Renew" in csv_text

    # 9. Export JSON & permanently delete account data
    exported = json.loads(client.get("/settings/export.json").content.decode("utf-8"))
    assert exported["account"]["email"] == email
    assert len(exported["commitments"]) == 2

    del_resp = client.post("/settings/delete-data/", {"confirmation": "DELETE"})
    assert del_resp.status_code == 302
    assert del_resp.url == "/accounts/login/?deleted=1"
    assert not User.objects.filter(email=email).exists()
    assert Commitment.objects.filter(user_id=user.pk).count() == 0
