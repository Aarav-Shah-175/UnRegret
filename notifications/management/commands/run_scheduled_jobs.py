"""Idempotent management command intended to be invoked every 15 minutes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from notifications.services import run_scheduled_jobs


class Command(BaseCommand):
    """Run check-ins, regret alerts, renewals, optional Gmail sync, and memory summarization."""

    help = "Run idempotent scheduled reminder, sync, and summarization jobs."

    def add_arguments(self, parser: Any) -> None:
        """Define optional flags for local verification, dry runs, and targeted debugging."""
        parser.add_argument(
            "--now",
            type=str,
            default=None,
            help="Optional ISO-8601 reference timestamp (e.g. 2026-12-01T14:00:00+05:30).",
        )
        parser.add_argument(
            "--user-id",
            type=int,
            default=None,
            help="Optional user primary key to scope execution to a single user.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Evaluate jobs and roll back database writes without sending emails.",
        )
        parser.add_argument(
            "--skip-gmail",
            action="store_true",
            help="Skip scheduled read-only Gmail sync checks during this run.",
        )
        parser.add_argument(
            "--skip-memory",
            action="store_true",
            help="Skip scheduled memory summarization during this run.",
        )

    def handle(self, *args: object, **options: Any) -> None:
        """Execute scheduled jobs and print concise structured counters."""
        raw_now = options.get("now")
        parsed_now: datetime | None = None
        if raw_now:
            parsed_now = parse_datetime(str(raw_now))
            if parsed_now is None:
                raise CommandError(f"Invalid --now ISO datetime: {raw_now}")
            if timezone.is_naive(parsed_now):
                parsed_now = timezone.make_aware(parsed_now, timezone.get_current_timezone())

        report = run_scheduled_jobs(
            now=parsed_now,
            user_id=options.get("user_id"),
            dry_run=bool(options.get("dry_run", False)),
            skip_gmail=bool(options.get("skip_gmail", False)),
            skip_memory=bool(options.get("skip_memory", False)),
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"run_scheduled_jobs complete "
                f"(users={report.users_scanned}, checkins={report.checkins_created}, "
                f"regret={report.regret_alerts_created}, renewals={report.renewals_created}, "
                f"gmail_syncs={report.gmail_syncs_run}, "
                f"memory={report.memory_summaries_refreshed}, "
                f"emails={report.emails_sent}, quiet_deferred={report.quiet_deferred}, "
                f"dry_run={report.dry_run}, duration_ms={report.duration_ms})"
            )
        )
