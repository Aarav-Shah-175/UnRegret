"""HTTP views for optional read-only Gmail incremental consent, sync, revoke, and delete."""

from __future__ import annotations

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.services import get_or_create_profile
from gmail_sync.crypto import TokenCryptoError
from gmail_sync.models import GmailConnection
from gmail_sync.services import (
    GmailConfigurationError,
    GmailPermissionError,
    GmailTokenExpiredError,
    complete_gmail_oauth,
    delete_all_gmail_data,
    disconnect_user_gmail,
    get_connection_for_user,
    start_gmail_oauth,
    sync_user_gmail,
)
from ledger.models import Commitment

_SESSION_STATE_KEY = "gmail_oauth_state"
_SESSION_VERIFIER_KEY = "gmail_oauth_code_verifier"
logger = logging.getLogger(__name__)


@login_required
def gmail_connect_view(request: HttpRequest) -> HttpResponse:
    """Display read-only Gmail status, Limited Use explanation, and connect/manage actions."""
    profile = get_or_create_profile(request.user)
    conn = get_connection_for_user(request.user)
    gmail_item_count = Commitment.objects.filter(
        user=request.user,
        source=Commitment.Source.GMAIL,
    ).count()
    oauth_configured = bool(
        getattr(settings, "GOOGLE_CLIENT_ID", "") and getattr(settings, "GOOGLE_CLIENT_SECRET", "")
    )
    return render(
        request,
        "gmail_sync/connect.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
            "profile": profile,
            "connection": conn,
            "gmail_enabled": getattr(settings, "GMAIL_ENABLED", False),
            "oauth_configured": oauth_configured,
            "gmail_item_count": gmail_item_count,
            "redirect_uri": request.build_absolute_uri(reverse("gmail_sync:callback")),
        },
    )


@login_required
@require_POST
def gmail_start_oauth_view(request: HttpRequest) -> HttpResponse:
    """Redirect signed-in 18+ user to Google OAuth requesting only gmail.readonly."""
    redirect_uri = request.build_absolute_uri(reverse("gmail_sync:callback"))
    allow_http = not request.is_secure()
    try:
        auth_url, state, code_verifier = start_gmail_oauth(
            request.user,
            redirect_uri=redirect_uri,
            allow_insecure_http=allow_http,
        )
    except (GmailConfigurationError, GmailPermissionError, TokenCryptoError) as exc:
        messages.error(request, str(exc))
        return redirect("gmail_sync:connect")

    request.session[_SESSION_STATE_KEY] = state
    if code_verifier is not None:
        request.session[_SESSION_VERIFIER_KEY] = code_verifier
    else:
        request.session.pop(_SESSION_VERIFIER_KEY, None)
    return redirect(auth_url)


@login_required
def gmail_callback_view(request: HttpRequest) -> HttpResponse:
    """Handle incremental Gmail OAuth callback cleanly and encrypt stored refresh token."""
    if request.GET.get("error"):
        messages.info(
            request,
            "Gmail connection was cancelled — everything keeps working cleanly in manual mode.",
        )
        request.session.pop(_SESSION_STATE_KEY, None)
        request.session.pop(_SESSION_VERIFIER_KEY, None)
        return redirect("gmail_sync:connect")

    expected_state = str(request.session.pop(_SESSION_STATE_KEY, "") or "")
    code_verifier = request.session.pop(_SESSION_VERIFIER_KEY, None)
    received_state = str(request.GET.get("state") or "")
    redirect_uri = request.build_absolute_uri(reverse("gmail_sync:callback"))

    try:
        complete_gmail_oauth(
            request.user,
            authorization_response=request.build_absolute_uri(),
            expected_state=expected_state,
            received_state=received_state,
            redirect_uri=redirect_uri,
            code_verifier=str(code_verifier) if code_verifier is not None else None,
            allow_insecure_http=not request.is_secure(),
        )
    except (
        GmailConfigurationError,
        GmailPermissionError,
        GmailTokenExpiredError,
        TokenCryptoError,
    ) as exc:
        messages.error(request, str(exc))
        return redirect("gmail_sync:connect")
    except Exception:  # noqa: BLE001 - avoid exposing internal OAuth tracebacks
        messages.error(
            request,
            "Could not complete Gmail connection right now. Please try again in a moment.",
        )
        return redirect("gmail_sync:connect")

    messages.success(
        request,
        "Connected read-only Gmail access cleanly. You can scan the last 90 days anytime.",
    )
    return redirect("gmail_sync:connect")


@login_required
@require_POST
def gmail_sync_view(request: HttpRequest) -> HttpResponse:
    """Scan Gmail messages for bills/receipts into 'Check these' unconfirmed queue."""
    try:
        outcome = sync_user_gmail(request.user)
    except (GmailConfigurationError, GmailPermissionError, TokenCryptoError) as exc:
        messages.error(request, str(exc))
        return redirect("gmail_sync:connect")
    except Exception:  # noqa: BLE001 - avoid exposing internal network/SDK tracebacks
        logger.exception("gmail_sync_unexpected_error user_id=%s", request.user.pk)
        messages.error(
            request,
            "Could not scan Gmail right now — manual tracking keeps working calmly.",
        )
        return redirect("gmail_sync:connect")

    if outcome.token_expired:
        messages.warning(request, outcome.status_message)
        return redirect("gmail_sync:connect")

    messages.success(request, outcome.status_message)
    if outcome.queued_count > 0:
        return redirect("ai:queue")
    return redirect("gmail_sync:connect")


@login_required
@require_POST
def gmail_disconnect_view(request: HttpRequest) -> HttpResponse:
    """Revoke Gmail OAuth token and clear encrypted token from DB."""
    conn = get_connection_for_user(request.user)
    if conn is None or conn.status == GmailConnection.Status.REVOKED:
        messages.info(request, "Gmail is already disconnected.")
        return redirect("gmail_sync:connect")

    disconnect_user_gmail(request.user)
    messages.info(
        request,
        "Disconnected Gmail and wiped the stored refresh token. Manual mode remains active.",
    )
    return redirect("gmail_sync:connect")


@login_required
@require_POST
def gmail_delete_data_view(request: HttpRequest) -> HttpResponse:
    """Revoke access and erase GmailConnection plus every Gmail-imported commitment."""
    deleted_items = delete_all_gmail_data(request.user)
    messages.success(
        request,
        f"Disconnected Gmail and erased {deleted_items} Gmail-imported item(s) permanently.",
    )
    return redirect("gmail_sync:connect")
