"""Tests for Phase 8 monthly reports, month-end reviews, charts, CSV export, and alerts."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

from ai.gateway import PhrasedNoteResult
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.models import Notification
from notifications.services import run_scheduled_jobs
from reports.models import MonthlyReview

User = get_user_model()
UTC = ZoneInfo("UTC")


def _signed_in_client(email: str) -> tuple[Client, object]:
    client = Client()
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.monthly_budget = Decimal("3000.00")
    user.profile.save()
    return client, user


@pytest.mark.django_db
def test_reports_require_auth_and_render_calm_empty_state(client: Client) -> None:
    """Anonymous users redirect; signed-in empty accounts render cleanly with valid CSV."""
    assert client.get("/reports/").status_code == 302
    assert client.get("/reports/export.csv").status_code == 302

    auth_client, _ = _signed_in_client("emptyrep@example.com")
    resp = auth_client.get("/reports/?month=2026-11")
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert "November 2026 Monthly Report" in body
    assert "No commitments in November 2026 yet" in body

    csv_resp = auth_client.get("/reports/export.csv?month=2026-11")
    assert csv_resp.status_code == 200
    assert 'filename="unregret-report-2026-11.csv"' in csv_resp["Content-Disposition"]
    assert csv_resp.content.decode("utf-8").startswith("Month,Merchant,")


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_monthly_report_aggregates_month_events_saves_reviews_and_exports_csv() -> None:
    """Report uses exact monthly UsageEvents, Chart.js payload, saved verdicts, and safe CSV."""
    client, user = _signed_in_client("repuser@example.com")

    gym = Commitment.objects.create(
        user=user,
        merchant="CityFit Gym",
        category="Fitness",
        amount=Decimal("1200.00"),
        billing_cycle="monthly",
        next_due=date(2026, 12, 5),
        cancel_deadline=date(2026, 12, 2),
        cancel_url="https://cityfit.example/cancel",
    )
    PromisePlan.objects.create(commitment=gym, promised_uses_per_month=12)
    UsageEvent.objects.create(commitment=gym, date=date(2026, 11, 10), count=2)
    # Previous month event must not inflate November counts
    UsageEvent.objects.create(commitment=gym, date=date(2026, 10, 20), count=9)

    formula_sub = Commitment.objects.create(
        user=user,
        merchant="=CMD('calc')",
        category="Software",
        amount=Decimal("500.00"),
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=formula_sub, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=formula_sub, date=date(2026, 11, 12), count=9)

    resp = client.get("/reports/?month=2026-11")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "November 2026 Monthly Report" in html
    assert "chart.umd.min.js" in html
    assert "charts.js" in html
    assert 'id="report-chart-data"' in html
    assert 'id="promised-actual-chart"' in html
    assert 'id="budget-spent-chart"' in html
    assert "1,700" in html  # 1200 + 500 tracked spend
    assert "0 / 2 saved" in html
    assert "Guidance only" in html

    # Save month-end usage adjustment, rating, verdict, and renewal decision
    save_resp = client.post(
        "/reports/?month=2026-11",
        {
            f"actual_{gym.pk}": "10",
            f"rating_{gym.pk}": "4",
            f"verdict_{gym.pk}": "worth_it",
            f"renew_{gym.pk}": "renew",
            f"actual_{formula_sub.pk}": "9",
            f"rating_{formula_sub.pk}": "5",
            f"verdict_{formula_sub.pk}": "worth_it",
            f"renew_{formula_sub.pk}": "renew",
        },
    )
    assert save_resp.status_code == 302
    assert save_resp.url == "/reports/?month=2026-11"

    gym_review = MonthlyReview.objects.get(
        user=user,
        commitment=gym,
        month=date(2026, 11, 1),
    )
    assert gym_review.actual_use == 10
    assert gym_review.user_rating == 4
    assert gym_review.verdict == MonthlyReview.Verdict.WORTH_IT
    assert gym_review.renew_decision == MonthlyReview.RenewDecision.RENEW

    updated_html = client.get("/reports/?month=2026-11").content.decode("utf-8")
    assert "2 / 2 saved" in updated_html
    assert "₹120" in updated_html  # updated 1200 / 10 uses

    # CSV export includes saved verdict + decision and neutralizes leading '=' formula
    csv_resp = client.get("/reports/export.csv?month=2026-11")
    csv_text = csv_resp.content.decode("utf-8")
    assert "CityFit Gym" in csv_text
    assert "'=CMD('calc')" in csv_text
    assert "Worth it,Renew" in csv_text


@pytest.mark.django_db
def test_monthly_report_cross_user_isolation_and_ai_phrasing() -> None:
    """Other users never see or overwrite report items; AI summary routes via gateway."""
    _, user_a = _signed_in_client("repa@example.com")
    client_b, _ = _signed_in_client("repb@example.com")

    secret_item = Commitment.objects.create(
        user=user_a,
        merchant="SecretClinicPlan",
        amount=Decimal("2500.00"),
        billing_cycle="monthly",
    )
    UsageEvent.objects.create(commitment=secret_item, date=date(2026, 11, 5), count=3)

    # User B cannot see User A's item in HTML or CSV or modify it via POST
    assert "SecretClinicPlan" not in client_b.get("/reports/?month=2026-11").content.decode("utf-8")
    assert "SecretClinicPlan" not in (
        client_b.get("/reports/export.csv?month=2026-11").content.decode("utf-8")
    )
    client_b.post(
        "/reports/?month=2026-11",
        {
            f"actual_{secret_item.pk}": "99",
            f"verdict_{secret_item.pk}": "regret",
            f"renew_{secret_item.pk}": "cancel",
        },
    )
    assert not MonthlyReview.objects.filter(commitment=secret_item).exists()

    # Buddy summary delegates cleanly through ai.gateway.phrase_note
    client_a, _ = _signed_in_client("repa@example.com")
    with patch(
        "reports.services.phrase_note",
        return_value=PhrasedNoteResult(
            note="Custom buddy summary: ₹2500 across 1 plan.",
            suggested_replies=(),
            source="groq",
        ),
    ) as mock_phrase:
        html = client_a.get("/reports/?month=2026-11").content.decode("utf-8")
        mock_phrase.assert_called_once()
        assert "Custom buddy summary: ₹2500 across 1 plan." in html


@pytest.mark.django_db
def test_month_end_scheduler_creates_idempotent_monthly_report_notification() -> None:
    """Scheduler triggers a monthly_report notification near month end once per month."""
    _, user = _signed_in_client("repnotif@example.com")
    tracked = Commitment.objects.create(
        user=user,
        merchant="TrackedPlan",
        amount=Decimal("800.00"),
        billing_cycle="monthly",
    )
    Commitment.objects.filter(pk=tracked.pk).update(
        created_at=datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
    )

    mid_month = datetime(2026, 11, 15, 14, 0, tzinfo=UTC)
    run_scheduled_jobs(now=mid_month, user_id=user.pk, skip_gmail=True, skip_memory=True)
    assert not Notification.objects.filter(
        user=user, kind=Notification.Kind.MONTHLY_REPORT
    ).exists()

    month_end = datetime(2026, 11, 30, 14, 0, tzinfo=UTC)
    rep1 = run_scheduled_jobs(now=month_end, user_id=user.pk, skip_gmail=True, skip_memory=True)
    assert rep1.monthly_reports_created == 1
    notif = Notification.objects.get(user=user, kind=Notification.Kind.MONTHLY_REPORT)
    assert notif.payload["action_url"] == "/reports/?month=2026-11"

    rep2 = run_scheduled_jobs(
        now=month_end + timedelta(minutes=15),
        user_id=user.pk,
        skip_gmail=True,
        skip_memory=True,
    )
    assert rep2.monthly_reports_created == 0
    assert (
        Notification.objects.filter(user=user, kind=Notification.Kind.MONTHLY_REPORT).count() == 1
    )


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_reports_cycle_period_mode_budget_explanations_and_ratio_legend() -> None:
    """Verify report period switcher, budget/ratio explanations, swatches legend, & over-budget."""
    from reports.services import build_monthly_report

    client, user = _signed_in_client("repcycle@example.com")
    user.profile.monthly_budget = Decimal("2000.00")
    user.profile.save(update_fields=["monthly_budget", "updated_at"])

    # Item started mid-Nov (Nov 15): Nov+Dec events combine in billing_cycle mode
    gym = Commitment.objects.create(
        user=user,
        merchant="CrossMonth Gym",
        category="Fitness",
        amount=Decimal("6000.00"),
        billing_cycle=Commitment.BillingCycle.HALF_YEARLY,
        cycle_start=date(2026, 11, 15),
    )
    PromisePlan.objects.create(commitment=gym, promised_uses_per_month=4)
    UsageEvent.objects.create(commitment=gym, date=date(2026, 11, 20), count=3)
    UsageEvent.objects.create(commitment=gym, date=date(2026, 12, 3), count=2)

    # Expensive monthly sub over budget (₹3000 > ₹2000) actively used -> Raise budget
    vip = Commitment.objects.create(
        user=user,
        merchant="VIP Lounge",
        category="Membership",
        amount=Decimal("3000.00"),
        billing_cycle=Commitment.BillingCycle.MONTHLY,
        cycle_start=date(2026, 12, 6),
    )
    PromisePlan.objects.create(commitment=vip, promised_uses_per_month=12)
    UsageEvent.objects.create(commitment=vip, date=date(2026, 12, 6), count=4)

    cal_rep = build_monthly_report(
        user,
        month_start=date(2026, 12, 1),
        today=date(2026, 12, 7),
        period_mode="calendar_month",
    )
    cal_by_name = {r.commitment.merchant: r for r in cal_rep.rows}
    # Calendar December counts Dec only for CrossMonth Gym (2 uses) and prorates VIP (Dec 6->10)
    assert cal_by_name["CrossMonth Gym"].actual_uses == 2
    assert cal_by_name["VIP Lounge"].promised_uses == 10
    assert cal_by_name["VIP Lounge"].recommendation.action == "adjust_budget"

    cyc_rep = build_monthly_report(
        user,
        month_start=date(2026, 12, 1),
        today=date(2026, 12, 7),
        period_mode="billing_cycle",
    )
    cyc_by_name = {r.commitment.merchant: r for r in cyc_rep.rows}
    # Cycle mode counts Nov 20 + Dec 3 = 5 uses and scales half-yearly target (4 * 6 = 24)
    assert cyc_by_name["CrossMonth Gym"].actual_uses == 5
    assert cyc_by_name["CrossMonth Gym"].promised_uses == 24
    assert cyc_by_name["CrossMonth Gym"].window_label is not None

    with patch("reports.services.timezone.localdate", return_value=date(2026, 12, 7)):
        html = client.get("/reports/?month=2026-12&period=cycle").content.decode("utf-8")
    assert "By cycle start" in html
    assert "How these bars work:" in html
    assert "Monthly Budget" in html
    assert "Tracked Spend" in html
    assert "After Suggested Changes" in html
    assert 'class="ratio-legend"' in html
    assert "legend-swatch ratio-seg-0" in html
    assert "CrossMonth Gym" in html
    assert "VIP Lounge" in html
    assert "Raise budget" in html
    assert "Leftover" in html
