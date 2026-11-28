"""Idempotent demo-data generator for offline manual preview (works with AI & Gmail off)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import PreferenceWeight, UserProfile
from accounts.services import dev_login_or_create_user, get_or_create_profile
from ai.memory import refresh_user_memory_summary, save_user_memory_note
from ai.models import MemoryNote
from ledger.models import Commitment, PromisePlan, UsageEvent
from notifications.services import run_scheduled_jobs
from reports.models import MonthlyReview

User = get_user_model()


class Command(BaseCommand):
    """Populate realistic offline demo commitments, promises, check-ins, and notifications."""

    help = "Seed idempotent offline demo commitments, usage events, and review queue items."

    def add_arguments(self, parser: Any) -> None:
        """Accept optional target user email and reset flag."""
        parser.add_argument(
            "--email",
            type=str,
            default="demo@unregret.local",
            help="Email address for the demo user account (default: demo@unregret.local).",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Clear existing demo commitments and notifications before reseeding.",
        )

    @transaction.atomic
    def handle(self, *args: object, **options: Any) -> None:
        """Create or update deterministic offline demo records for walkthroughs and QA."""
        email = str(options.get("email") or "demo@unregret.local").strip().lower()
        reset = bool(options.get("reset", False))

        user = dev_login_or_create_user(email, first_name="Aarav")
        profile = get_or_create_profile(user)
        profile.role = UserProfile.Role.EMPLOYEE
        profile.monthly_budget = Decimal("12000.00")
        profile.currency = UserProfile.Currency.INR
        profile.locale = "en-IN"
        profile.purposes = ["track", "worth", "advice"]
        profile.check_in_frequency = UserProfile.Frequency.EVERY_2_DAYS
        profile.onboarding_completed = True
        profile.onboarding_step = 4
        profile.save()

        if reset:
            Commitment.objects.filter(user=user).delete()
            MemoryNote.objects.filter(user=user).delete()

        today = timezone.localdate()
        specs = [
            {
                "merchant": "CityFit Gym",
                "category": "Fitness",
                "amount": Decimal("1800.00"),
                "cycle": Commitment.BillingCycle.MONTHLY,
                "next_due": today + timedelta(days=5),
                "cancel_deadline": today + timedelta(days=3),
                "promised": 12,
                "actual": 2,
                "weight": 3,
                "rating": 2,
                "cancel_url": "https://example.com/cityfit/manage",
            },
            {
                "merchant": "NoteCloud Pro",
                "category": "Software",
                "amount": Decimal("450.00"),
                "cycle": Commitment.BillingCycle.MONTHLY,
                "next_due": today + timedelta(days=12),
                "cancel_deadline": None,
                "promised": 15,
                "actual": 14,
                "weight": 5,
                "rating": 5,
                "cancel_url": "",
            },
            {
                "merchant": "StreamBox Cinema",
                "category": "Streaming",
                "amount": Decimal("649.00"),
                "cycle": Commitment.BillingCycle.MONTHLY,
                "next_due": today + timedelta(days=4),
                "cancel_deadline": today + timedelta(days=2),
                "promised": 8,
                "actual": 1,
                "weight": 2,
                "rating": 1,
                "cancel_url": "https://example.com/streambox/account",
            },
            {
                "merchant": "SoundWave Plus",
                "category": "Audio",
                "amount": Decimal("299.00"),
                "cycle": Commitment.BillingCycle.MONTHLY,
                "next_due": today + timedelta(days=18),
                "cancel_deadline": None,
                "promised": 10,
                "actual": 6,
                "weight": 4,
                "rating": 4,
                "cancel_url": "",
            },
        ]

        month_start = today.replace(day=1)
        for spec in specs:
            item, created = Commitment.objects.get_or_create(
                user=user,
                merchant=spec["merchant"],
                confirmed=True,
                defaults={
                    "category": spec["category"],
                    "amount": spec["amount"],
                    "currency": "INR",
                    "billing_cycle": spec["cycle"],
                    "next_due": spec["next_due"],
                    "cancel_deadline": spec["cancel_deadline"],
                    "source": Commitment.Source.MANUAL,
                    "status": Commitment.Status.ACTIVE,
                    "cancel_url": spec["cancel_url"],
                },
            )
            PromisePlan.objects.update_or_create(
                commitment=item,
                defaults={"promised_uses_per_month": spec["promised"]},
            )
            if created or not item.usage_events.exists():
                UsageEvent.objects.create(
                    commitment=item,
                    date=today,
                    count=spec["actual"],
                )
            PreferenceWeight.objects.update_or_create(
                user=user,
                commitment=item,
                defaults={"weight": spec["weight"], "category": spec["category"]},
            )
            MonthlyReview.objects.update_or_create(
                user=user,
                commitment=item,
                month=month_start,
                defaults={
                    "actual_use": spec["actual"],
                    "user_rating": spec["rating"],
                },
            )

        # Seed one calm unconfirmed draft in "Check these" queue
        Commitment.objects.get_or_create(
            user=user,
            merchant="FocusTimer Yearly",
            confirmed=False,
            defaults={
                "category": "Productivity",
                "amount": Decimal("1499.00"),
                "currency": "INR",
                "billing_cycle": Commitment.BillingCycle.YEARLY,
                "next_due": today + timedelta(days=9),
                "cancel_deadline": today + timedelta(days=6),
                "source": Commitment.Source.PASTED,
                "evidence_snippet": "FocusTimer renewal ₹1,499/yr [EMAIL_REDACTED]",
            },
        )

        if not MemoryNote.objects.filter(user=user).exists():
            save_user_memory_note(
                user,
                kind=MemoryNote.Kind.GOAL,
                text="Keep monthly recurring tools and memberships under ₹12,000.",
            )
            save_user_memory_note(
                user,
                kind=MemoryNote.Kind.PREFERENCE,
                text="Prefers calm two-day check-in nudges without weekend guilt.",
            )
            refresh_user_memory_summary(user)

        run_scheduled_jobs(user_id=user.pk, skip_gmail=True, skip_memory=True)
        self.stdout.write(self.style.SUCCESS(f"Seeded offline demo workspace cleanly for {email}."))
