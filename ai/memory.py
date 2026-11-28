"""Per-user persistent AI context assembly, editing, deletion, and rolling summarization."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import PreferenceWeight
from accounts.services import format_money, get_or_create_profile
from ai.models import MemoryNote
from ai.redaction import redact_pii
from ledger.models import Commitment, UsageEvent


def list_user_memories(user: AbstractBaseUser) -> QuerySet[MemoryNote]:
    """Return all saved MemoryNote records strictly owned by ``user``."""
    return MemoryNote.objects.filter(user=user).order_by("-updated_at", "-created_at")


def get_user_memory_or_404(user: AbstractBaseUser, pk: int) -> MemoryNote:
    """Fetch a single MemoryNote owned by ``user`` or raise Http404."""
    return get_object_or_404(MemoryNote, pk=pk, user=user)


@transaction.atomic
def save_user_memory_note(
    user: AbstractBaseUser,
    *,
    kind: str,
    text: str,
    pk: int | None = None,
    source: str = "user",
) -> MemoryNote:
    """Create or edit a user's persistent MemoryNote while stripping sensitive PII."""
    cleaned = redact_pii(text, max_chars=500).strip()
    if pk is not None:
        note = get_user_memory_or_404(user, pk)
        note.kind = kind
        note.text = cleaned
        note.save(update_fields=["kind", "text", "updated_at"])
        return note
    return MemoryNote.objects.create(user=user, kind=kind, text=cleaned, source=source)


@transaction.atomic
def delete_user_memory_note(user: AbstractBaseUser, pk: int) -> None:
    """Delete a user-owned MemoryNote cleanly."""
    note = get_user_memory_or_404(user, pk)
    note.delete()


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def assemble_user_context(
    user: AbstractBaseUser,
    *,
    commitment: Commitment | None = None,
    max_tokens: int | None = None,
) -> dict[str, object]:
    """Assemble compact per-user DB context within a strict token budget (~4 chars/token)."""
    budget_tokens = max_tokens or int(getattr(settings, "AI_MAX_MEMORY_TOKENS", 600))
    char_budget = max(400, budget_tokens * 4)

    profile = get_or_create_profile(user)
    budget_str = (
        format_money(profile.monthly_budget, profile.currency, profile.locale)
        if profile.monthly_budget is not None
        else "Unset"
    )

    weights = [
        {
            "item": w.commitment.merchant if w.commitment else w.category,
            "weight": w.weight,
        }
        for w in PreferenceWeight.objects.filter(user=user).select_related("commitment")[:5]
    ]

    commitments_qs = Commitment.objects.filter(
        user=user,
        confirmed=True,
        status__in=[Commitment.Status.ACTIVE, Commitment.Status.ENDING_SOON],
    ).order_by("next_due")[:6]
    active_items = [
        {
            "merchant": c.merchant,
            "category": c.category,
            "amount": format_money(c.amount, c.currency, profile.locale),
            "cycle": c.billing_cycle,
        }
        for c in commitments_qs
    ]

    today = timezone.localdate()
    since_day = today - timedelta(days=14)
    recent_events = [
        {
            "merchant": ev.commitment.merchant,
            "date": ev.date.isoformat(),
            "count": ev.count,
        }
        for ev in UsageEvent.objects.filter(
            commitment__user=user,
            date__gte=since_day,
        )
        .select_related("commitment")
        .order_by("-date")[:8]
    ]

    memory_lines: list[str] = []
    used_chars = len(budget_str) + len(str(active_items)) + len(str(recent_events))
    for note in list_user_memories(user):
        entry = f"[{note.get_kind_display()}] {note.text}"
        if used_chars + len(entry) > char_budget:
            break
        memory_lines.append(entry)
        used_chars += len(entry)

    payload: dict[str, object] = {
        "role": profile.role,
        "currency": profile.currency,
        "monthly_budget": budget_str,
        "focus_item": commitment.merchant if commitment else None,
        "preference_weights": weights,
        "active_commitments": active_items,
        "recent_checkins": recent_events,
        "memory_notes": memory_lines,
        "estimated_tokens": _estimate_tokens(f"{active_items}{recent_events}{memory_lines}"),
    }
    return payload


@transaction.atomic
def refresh_user_memory_summary(user: AbstractBaseUser) -> MemoryNote:
    """Compress user context and older history into a rolling summary MemoryNote."""
    from ai.gateway import summarize_memory

    context = assemble_user_context(user)
    summary_result = summarize_memory(context, user_id=user.pk)

    existing = MemoryNote.objects.filter(
        user=user,
        kind=MemoryNote.Kind.SUMMARY,
    ).first()
    if existing is not None:
        existing.text = summary_result.summary_text[:500]
        existing.source = summary_result.source
        existing.save(update_fields=["text", "source", "updated_at"])
        return existing

    return MemoryNote.objects.create(
        user=user,
        kind=MemoryNote.Kind.SUMMARY,
        text=summary_result.summary_text[:500],
        source=summary_result.source,
    )
