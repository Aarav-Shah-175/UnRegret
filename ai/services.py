"""Application services for pasted-receipt queueing, review actions, and AI buddy phrasing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser
from django.db import transaction
from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from accounts.services import format_money, get_or_create_profile
from ai.gateway import BillExtractionResult, PhrasedNoteResult, extract_bill, phrase_note
from ai.memory import assemble_user_context
from ai.models import AiNote
from engine import answer_template_question
from ledger.models import Commitment
from ledger.services import CommitmentSummary


@dataclass(frozen=True)
class QueueItemViewData:
    """Presentation wrapper around an unconfirmed pending Commitment."""

    commitment: Commitment
    amount_formatted: str
    missing_hints: list[str]


def list_pending_queue(user: AbstractBaseUser) -> QuerySet[Commitment]:
    """Return all unconfirmed draft commitments strictly owned by ``user``."""
    return Commitment.objects.filter(user=user, confirmed=False).order_by("-created_at")


def build_queue_view_data(
    user: AbstractBaseUser,
    *,
    items: Sequence[Commitment] | None = None,
) -> list[QueueItemViewData]:
    """Attach localized formatting and missing-field hints for pending queue items."""
    profile = get_or_create_profile(user)
    target_items = items if items is not None else list_pending_queue(user)
    rows: list[QueueItemViewData] = []
    for item in target_items:
        missing: list[str] = []
        if item.merchant in ("Unidentified Merchant", "Unknown"):
            missing.append("Merchant name unclear")
        if item.amount <= Decimal("0.00"):
            missing.append("Amount needs confirmation")
        if item.next_due is None and item.billing_cycle != Commitment.BillingCycle.ONE_TIME:
            missing.append("No renewal date found")
        if item.cancel_deadline is None:
            missing.append("No cancel deadline detected")
        rows.append(
            QueueItemViewData(
                commitment=item,
                amount_formatted=format_money(item.amount, item.currency, profile.locale),
                missing_hints=missing,
            )
        )
    return rows


def get_pending_commitment_or_404(user: AbstractBaseUser, pk: int) -> Commitment:
    """Fetch an unconfirmed queue draft owned by ``user`` or raise Http404."""
    return get_object_or_404(Commitment, pk=pk, user=user, confirmed=False)


@transaction.atomic
def paste_and_queue_receipt(
    user: AbstractBaseUser,
    raw_text: str,
) -> tuple[Commitment, BillExtractionResult]:
    """Redact, extract, and queue a receipt draft without marking it confirmed yet."""
    profile = get_or_create_profile(user)
    result = extract_bill(raw_text, user_id=user.pk)
    ext = result.extracted

    valid_cycles = {choice for choice, _ in Commitment.BillingCycle.choices}
    cycle = (
        ext.billing_cycle if ext.billing_cycle in valid_cycles else Commitment.BillingCycle.MONTHLY
    )
    amount = ext.amount if ext.amount is not None else Decimal("0.00")

    draft = Commitment.objects.create(
        user=user,
        merchant=(ext.merchant or "Unidentified Merchant")[:120],
        category=(ext.category or "Other")[:64],
        amount=amount,
        currency=ext.currency or profile.currency,
        billing_cycle=cycle,
        next_due=ext.due_or_renewal_date,
        cancel_deadline=ext.cancel_deadline,
        source=Commitment.Source.PASTED,
        status=Commitment.Status.ACTIVE,
        confirmed=False,
        sender_domain=f"pasted ({result.source})",
        evidence_snippet=result.evidence_snippet[:200],
    )
    return draft, result


@transaction.atomic
def confirm_pending_commitment(commitment: Commitment) -> Commitment:
    """Promote an unconfirmed queue item into the user's real Regret Ledger."""
    commitment.confirmed = True
    commitment.save(update_fields=["confirmed", "updated_at"])
    return commitment


@transaction.atomic
def dismiss_pending_commitment(commitment: Commitment) -> None:
    """Discard an unconfirmed queue item ('Not mine')."""
    if commitment.confirmed:
        raise ValueError("Cannot discard an already-confirmed commitment via queue dismiss.")
    commitment.delete()


def build_facts_for_summary(summary: CommitmentSummary) -> dict[str, object]:
    """Collect strictly code-computed numbers & template fallbacks for ``phrase_note``."""
    return {
        "merchant": summary.commitment.merchant,
        "category": summary.commitment.category,
        "actual_uses": summary.actual_uses,
        "promised_uses": summary.promised_uses,
        "utilization_pct": summary.utilization_pct,
        "amount_formatted": summary.amount_formatted,
        "cost_per_use_formatted": summary.cost_per_use_formatted,
        "worth_score": summary.worth.worth_score,
        "verdict": summary.worth.verdict_label,
        "recommendation": summary.recommendation.action_label,
        "money_impact_formatted": summary.money_impact_formatted,
        "cancel_deadline_label": summary.cancel_deadline_label,
        "template_message": summary.buddy_note.message,
        "tap_replies": list(summary.buddy_note.tap_replies),
    }


def answer_or_phrase_for_summary(
    user: AbstractBaseUser,
    summary: CommitmentSummary,
    *,
    question: str | None = None,
) -> PhrasedNoteResult:
    """Answer an item question or refresh a buddy note via gateway with template fallback."""
    facts = build_facts_for_summary(summary)
    if question:
        facts["template_answer"] = answer_template_question(
            question,
            note=summary.buddy_note,
            recommendation=summary.recommendation,
            worth=summary.worth,
            merchant=summary.commitment.merchant,
        )

    if not getattr(settings, "AI_ENABLED", False):
        fallback_note = str(facts.get("template_answer") or summary.buddy_note.message)
        return PhrasedNoteResult(
            note=fallback_note,
            suggested_replies=summary.buddy_note.tap_replies,
            source="template_fallback",
        )

    memory_context = assemble_user_context(user, commitment=summary.commitment)
    result = phrase_note(
        facts,
        user_id=user.pk,
        memory_context=memory_context,
        question=question,
    )
    if result.source == "groq" and not question:
        AiNote.objects.create(
            commitment=summary.commitment,
            text=result.note,
            facts_used={
                "worth_score": summary.worth.worth_score,
                "actual_uses": summary.actual_uses,
                "promised_uses": summary.promised_uses,
            },
        )
    return result
