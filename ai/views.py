"""HTTP views for the Check-These queue, Paste-a-Receipt, and What I Remember pages."""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.services import get_or_create_profile
from ai.forms import MemoryNoteForm, PasteReceiptForm
from ai.memory import (
    delete_user_memory_note,
    get_user_memory_or_404,
    list_user_memories,
    refresh_user_memory_summary,
    save_user_memory_note,
)
from ai.services import (
    build_queue_view_data,
    confirm_pending_commitment,
    dismiss_pending_commitment,
    get_pending_commitment_or_404,
    list_pending_queue,
    paste_and_queue_receipt,
)
from gmail_sync.services import get_connection_for_user
from ledger.forms import CommitmentForm
from ledger.models import Commitment, PromisePlan
from ledger.services import update_commitment_for_user


@login_required
def queue_list_view(request: HttpRequest) -> HttpResponse:
    """Render paginated 'Check these' pending items and the 'Paste a receipt' form."""
    profile = get_or_create_profile(request.user)
    pending_qs = list_pending_queue(request.user)
    page_obj = Paginator(pending_qs, 12).get_page(request.GET.get("page"))
    queue_items = build_queue_view_data(request.user, items=page_obj.object_list)
    gmail_connection = get_connection_for_user(request.user)
    return render(
        request,
        "ai/queue.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "queue",
            "profile": profile,
            "queue_items": queue_items,
            "total_queue_count": page_obj.paginator.count,
            "page_obj": page_obj,
            "paste_form": PasteReceiptForm(),
            "ai_enabled": getattr(settings, "AI_ENABLED", False),
            "gmail_enabled": getattr(settings, "GMAIL_ENABLED", False),
            "gmail_connection": gmail_connection,
        },
    )


@login_required
@require_POST
def queue_paste_view(request: HttpRequest) -> HttpResponse:
    """Extract a pasted receipt (with PII redaction) into the unconfirmed review queue."""
    form = PasteReceiptForm(request.POST)
    if form.is_valid():
        draft, result = paste_and_queue_receipt(
            request.user,
            form.cleaned_data["receipt_text"],
        )
        messages.success(
            request,
            f"Extracted {draft.merchant} ({result.source}) into your Check-these queue. "
            "Review and confirm before it enters your ledger.",
        )
        return redirect("ai:queue")

    pending_qs = list_pending_queue(request.user)
    page_obj = Paginator(pending_qs, 12).get_page(request.GET.get("page"))
    queue_items = build_queue_view_data(request.user, items=page_obj.object_list)
    return render(
        request,
        "ai/queue.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "queue",
            "queue_items": queue_items,
            "total_queue_count": page_obj.paginator.count,
            "page_obj": page_obj,
            "paste_form": form,
            "ai_enabled": getattr(settings, "AI_ENABLED", False),
        },
        status=400,
    )


def _needs_promise_prompt(commitment: Commitment) -> bool:
    if commitment.billing_cycle == Commitment.BillingCycle.ONE_TIME:
        return False
    try:
        _ = commitment.promise_plan
        return False
    except PromisePlan.DoesNotExist:
        return True


@login_required
@require_POST
def queue_confirm_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Confirm a pending queue item and ask the one monthly-goal question if recurring."""
    draft = get_pending_commitment_or_404(request.user, pk)
    confirm_pending_commitment(draft)

    if _needs_promise_prompt(draft):
        target_url = reverse("ledger:promise", kwargs={"pk": draft.pk})
    else:
        target_url = reverse("ledger:detail", kwargs={"pk": draft.pk})

    if request.headers.get("HX-Request") == "true":
        resp = HttpResponse(status=200)
        resp["HX-Redirect"] = target_url
        return resp

    messages.success(request, f"Confirmed {draft.merchant} into your Regret Ledger.")
    return redirect(target_url)


@login_required
def queue_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Edit extracted fields on a pending queue item, confirming it on save."""
    draft = get_pending_commitment_or_404(request.user, pk)
    profile = get_or_create_profile(request.user)
    show_scope_tag = profile.role == "business"

    if request.method == "POST":
        form = CommitmentForm(request.POST, instance=draft, show_scope_tag=show_scope_tag)
        if form.is_valid():
            update_commitment_for_user(draft, form.cleaned_data)
            confirm_pending_commitment(draft)
            messages.success(request, f"Confirmed updated details for {draft.merchant}.")
            if _needs_promise_prompt(draft):
                return redirect("ledger:promise", pk=draft.pk)
            return redirect("ledger:detail", pk=draft.pk)
    else:
        form = CommitmentForm(instance=draft, show_scope_tag=show_scope_tag)

    return render(
        request,
        "ledger/form.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "queue",
            "mode": "queue_edit",
            "form": form,
            "profile": profile,
            "commitment": draft,
        },
    )


@login_required
@require_POST
def queue_dismiss_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Discard a pending item ('Not mine') cleanly without adding it to the ledger."""
    draft = get_pending_commitment_or_404(request.user, pk)
    merchant = draft.merchant
    dismiss_pending_commitment(draft)

    if request.headers.get("HX-Request") == "true":
        return render(
            request,
            "ai/partials/queue_dismissed.html",
            {"merchant": merchant},
        )

    messages.info(request, f"Removed {merchant} from your queue.")
    return redirect("ai:queue")


@login_required
def memory_list_view(request: HttpRequest) -> HttpResponse:
    """Display, add, edit, or delete persisted user MemoryNote records."""
    if request.method == "POST":
        form = MemoryNoteForm(request.POST)
        if form.is_valid():
            save_user_memory_note(
                request.user,
                kind=form.cleaned_data["kind"],
                text=form.cleaned_data["text"],
                source="user",
            )
            messages.success(request, "Saved memory note.")
            return redirect("ai:memory")
    else:
        form = MemoryNoteForm()

    page_obj = Paginator(list_user_memories(request.user), 20).get_page(request.GET.get("page"))
    return render(
        request,
        "ai/memory.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
            "memories": page_obj.object_list,
            "total_memories": page_obj.paginator.count,
            "page_obj": page_obj,
            "form": form,
            "ai_enabled": getattr(settings, "AI_ENABLED", False),
        },
    )


@login_required
@require_POST
def memory_edit_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Update one user-owned MemoryNote cleanly."""
    existing = get_user_memory_or_404(request.user, pk)
    form = MemoryNoteForm(request.POST)
    if form.is_valid():
        save_user_memory_note(
            request.user,
            kind=form.cleaned_data["kind"],
            text=form.cleaned_data["text"],
            pk=existing.pk,
        )
        messages.success(request, "Updated memory note.")
    else:
        messages.error(request, "Enter a non-empty memory note under 500 characters.")
    return redirect("ai:memory")


@login_required
@require_POST
def memory_delete_view(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete one user-owned MemoryNote cleanly."""
    delete_user_memory_note(request.user, pk)
    messages.info(request, "Deleted memory note.")
    return redirect("ai:memory")


@login_required
@require_POST
def memory_summarize_view(request: HttpRequest) -> HttpResponse:
    """Refresh the user's rolling summary MemoryNote via gateway or fallback."""
    note = refresh_user_memory_summary(request.user)
    messages.success(request, f"Updated rolling summary ({note.source}).")
    return redirect("ai:memory")
