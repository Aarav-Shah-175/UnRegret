"""Scheduler, idempotent notification dispatch, and user inbox services."""

from __future__ import annotations

import logging
import time as time_mod
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractBaseUser
from django.core.mail import EmailMessage
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from accounts.services import get_or_create_profile
from ai.memory import refresh_user_memory_summary
from ai.models import MemoryNote
from gmail_sync.models import GmailConnection
from gmail_sync.services import get_connection_for_user, sync_user_gmail
from ledger.models import Commitment, UsageEvent
from ledger.services import list_user_commitments, summarize_commitments
from notifications.cadence import interval_days_for_profile, is_within_quiet_hours
from notifications.etiquette import evaluate_checkin_etiquette
from notifications.models import Notification
from reports.models import MonthlyReview

logger = logging.getLogger(__name__)
User = get_user_model()


@dataclass(frozen=True)
class SchedulerRunReport:
    """Summary counters produced by a run_scheduled_jobs invocation."""

    users_scanned: int
    checkins_created: int
    regret_alerts_created: int
    renewals_created: int
    gmail_syncs_run: int
    gmail_items_queued: int
    memory_summaries_refreshed: int
    emails_sent: int
    quiet_deferred: int
    dry_run: bool
    duration_ms: int
    monthly_reports_created: int = 0


def list_user_notifications(
    user: AbstractBaseUser, *, limit: int | None = 40
) -> QuerySet[Notification]:
    """Return newest notifications strictly scoped to ``user``."""
    qs = Notification.objects.filter(user=user).order_by("-due_at", "-id")
    return qs[:limit] if limit is not None else qs


def get_unread_notification_count(user: AbstractBaseUser) -> int:
    """Count unread notifications owned by ``user``."""
    return Notification.objects.filter(user=user, read_at__isnull=True).count()


@transaction.atomic
def mark_notification_read(
    user: AbstractBaseUser,
    pk: int,
    *,
    now: datetime | None = None,
) -> Notification:
    """Mark a single user-owned notification as read or raise Http404."""
    notif = get_object_or_404(Notification, pk=pk, user=user)
    if notif.read_at is None:
        notif.read_at = now or timezone.now()
        notif.save(update_fields=["read_at"])
    return notif


@transaction.atomic
def mark_all_notifications_read(
    user: AbstractBaseUser,
    *,
    now: datetime | None = None,
) -> int:
    """Mark all unread notifications owned by ``user`` as read."""
    ts = now or timezone.now()
    return Notification.objects.filter(user=user, read_at__isnull=True).update(read_at=ts)


def _create_idempotent_notification(
    user: AbstractBaseUser,
    *,
    kind: str,
    due_at: datetime,
    payload: dict[str, object],
    idempotency_key: str,
) -> tuple[Notification, bool]:
    try:
        return Notification.objects.get_or_create(
            idempotency_key=idempotency_key,
            defaults={
                "user": user,
                "kind": kind,
                "due_at": due_at,
                "payload": payload,
            },
        )
    except IntegrityError:
        existing = Notification.objects.get(idempotency_key=idempotency_key)
        return existing, False


def _schedule_checkin_for_user(
    user: AbstractBaseUser,
    profile: UserProfile,
    *,
    ref_now: datetime,
    in_quiet_hours: bool,
) -> int:
    if in_quiet_hours:
        return 0
    if profile.next_reminder_at is not None and ref_now < profile.next_reminder_at:
        return 0

    confirmed = list(list_user_commitments(user, status_filter="active"))
    recurring_ids = [c.pk for c in confirmed if c.billing_cycle != Commitment.BillingCycle.ONE_TIME]
    candidate_ids = recurring_ids or [c.pk for c in confirmed]
    if not candidate_ids:
        return 0

    decision = evaluate_checkin_etiquette(user, profile, candidate_ids, now=ref_now)
    if decision.candidate_id is None:
        return 0

    target = next((c for c in confirmed if c.pk == decision.candidate_id), confirmed[0])
    local_day = timezone.localtime(ref_now).date()
    key = f"checkin:{user.pk}:{local_day.isoformat()}:{target.pk}"
    payload: dict[str, object] = {
        "title": f"Quick check-in: {target.merchant}",
        "body": (
            f"Have you used {target.merchant} lately? One tap keeps your "
            "promise-vs-actual picture honest."
        ),
        "action_label": "Log 1-tap check-in",
        "action_url": reverse("ledger:detail", args=[target.pk]),
        "commitment_id": target.pk,
    }
    _, created = _create_idempotent_notification(
        user,
        kind=Notification.Kind.CHECKIN,
        due_at=ref_now,
        payload=payload,
        idempotency_key=key,
    )
    if created:
        interval_days = interval_days_for_profile(
            profile.check_in_frequency,
            profile.custom_check_in_days,
            ask_less=profile.ask_less,
        )
        profile.next_reminder_at = ref_now + timedelta(days=interval_days)
        profile.save(update_fields=["next_reminder_at", "updated_at"])
        return 1
    return 0


def _schedule_regret_and_renewal_for_user(
    user: AbstractBaseUser,
    profile: UserProfile,
    *,
    ref_now: datetime,
) -> tuple[int, int]:
    local_day = timezone.localtime(ref_now).date()
    active_items = list(list_user_commitments(user, status_filter="active"))
    if not active_items:
        return 0, 0

    summaries = summarize_commitments(active_items, profile=profile, today=local_day)
    regret_count = 0
    renewal_count = 0

    for summary in summaries:
        item = summary.commitment
        alert = summary.regret_alert
        if alert is not None and item.cancel_deadline is not None:
            regret_key = (
                f"regret:{user.pk}:{item.pk}:cp{alert.checkpoint_days}:"
                f"{item.cancel_deadline.isoformat()}"
            )
            payload: dict[str, object] = {
                "title": f"{item.merchant}: {alert.headline}",
                "body": f"{alert.detail} Suggested step: {summary.recommendation.action_label}.",
                "action_label": "Review commitment",
                "action_url": reverse("ledger:detail", args=[item.pk]),
                "commitment_id": item.pk,
                "days_left": alert.days_left,
            }
            _, created = _create_idempotent_notification(
                user,
                kind=Notification.Kind.REGRET_WINDOW,
                due_at=ref_now,
                payload=payload,
                idempotency_key=regret_key,
            )
            if created:
                regret_count += 1

        if (
            item.billing_cycle != Commitment.BillingCycle.ONE_TIME
            and item.next_due is not None
            and 0 <= (item.next_due - local_day).days <= 7
        ):
            days_until = (item.next_due - local_day).days
            when_str = "today" if days_until == 0 else f"in {days_until} day(s)"
            renewal_key = f"renewal:{user.pk}:{item.pk}:{item.next_due.isoformat()}"
            rec = summary.recommendation
            payload = {
                "title": (
                    f"{item.merchant} renews {when_str} "
                    f"({summary.amount_formatted}) — {rec.action_label}"
                ),
                "body": f"{rec.reason} (Guidance only, not financial advice.)",
                "action_label": "See renewal options",
                "action_url": reverse("ledger:detail", args=[item.pk]),
                "commitment_id": item.pk,
                "recommendation": rec.action,
            }
            _, created = _create_idempotent_notification(
                user,
                kind=Notification.Kind.RENEWAL,
                due_at=ref_now,
                payload=payload,
                idempotency_key=renewal_key,
            )
            if created:
                renewal_count += 1

    return regret_count, renewal_count


def _schedule_gmail_sync_for_user(
    user: AbstractBaseUser,
    profile: UserProfile,
    *,
    ref_now: datetime,
    skip_gmail: bool,
) -> tuple[int, int]:
    if skip_gmail or not getattr(settings, "GMAIL_ENABLED", False) or not profile.can_connect_gmail:
        return 0, 0

    conn = get_connection_for_user(user)
    if conn is None:
        return 0, 0

    iso_year, iso_week, _ = timezone.localtime(ref_now).date().isocalendar()
    reconnect_key = f"gmail_reconnect:{user.pk}:{iso_year}-W{iso_week:02d}"

    if conn.status == GmailConnection.Status.EXPIRED:
        _create_idempotent_notification(
            user,
            kind=Notification.Kind.GMAIL_RECONNECT,
            due_at=ref_now,
            payload={
                "title": "Reconnect read-only Gmail when ready",
                "body": (
                    "Your Gmail permission expired. Manual entry still works cleanly, "
                    "or reconnect anytime."
                ),
                "action_label": "Reconnect Gmail",
                "action_url": reverse("gmail_sync:connect"),
            },
            idempotency_key=reconnect_key,
        )
        return 0, 0

    if conn.status != GmailConnection.Status.CONNECTED:
        return 0, 0

    min_hours = 24 if profile.ask_less else 6
    if conn.last_sync is not None and (ref_now - conn.last_sync) < timedelta(hours=min_hours):
        return 0, 0

    outcome = sync_user_gmail(user)
    if outcome.token_expired:
        _create_idempotent_notification(
            user,
            kind=Notification.Kind.GMAIL_RECONNECT,
            due_at=ref_now,
            payload={
                "title": "Reconnect read-only Gmail when ready",
                "body": outcome.status_message,
                "action_label": "Reconnect Gmail",
                "action_url": reverse("gmail_sync:connect"),
            },
            idempotency_key=reconnect_key,
        )
    return 1, outcome.queued_count


def _schedule_memory_summary_for_user(
    user: AbstractBaseUser,
    *,
    ref_now: datetime,
    skip_memory: bool,
) -> int:
    if skip_memory:
        return 0

    latest_summary = (
        MemoryNote.objects.filter(user=user, kind=MemoryNote.Kind.SUMMARY)
        .order_by("-updated_at")
        .first()
    )
    if latest_summary is not None and (ref_now - latest_summary.updated_at) < timedelta(days=7):
        return 0

    non_summary_qs = MemoryNote.objects.filter(user=user).exclude(kind=MemoryNote.Kind.SUMMARY)
    notes_count = non_summary_qs.count()
    events_count = UsageEvent.objects.filter(commitment__user=user).count()

    if latest_summary is None:
        if notes_count + events_count < 3:
            return 0
        refresh_user_memory_summary(user)
        return 1

    has_newer_notes = non_summary_qs.filter(updated_at__gt=latest_summary.updated_at).exists()
    has_newer_events = UsageEvent.objects.filter(
        commitment__user=user,
        created_at__gt=latest_summary.updated_at,
    ).exists()
    if has_newer_notes or has_newer_events:
        refresh_user_memory_summary(user)
        return 1
    return 0


def _dispatch_due_notifications_for_user(
    user: AbstractBaseUser,
    profile: UserProfile,
    *,
    ref_now: datetime,
    in_quiet_hours: bool,
    dry_run: bool,
) -> tuple[int, int]:
    pending = list(
        Notification.objects.filter(
            user=user,
            sent_at__isnull=True,
            due_at__lte=ref_now,
        ).order_by("due_at", "id")
    )
    if not pending:
        return 0, 0

    if in_quiet_hours:
        return 0, len(pending)

    sent_email_count = 0
    recipient = str(getattr(user, "email", "") or "").strip()
    if profile.email_reminders_enabled and recipient and not dry_run:
        lines = [
            f"Hi{f' {user.first_name}' if getattr(user, 'first_name', '') else ''},",
            "",
            f"Here is a calm check-in update from {settings.APP_NAME}:",
            "",
        ]
        for notif in pending:
            title = str(notif.payload.get("title") or notif.get_kind_display())
            body = str(notif.payload.get("body") or "")
            lines.append(f"- {title}")
            if body:
                lines.append(f"  {body}")
        lines.extend(
            [
                "",
                "Guidance only — no financial, legal, or tax advice.",
                f"Manage notifications or switch to in-app only in {settings.APP_NAME} Settings.",
            ]
        )
        subject = (
            str(pending[0].payload.get("title") or f"{settings.APP_NAME} reminder")
            if len(pending) == 1
            else f"{settings.APP_NAME}: {len(pending)} calm updates waiting"
        )
        message = EmailMessage(
            subject=subject[:140],
            body="\n".join(lines),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        message.send(using="default")
        sent_email_count = 1

    Notification.objects.filter(pk__in=[n.pk for n in pending]).update(sent_at=ref_now)
    return sent_email_count, 0


def _target_monthly_report_month(local_day: date) -> date | None:
    last_day = monthrange(local_day.year, local_day.month)[1]
    if local_day.day >= last_day - 1:
        return local_day.replace(day=1)
    if local_day.day <= 3:
        return (local_day.replace(day=1) - timedelta(days=1)).replace(day=1)
    return None


def _schedule_monthly_report_for_user(
    user: AbstractBaseUser,
    *,
    ref_now: datetime,
) -> int:
    target_month = _target_monthly_report_month(timezone.localtime(ref_now).date())
    if target_month is None:
        return 0
    target_end = target_month.replace(day=monthrange(target_month.year, target_month.month)[1])
    has_prior_commitment = Commitment.objects.filter(
        user=user,
        confirmed=True,
        created_at__date__lte=target_end,
    ).exists()
    has_prior_usage = UsageEvent.objects.filter(
        commitment__user=user,
        date__lte=target_end,
    ).exists()
    if not (has_prior_commitment or has_prior_usage):
        return 0
    if (
        MonthlyReview.objects.filter(
            user=user,
            month=target_month,
        )
        .exclude(renew_decision="")
        .exists()
    ):
        return 0

    month_iso = target_month.strftime("%Y-%m")
    month_label = target_month.strftime("%B %Y")
    key = f"monthly_report:{user.pk}:{target_month.isoformat()}"
    payload: dict[str, object] = {
        "title": f"Your {month_label} report is ready",
        "body": (
            f"Take a calm 2-minute look at promise vs. reality for {month_label} "
            "and confirm what is worth keeping."
        ),
        "action_label": "Open Monthly Report",
        "action_url": f"{reverse('reports:monthly')}?month={month_iso}",
    }
    _, created = _create_idempotent_notification(
        user,
        kind=Notification.Kind.MONTHLY_REPORT,
        due_at=ref_now,
        payload=payload,
        idempotency_key=key,
    )
    return 1 if created else 0


def run_scheduled_jobs(
    *,
    now: datetime | None = None,
    user_id: int | None = None,
    dry_run: bool = False,
    skip_gmail: bool = False,
    skip_memory: bool = False,
) -> SchedulerRunReport:
    """Execute all idempotent scheduled jobs across active users."""
    started = time_mod.monotonic()
    ref_now = timezone.localtime(now or timezone.now())
    local_time = ref_now.time()

    users_qs = User.objects.filter(is_active=True).order_by("id")
    if user_id is not None:
        users_qs = users_qs.filter(pk=user_id)

    users_scanned = 0
    checkins_created = 0
    regret_created = 0
    renewals_created = 0
    monthly_reports_created = 0
    gmail_syncs = 0
    gmail_queued = 0
    memory_refreshed = 0
    emails_sent = 0
    quiet_deferred = 0

    for user in users_qs:
        users_scanned += 1
        with transaction.atomic():
            profile = get_or_create_profile(user)
            in_quiet = is_within_quiet_hours(
                local_time,
                profile.quiet_hours_start,
                profile.quiet_hours_end,
            )

            checkins_created += _schedule_checkin_for_user(
                user,
                profile,
                ref_now=ref_now,
                in_quiet_hours=in_quiet,
            )
            r_cnt, ren_cnt = _schedule_regret_and_renewal_for_user(
                user,
                profile,
                ref_now=ref_now,
            )
            regret_created += r_cnt
            renewals_created += ren_cnt

            monthly_reports_created += _schedule_monthly_report_for_user(
                user,
                ref_now=ref_now,
            )

            g_run, g_q = _schedule_gmail_sync_for_user(
                user,
                profile,
                ref_now=ref_now,
                skip_gmail=skip_gmail,
            )
            gmail_syncs += g_run
            gmail_queued += g_q

            memory_refreshed += _schedule_memory_summary_for_user(
                user,
                ref_now=ref_now,
                skip_memory=skip_memory,
            )

            e_sent, q_def = _dispatch_due_notifications_for_user(
                user,
                profile,
                ref_now=ref_now,
                in_quiet_hours=in_quiet,
                dry_run=dry_run,
            )
            emails_sent += e_sent
            quiet_deferred += q_def

            if dry_run:
                transaction.set_rollback(True)

    duration_ms = int((time_mod.monotonic() - started) * 1000)
    report = SchedulerRunReport(
        users_scanned=users_scanned,
        checkins_created=checkins_created,
        regret_alerts_created=regret_created,
        renewals_created=renewals_created,
        gmail_syncs_run=gmail_syncs,
        gmail_items_queued=gmail_queued,
        memory_summaries_refreshed=memory_refreshed,
        emails_sent=emails_sent,
        quiet_deferred=quiet_deferred,
        dry_run=dry_run,
        duration_ms=duration_ms,
        monthly_reports_created=monthly_reports_created,
    )
    logger.info(
        "scheduled_jobs_done users=%s checkins=%s regret=%s renewals=%s "
        "monthly=%s gmail_syncs=%s memory=%s emails=%s quiet_deferred=%s dry_run=%s ms=%s",
        report.users_scanned,
        report.checkins_created,
        report.regret_alerts_created,
        report.renewals_created,
        report.monthly_reports_created,
        report.gmail_syncs_run,
        report.memory_summaries_refreshed,
        report.emails_sent,
        report.quiet_deferred,
        report.dry_run,
        report.duration_ms,
    )
    return report
