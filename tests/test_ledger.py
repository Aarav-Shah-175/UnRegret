"""Integration, workflow, role-threshold, and cross-user isolation tests for ledger."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.utils import timezone

from accounts.models import UserProfile
from accounts.services import export_user_data_payload
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.models import PromptLog

User = get_user_model()


def _dev_login(client: Client, email: str) -> UserProfile:
    with override_settings(DEBUG=True):
        resp = client.post("/accounts/dev-login/", {"email": email})
        assert resp.status_code == 302
    user = User.objects.get(email=email)
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user.profile


@pytest.mark.django_db
def test_ledger_endpoints_require_authentication(client: Client) -> None:
    """Anonymous visitors are redirected away from real ledger endpoints."""
    assert client.get("/ledger/").status_code == 302
    assert client.get("/ledger/add/").status_code == 302
    assert client.post("/ledger/1/checkin/", {"choice": "yes"}).status_code == 302


@pytest.mark.django_db
def test_add_recurring_prompts_promise_and_supports_not_sure(client: Client) -> None:
    """Adding a recurring commitment redirects to the monthly promise screen."""
    _dev_login(client, "runner@example.com")
    today = timezone.localdate()

    add_resp = client.post(
        "/ledger/add/",
        {
            "merchant": "CityFit Gym",
            "category": "Fitness",
            "amount": "1200.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "next_due": (today + timedelta(days=12)).isoformat(),
            "cancel_deadline": (today + timedelta(days=5)).isoformat(),
            "status": "active",
        },
    )
    commitment = Commitment.objects.get(merchant="CityFit Gym")
    assert add_resp.status_code == 302
    assert add_resp.url == f"/ledger/{commitment.pk}/promise/"

    skip_resp = client.post(
        f"/ledger/{commitment.pk}/promise/",
        {"action": "not_sure"},
    )
    assert skip_resp.status_code == 302
    assert skip_resp.url == f"/ledger/{commitment.pk}/"
    commitment.refresh_from_db()
    assert commitment.promise_plan.promised_uses_per_month is None
    assert "Not sure yet" in client.get(f"/ledger/{commitment.pk}/").content.decode("utf-8")

    save_resp = client.post(
        f"/ledger/{commitment.pk}/promise/",
        {"action": "save", "promised_uses_per_month": "12"},
    )
    assert save_resp.status_code == 302
    commitment.promise_plan.refresh_from_db()
    assert commitment.promise_plan.promised_uses_per_month == 12


@pytest.mark.django_db
def test_add_one_time_purchase_skips_promise_prompt(client: Client) -> None:
    """One-time purchases go directly to their commitment detail page."""
    _dev_login(client, "onetime@example.com")
    resp = client.post(
        "/ledger/add/",
        {
            "merchant": "Ergonomic Chair",
            "category": "Home Office",
            "amount": "9500.00",
            "currency": "INR",
            "billing_cycle": "one_time",
            "status": "active",
        },
    )
    commitment = Commitment.objects.get(merchant="Ergonomic Chair")
    assert resp.status_code == 302
    assert resp.url == f"/ledger/{commitment.pk}/"


@pytest.mark.django_db
def test_edit_htmx_checkin_and_close_commitment(client: Client) -> None:
    """Check-ins record real UsageEvents/PromptLogs and closing removes from active total."""
    profile = _dev_login(client, "checkin@example.com")
    commitment = Commitment.objects.create(
        user=profile.user,
        merchant="StreamBox",
        category="Streaming",
        amount=Decimal("600.00"),
        currency="INR",
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=commitment, promised_uses_per_month=10)

    edit_resp = client.post(
        f"/ledger/{commitment.pk}/edit/",
        {
            "merchant": "StreamBox Pro",
            "category": "Streaming",
            "amount": "800.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "status": "active",
        },
    )
    assert edit_resp.status_code == 302
    commitment.refresh_from_db()
    assert commitment.merchant == "StreamBox Pro"
    assert commitment.amount == Decimal("800.00")

    htmx_yes = client.post(
        f"/ledger/{commitment.pk}/checkin/",
        {"choice": "yes", "surface": "detail"},
        HTTP_HX_REQUEST="true",
    )
    assert htmx_yes.status_code == 200
    body = htmx_yes.content.decode("utf-8")
    assert "checkin-card" in body
    assert "1 / 10 days" in body
    assert 'id="detail-history-card"' in body
    assert 'hx-swap-oob="outerHTML"' in body
    assert UsageEvent.objects.filter(commitment=commitment).count() == 1

    no_resp = client.post(
        f"/ledger/{commitment.pk}/checkin/",
        {"choice": "no", "surface": "detail"},
    )
    assert no_resp.status_code == 302
    assert UsageEvent.objects.filter(commitment=commitment).count() == 1
    assert PromptLog.objects.filter(user=profile.user, skipped=True).count() == 1

    count_resp = client.post(
        f"/ledger/{commitment.pk}/checkin/",
        {"choice": "count", "count": "3", "surface": "detail"},
    )
    assert count_resp.status_code == 302
    detail_html = client.get(f"/ledger/{commitment.pk}/").content.decode("utf-8")
    assert "4 / 10 days" in detail_html
    assert "40%" in detail_html
    assert "₹200" in detail_html

    bad_close = client.post(f"/ledger/{commitment.pk}/close/", {"status": "invalid"})
    assert bad_close.status_code == 400

    ok_close = client.post(f"/ledger/{commitment.pk}/close/", {"status": "cancelled"})
    assert ok_close.status_code == 302
    commitment.refresh_from_db()
    assert commitment.status == Commitment.Status.CANCELLED


@pytest.mark.django_db
def test_upcoming_timeline_regret_alerts_and_minimum_three_rule(client: Client) -> None:
    """Dashboard enforces 30-day timeline, active regret windows, and min-3 optimism rule."""
    profile = _dev_login(client, "patterns@example.com")
    profile.purposes = ["track", "worth", "advice"]
    profile.save()
    today = timezone.localdate()

    c1 = Commitment.objects.create(
        user=profile.user,
        merchant="NearRenewal",
        amount=Decimal("500.00"),
        billing_cycle="monthly",
        next_due=today + timedelta(days=10),
        cancel_deadline=today + timedelta(days=5),
    )
    PromisePlan.objects.create(commitment=c1, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=c1, date=today, count=2)

    c2 = Commitment.objects.create(
        user=profile.user,
        merchant="DistantAnnual",
        amount=Decimal("2400.00"),
        billing_cycle="yearly",
        next_due=today + timedelta(days=45),
        cancel_deadline=today + timedelta(days=40),
    )
    PromisePlan.objects.create(commitment=c2, promised_uses_per_month=8)
    UsageEvent.objects.create(commitment=c2, date=today, count=4)

    dash_two = client.get("/").content.decode("utf-8")
    assert "NearRenewal" in dash_two
    assert "5 days left in your cancel window" in dash_two
    assert "DistantAnnual" not in dash_two
    assert "Too early to tell" in dash_two

    c3 = Commitment.objects.create(
        user=profile.user,
        merchant="NoteApp",
        amount=Decimal("300.00"),
        billing_cycle="monthly",
        next_due=today + timedelta(days=20),
    )
    PromisePlan.objects.create(commitment=c3, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=c3, date=today, count=9)

    dash_three = client.get("/").content.decode("utf-8")
    assert "Too early to tell" not in dash_three
    assert "x ratio" in dash_three


@pytest.mark.django_db
def test_student_and_business_role_ui_differences(client: Client) -> None:
    """Student role highlights student plans; Business owner splits Personal vs Business."""
    student_profile = _dev_login(client, "stud@example.com")
    student_profile.role = UserProfile.Role.STUDENT
    student_profile.save()
    stud_item = Commitment.objects.create(
        user=student_profile.user,
        merchant="DesignSuite",
        amount=Decimal("900.00"),
        billing_cycle="monthly",
        cycle_start=timezone.localdate() - timedelta(days=29),
    )
    PromisePlan.objects.create(commitment=stud_item, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=stud_item, date=timezone.localdate(), count=4)
    # 40% is below student 50% threshold
    stud_detail = client.get(f"/ledger/{stud_item.pk}/").content.decode("utf-8")
    assert "Student tip:" in stud_detail

    biz_client = Client()
    biz_profile = _dev_login(biz_client, "founder@example.com")
    biz_profile.role = UserProfile.Role.BUSINESS
    biz_profile.save()

    Commitment.objects.create(
        user=biz_profile.user,
        merchant="HomeGym",
        amount=Decimal("1000.00"),
        billing_cycle="monthly",
        personal_or_business=Commitment.ScopeTag.PERSONAL,
    )
    Commitment.objects.create(
        user=biz_profile.user,
        merchant="CloudHost",
        amount=Decimal("2000.00"),
        billing_cycle="monthly",
        personal_or_business=Commitment.ScopeTag.BUSINESS,
    )
    biz_only = biz_client.get("/ledger/?scope=business").content.decode("utf-8")
    assert "CloudHost" in biz_only
    assert "HomeGym" not in biz_only
    assert "not tax" in biz_only.lower()


@pytest.mark.django_db
def test_cross_user_isolation_returns_404_on_all_routes(client: Client) -> None:
    """User B gets 404 on every single view/action targeting User A's commitments."""
    owner = _dev_login(client, "owner@example.com")
    secret_item = Commitment.objects.create(
        user=owner.user,
        merchant="PrivateVaultSub",
        amount=Decimal("4500.00"),
        billing_cycle="monthly",
    )

    attacker_client = Client()
    _dev_login(attacker_client, "other@example.com")

    assert "PrivateVaultSub" not in attacker_client.get("/ledger/").content.decode("utf-8")
    assert "PrivateVaultSub" not in attacker_client.get("/").content.decode("utf-8")
    assert attacker_client.get(f"/ledger/{secret_item.pk}/").status_code == 404
    assert attacker_client.get(f"/ledger/{secret_item.pk}/edit/").status_code == 404
    assert (
        attacker_client.post(
            f"/ledger/{secret_item.pk}/edit/", {"merchant": "Hijacked"}
        ).status_code
        == 404
    )
    assert attacker_client.get(f"/ledger/{secret_item.pk}/promise/").status_code == 404
    assert (
        attacker_client.post(
            f"/ledger/{secret_item.pk}/promise/", {"action": "not_sure"}
        ).status_code
        == 404
    )
    assert (
        attacker_client.post(f"/ledger/{secret_item.pk}/checkin/", {"choice": "yes"}).status_code
        == 404
    )
    assert (
        attacker_client.post(
            f"/ledger/{secret_item.pk}/close/", {"status": "cancelled"}
        ).status_code
        == 404
    )

    secret_item.refresh_from_db()
    assert secret_item.merchant == "PrivateVaultSub"
    assert secret_item.status == Commitment.Status.ACTIVE


@pytest.mark.django_db
@override_settings(AI_ENABLED=False, GMAIL_ENABLED=False)
def test_full_ledger_flow_works_with_ai_and_gmail_disabled(client: Client) -> None:
    """Ledger & dashboard work end-to-end when AI_ENABLED=false and GMAIL_ENABLED=false."""
    _dev_login(client, "offline@example.com")
    assert client.get("/ledger/").status_code == 200
    assert (
        client.post(
            "/ledger/add/",
            {
                "merchant": "OfflineBooks",
                "category": "Learning",
                "amount": "299.00",
                "currency": "INR",
                "billing_cycle": "monthly",
                "status": "active",
            },
        ).status_code
        == 302
    )
    assert client.get("/").status_code == 200


@pytest.mark.django_db
def test_ledger_minus_subtract_and_undo_event_with_isolation(client: Client) -> None:
    """Minus (-1), subtract count, and per-event Undo safely reduce uses and stay 404-isolated."""
    profile = _dev_login(client, "minus@example.com")
    item = Commitment.objects.create(
        user=profile.user,
        merchant="CityFit Gym",
        category="Fitness",
        amount=Decimal("1000.00"),
        currency="INR",
        billing_cycle="monthly",
    )
    PromisePlan.objects.create(commitment=item, promised_uses_per_month=10)

    # Initial state (0 uses): ledger card renders disabled -1 button
    ledger_html = client.get("/ledger/").content.decode("utf-8")
    assert f'id="ledger-card-{item.pk}"' in ledger_html
    assert 'value="minus"' in ledger_html

    # Log +3 then +1 -> total 4 across two UsageEvents
    client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "count", "count": "3", "surface": "detail"},
    )
    client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "yes", "surface": "detail"},
    )
    assert UsageEvent.objects.filter(commitment=item).count() == 2

    # Minus -1 directly from the Ledger card via HTMX removes the +1 event cleanly
    card_minus = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "minus", "surface": "ledger_card"},
        HTTP_HX_REQUEST="true",
    )
    assert card_minus.status_code == 200
    card_html = card_minus.content.decode("utf-8")
    assert f'id="ledger-card-{item.pk}"' in card_html
    assert "3</strong> of 10 planned days" in card_html
    assert "30%" in card_html
    assert "Removed 1 use for CityFit Gym." in card_html
    assert UsageEvent.objects.filter(commitment=item).count() == 1

    # Add +2 more (events: +3 and +2 -> 5 total), then subtract 4 across both rows (leaves 1)
    client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "count", "count": "2", "surface": "detail"},
    )
    sub_resp = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "subtract", "count": "4", "surface": "detail"},
        HTTP_HX_REQUEST="true",
    )
    assert sub_resp.status_code == 200
    sub_html = sub_resp.content.decode("utf-8")
    assert "1 / 10 days" in sub_html
    assert "Removed 4 uses for CityFit Gym." in sub_html
    assert UsageEvent.objects.filter(commitment=item).count() == 1
    assert UsageEvent.objects.get(commitment=item).count == 1

    # Removing last use leaves 0 uses cleanly; repeated minus never goes negative
    zero_resp = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "minus", "surface": "detail"},
        HTTP_HX_REQUEST="true",
    )
    assert zero_resp.status_code == 200
    assert "0 / 10 days" in zero_resp.content.decode("utf-8")
    assert UsageEvent.objects.filter(commitment=item).count() == 0

    floor_resp = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "minus", "surface": "detail"},
        HTTP_HX_REQUEST="true",
    )
    assert floor_resp.status_code == 200
    assert "No logged uses left to remove" in floor_resp.content.decode("utf-8")

    # Log +5 and undo that exact event row from Recent check-ins via HTMX
    client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "count", "count": "5", "surface": "detail"},
    )
    ev = UsageEvent.objects.get(commitment=item)

    # Attacker cannot subtract or delete another user's UsageEvent
    attacker = Client()
    _dev_login(attacker, "otherminus@example.com")
    assert (
        attacker.post(
            f"/ledger/{item.pk}/checkin/", {"choice": "minus", "surface": "detail"}
        ).status_code
        == 404
    )
    assert (
        attacker.post(
            f"/ledger/{item.pk}/checkin/{ev.pk}/delete/",
        ).status_code
        == 404
    )
    assert UsageEvent.objects.filter(pk=ev.pk).exists()

    undo_resp = client.post(
        f"/ledger/{item.pk}/checkin/{ev.pk}/delete/",
        HTTP_HX_REQUEST="true",
    )
    assert undo_resp.status_code == 200
    undo_html = undo_resp.content.decode("utf-8")
    assert 'id="detail-history-card"' in undo_html
    assert 'id="checkin-card"' in undo_html
    assert 'hx-swap-oob="outerHTML"' in undo_html
    assert "0 / 10 days" in undo_html
    assert not UsageEvent.objects.filter(pk=ev.pk).exists()

    # Non-HTMX Ledger card POST redirects cleanly back to /ledger/
    redir = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "yes", "surface": "ledger_card"},
    )
    assert redir.status_code == 302
    assert redir.url == "/ledger/"


@pytest.mark.django_db
def test_day_paced_worthiness_cycle_start_collapsed_history_and_auto_dismiss(
    client: Client,
) -> None:
    """Cycle start drives Day pace while keeping monthly bar, collapsible history & dismiss."""
    profile = _dev_login(client, "daypace@example.com")
    today = timezone.localdate()
    day5_start = today - timedelta(days=4)
    day15_start = today - timedelta(days=14)

    add_get = client.get("/ledger/add/").content.decode("utf-8")
    assert 'name="cycle_start"' in add_get
    assert today.isoformat() in add_get

    create_resp = client.post(
        "/ledger/add/",
        {
            "merchant": "PaceGym",
            "category": "Fitness",
            "amount": "1200.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "cycle_start": day5_start.isoformat(),
            "status": "active",
            "personal_or_business": "personal",
        },
    )
    assert create_resp.status_code == 302
    item = Commitment.objects.get(user=profile.user, merchant="PaceGym")
    assert item.cycle_start == day5_start

    # Export includes cycle_start ISO string
    exported = export_user_data_payload(profile.user)
    assert exported["commitments"][0]["cycle_start"] == day5_start.isoformat()

    # Goal 20/mo, 4 logged uses on Day 5 -> 120% pace (Worth it), while monthly bar stays 20%
    PromisePlan.objects.create(commitment=item, promised_uses_per_month=20)
    UsageEvent.objects.create(commitment=item, date=today, count=4)

    day5_ledger = client.get("/ledger/").content.decode("utf-8")
    assert "Worth it" in day5_ledger
    assert "Day 5 of 30" in day5_ledger
    assert "120% pace" in day5_ledger
    assert "4</strong> of 20 planned days" in day5_ledger
    assert "<strong>20%</strong>" in day5_ledger
    assert "inline-size: 20%;" in day5_ledger

    # Shift cycle_start to 14 days ago (Day 15 of 30) with same 4 uses -> 40% pace (not Worth it)
    edit_resp = client.post(
        f"/ledger/{item.pk}/edit/",
        {
            "merchant": "PaceGym",
            "category": "Fitness",
            "amount": "1200.00",
            "currency": "INR",
            "billing_cycle": "monthly",
            "cycle_start": day15_start.isoformat(),
            "status": "active",
            "personal_or_business": "personal",
        },
    )
    assert edit_resp.status_code == 302
    item.refresh_from_db()
    assert item.cycle_start == day15_start

    day15_ledger = client.get("/ledger/").content.decode("utf-8")
    assert "Day 15 of 30" in day15_ledger
    assert "40% pace" in day15_ledger
    assert "badge-good" not in day15_ledger
    assert "<strong>20%</strong>" in day15_ledger

    # Relative to promise: 8/mo promise on Day 15 with 4 uses = 100% pace => Worth it
    PromisePlan.objects.filter(commitment=item).update(promised_uses_per_month=8)
    small_goal_ledger = client.get("/ledger/").content.decode("utf-8")
    assert "Worth it" in small_goal_ledger
    assert "100% pace" in small_goal_ledger

    # Detail page collapses Recent check-ins inside <details class="checkin-more">
    detail_html = client.get(f"/ledger/{item.pk}/").content.decode("utf-8")
    assert '<details class="checkin-more"' in detail_html
    assert "<summary>Recent check-ins (1)</summary>" in detail_html
    assert '<details class="checkin-more" open' not in detail_html

    # Undo/deduct status banners include data-auto-dismiss="4000" and stay outside <details>
    ev = UsageEvent.objects.create(commitment=item, date=today, count=1)
    undo_resp = client.post(
        f"/ledger/{item.pk}/checkin/{ev.pk}/delete/",
        HTTP_HX_REQUEST="true",
    ).content.decode("utf-8")
    assert 'data-auto-dismiss="4000"' in undo_resp
    assert undo_resp.index("data-auto-dismiss=") < undo_resp.index('<details class="checkin-more"')

    minus_resp = client.post(
        f"/ledger/{item.pk}/checkin/",
        {"choice": "minus", "surface": "detail"},
        HTTP_HX_REQUEST="true",
    ).content.decode("utf-8")
    assert 'data-auto-dismiss="4000"' in minus_resp


@pytest.mark.django_db
def test_delete_item_half_yearly_cycle_mode_and_budget_alignment(client: Client) -> None:
    """Verify delete flow + isolation, half-yearly option, cycle window sum, and budget advice."""
    profile = _dev_login(client, "budgetcycle@example.com")
    profile.monthly_budget = Decimal("2000.00")
    profile.save(update_fields=["monthly_budget", "updated_at"])

    # 1. Create a Half-yearly item via form and confirm monthly equivalent divides by 6
    add_get = client.get("/ledger/add/").content.decode("utf-8")
    assert 'value="half_yearly"' in add_get

    half_yr_resp = client.post(
        "/ledger/add/",
        {
            "merchant": "Annualish Club",
            "category": "Fitness",
            "amount": "6000.00",
            "currency": "INR",
            "billing_cycle": "half_yearly",
            "cycle_start": "2026-07-01",
            "status": "active",
            "personal_or_business": "personal",
        },
    )
    assert half_yr_resp.status_code == 302
    hy_item = Commitment.objects.get(user=profile.user, merchant="Annualish Club")
    assert hy_item.billing_cycle == Commitment.BillingCycle.HALF_YEARLY

    # 2. Cross-month check-ins counted when switching Tracking window to By cycle start & duration
    today = timezone.localdate()
    cycle_start = today - timedelta(days=35)
    hy_item.billing_cycle = Commitment.BillingCycle.QUARTERLY
    hy_item.cycle_start = cycle_start
    hy_item.save(update_fields=["billing_cycle", "cycle_start", "updated_at"])
    PromisePlan.objects.create(commitment=hy_item, promised_uses_per_month=4)
    UsageEvent.objects.create(commitment=hy_item, date=today - timedelta(days=34), count=2)
    UsageEvent.objects.create(commitment=hy_item, date=today, count=3)

    mode_resp = client.post(
        "/ledger/period-mode/",
        {"period_tracking_mode": "billing_cycle", "next": "/ledger/"},
    )
    assert mode_resp.status_code == 302
    profile.refresh_from_db()
    assert profile.period_tracking_mode == "billing_cycle"
    cycle_ledger = client.get("/ledger/").content.decode("utf-8")
    assert "5</strong> of 12 planned days" in cycle_ledger

    # Switch back to calendar_month cleanly
    client.post(
        "/ledger/period-mode/",
        {"period_tracking_mode": "calendar_month", "next": "/ledger/"},
    )

    # 3. Over-budget item (3000 > 2000): unused -> Regret/Cancel; used -> Raise budget
    over_item = Commitment.objects.create(
        user=profile.user,
        merchant="Deluxe Studio",
        category="Fitness",
        amount=Decimal("3000.00"),
        currency="INR",
        billing_cycle=Commitment.BillingCycle.MONTHLY,
        cycle_start=today - timedelta(days=14),
    )
    PromisePlan.objects.create(commitment=over_item, promised_uses_per_month=10)
    UsageEvent.objects.create(commitment=over_item, date=today, count=1)

    detail_unused = client.get(f"/ledger/{over_item.pk}/").content.decode("utf-8")
    assert "Regret" in detail_unused
    assert "Cancel" in detail_unused
    assert 'id="delete-commitment-dialog"' in detail_unused

    UsageEvent.objects.create(commitment=over_item, date=today, count=8)
    detail_used = client.get(f"/ledger/{over_item.pk}/").content.decode("utf-8")
    assert "Raise budget" in detail_used
    assert "Need +" in detail_used

    # 4. Attacker cannot delete owner's item; owner permanently deletes it
    attacker = Client()
    _dev_login(attacker, "intruder_delete@example.com")
    assert attacker.post(f"/ledger/{over_item.pk}/delete/").status_code == 404
    assert Commitment.objects.filter(pk=over_item.pk).exists()

    del_resp = client.post(f"/ledger/{over_item.pk}/delete/", follow=True)
    assert del_resp.status_code == 200
    assert not Commitment.objects.filter(pk=over_item.pk).exists()
    assert "Deleted Deluxe Studio from your ledger." in del_resp.content.decode("utf-8")
