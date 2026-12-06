"""Integration, HTMX, persistence, and isolation tests for Phase 4 features."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.utils import timezone

from accounts.models import PreferenceWeight
from ledger.models import Commitment, PromisePlan, UsageEvent
from reports.models import MonthlyReview

User = get_user_model()


def _signed_in_client(email: str, *, role: str = "employee") -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.role = role
    user.profile.monthly_budget = Decimal("3000.00")
    user.profile.onboarding_completed = True
    user.profile.save()
    return client, user


@pytest.mark.django_db
def test_rating_and_importance_weight_persist_and_update_worth_htmx() -> None:
    """User ratings and 1-5 preference weights save cleanly and recompute worth score."""
    client, user = _signed_in_client("rater@example.com")
    today = timezone.localdate()

    item = Commitment.objects.create(
        user=user,
        merchant="CityFit Gym",
        category="Fitness",
        amount=Decimal("1200.00"),
        billing_cycle="monthly",
        cycle_start=today - timedelta(days=29),
        next_due=today + timedelta(days=10),
        cancel_deadline=today + timedelta(days=5),
    )
    PromisePlan.objects.create(commitment=item, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=item, date=today, count=6)  # 60%, cpu=200

    # Unrated default: 0.5*0.6 + 0.3*0.5 + 0.2*0.5 = 0.55
    initial_html = client.get(f"/ledger/{item.pk}/").content.decode("utf-8")
    assert "Worth score: 0.55" in initial_html

    # Rate 5/5 + weight 5 via HTMX
    resp = client.post(
        f"/ledger/{item.pk}/rate/",
        {"user_rating": "5", "preference_weight": "5"},
        HTTP_HX_REQUEST="true",
    )
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    # 0.5*0.6 + 0.3*0.5 + 0.2*1.0 = 0.65 -> Worth it!
    assert "Worth score: 0.65" in body
    assert "Worth it" in body
    assert 'id="detail-buddy-card"' in body
    assert 'hx-swap-oob="outerHTML"' in body

    assert PreferenceWeight.objects.get(user=user, commitment=item).weight == 5
    assert MonthlyReview.objects.get(user=user, commitment=item).user_rating == 5


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_template_buddy_notes_and_scoped_question_without_ai() -> None:
    """Tap replies and single-question box work deterministically when AI is off."""
    client, user = _signed_in_client("buddy@example.com")
    item = Commitment.objects.create(
        user=user,
        merchant="StreamBox",
        category="Streaming",
        amount=Decimal("600.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=item, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=item, date=timezone.localdate(), count=1)

    tap_resp = client.post(
        f"/ledger/{item.pk}/note-reply/",
        {"tap_reply": "How was this scored?"},
        HTTP_HX_REQUEST="true",
    )
    assert tap_resp.status_code == 200
    assert "50% goal fit" in tap_resp.content.decode("utf-8")

    ask_resp = client.post(
        f"/ledger/{item.pk}/note-reply/",
        {"question": "Should I pause or cancel?"},
    )
    assert ask_resp.status_code == 302
    assert ask_resp.url == f"/ledger/{item.pk}/"


@pytest.mark.django_db
def test_allocation_page_calculates_split_and_persists_slider_weights(client: Client) -> None:
    """Allocation page requires login, shows thin-data note below 3 items, and persists sliders."""
    assert client.get("/ledger/allocation/").status_code == 302

    auth_client, user = _signed_in_client("alloc@example.com")
    today = timezone.localdate()

    gym = Commitment.objects.create(
        user=user,
        merchant="CityFit",
        category="Fitness",
        amount=Decimal("1000.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=gym, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=gym, date=today, count=8)

    cloud = Commitment.objects.create(
        user=user,
        merchant="CloudSync",
        category="Software",
        amount=Decimal("500.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=cloud, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=cloud, date=today, count=2)

    page_html = auth_client.get("/ledger/allocation/").content.decode("utf-8")
    assert "CityFit" in page_html
    assert "CloudSync" in page_html
    assert "fewer than 3 active commitments" in page_html.lower()

    save_resp = auth_client.post(
        "/ledger/allocation/",
        {
            "discretionary_budget": "2000",
            f"weight_{gym.pk}": "5",
            f"weight_{cloud.pk}": "1",
        },
    )
    assert save_resp.status_code == 302
    assert save_resp.url == "/ledger/allocation/?budget=2000"
    assert PreferenceWeight.objects.get(user=user, commitment=gym).weight == 5
    assert PreferenceWeight.objects.get(user=user, commitment=cloud).weight == 1

    # Adding 3rd item clears < 3 thin-data warning
    notes = Commitment.objects.create(
        user=user,
        merchant="NoteBook",
        category="Learning",
        amount=Decimal("300.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=notes, promised_uses_per_month=10)
    full_html = auth_client.get("/ledger/allocation/").content.decode("utf-8")
    assert "fewer than 3 active commitments" not in full_html.lower()


@pytest.mark.django_db
def test_ledger_verdict_filters_and_renewal_badges() -> None:
    """Regret Ledger renders worth scores/recommendations and filters Worth it vs Regret."""
    client, user = _signed_in_client("filter@example.com")
    today = timezone.localdate()

    good_item = Commitment.objects.create(
        user=user,
        merchant="KeepApp",
        category="Tools",
        amount=Decimal("200.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=good_item, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=good_item, date=today, count=10)

    bad_item = Commitment.objects.create(
        user=user,
        merchant="SkipGym",
        category="Fitness",
        amount=Decimal("2500.00"),
        billing_cycle="monthly",
        cycle_start=today - timedelta(days=14),
    )
    PromisePlan.objects.create(commitment=bad_item, promised_uses_per_month=20)

    worth_only = client.get("/ledger/?verdict=worth_it").content.decode("utf-8")
    assert "KeepApp" in worth_only
    assert "SkipGym" not in worth_only
    assert "Renew" in worth_only

    regret_only = client.get("/ledger/?verdict=regret").content.decode("utf-8")
    assert "SkipGym" in regret_only
    assert "KeepApp" not in regret_only
    assert "Cancel" in regret_only


@pytest.mark.django_db
def test_phase4_cross_user_isolation() -> None:
    """User B cannot rate, ask notes on, or overwrite allocation weights for User A."""
    _, user_a = _signed_in_client("a_p4@example.com")
    client_b, _ = _signed_in_client("b_p4@example.com")

    secret = Commitment.objects.create(
        user=user_a,
        merchant="SecretTool",
        amount=Decimal("900.00"),
        billing_cycle="monthly",
    )

    assert (
        client_b.post(
            f"/ledger/{secret.pk}/rate/", {"user_rating": "1", "preference_weight": "1"}
        ).status_code
        == 404
    )
    assert (
        client_b.post(
            f"/ledger/{secret.pk}/note-reply/", {"question": "What is my score?"}
        ).status_code
        == 404
    )
    client_b.post(
        "/ledger/allocation/",
        {"discretionary_budget": "1000", f"weight_{secret.pk}": "5"},
    )
    assert not PreferenceWeight.objects.filter(commitment=secret).exists()
