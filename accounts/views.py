"""HTTP views for auth, onboarding, settings, privacy, export, and deletion."""

import json
import secrets

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.forms import (
    DeleteAccountForm,
    DemoLoginForm,
    DevLoginForm,
    OnboardingStep1Form,
    OnboardingStep2Form,
    OnboardingStep3Form,
    OnboardingStep4Form,
    UserSettingsForm,
)
from accounts.services import (
    delete_user_account_data,
    dev_login_or_create_user,
    export_user_data_payload,
    format_money,
    get_or_create_profile,
    save_onboarding_step,
    update_profile_settings,
)
from gmail_sync.services import get_connection_for_user
from ledger.models import Commitment

ONBOARDING_STEPS: dict[int, dict[str, str]] = {
    1: {
        "title": "Which describes you best?",
        "reason": "I ask so I can tailor renewal thresholds and tone.",
    },
    2: {
        "title": "Monthly budget to keep an eye on",
        "reason": "I ask so we can compare your commitments against a real limit.",
    },
    3: {
        "title": "What do you want from UnRegret?",
        "reason": "I ask so your dashboard shows only the modules you want.",
    },
    4: {
        "title": "How often should I check in?",
        "reason": "I ask so check-ins stay helpful and respect your quiet hours.",
    },
}


def login_view(request: HttpRequest) -> HttpResponse:
    """Render Google Sign-In and (in DEBUG mode only) the local dev login form."""
    if request.user.is_authenticated:
        return redirect("home")

    return render(
        request,
        "accounts/login.html",
        {
            "app_name": settings.APP_NAME,
            "dev_form": DevLoginForm() if settings.DEBUG else None,
            "deleted": request.GET.get("deleted") == "1",
            "logged_out": request.GET.get("logged_out") == "1",
        },
    )


def dev_login_view(request: HttpRequest) -> HttpResponse:
    """Sign in a local dev user when DEBUG=True; strictly disabled in production."""
    if not settings.DEBUG:
        raise Http404("Not found")
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    form = DevLoginForm(request.POST)
    if not form.is_valid():
        return render(
            request,
            "accounts/login.html",
            {"app_name": settings.APP_NAME, "dev_form": form},
            status=400,
        )

    user = dev_login_or_create_user(form.cleaned_data["email"])
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("accounts:post_login")


def demo_login_view(request: HttpRequest) -> HttpResponse:
    """Sign in to seeded demo workspace when env-gated demo access is explicitly enabled."""
    expected_passcode = str(getattr(settings, "DEMO_LOGIN_PASSWORD", "") or "").strip()
    if not getattr(settings, "DEMO_LOGIN_ENABLED", False) or not expected_passcode:
        raise Http404("Not found")
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    form = DemoLoginForm(request.POST)
    if not form.is_valid():
        return render(
            request,
            "accounts/login.html",
            {
                "app_name": settings.APP_NAME,
                "dev_form": DevLoginForm() if settings.DEBUG else None,
                "demo_error": "Enter the demo access code to continue.",
            },
            status=400,
        )

    provided_passcode = str(form.cleaned_data["passcode"]).strip()
    if not secrets.compare_digest(
        provided_passcode.encode("utf-8"),
        expected_passcode.encode("utf-8"),
    ):
        return render(
            request,
            "accounts/login.html",
            {
                "app_name": settings.APP_NAME,
                "dev_form": DevLoginForm() if settings.DEBUG else None,
                "demo_error": "That demo access code did not match.",
            },
            status=403,
        )

    demo_email = str(getattr(settings, "DEMO_LOGIN_EMAIL", "") or "demo@unregret.local").strip()
    user = dev_login_or_create_user(demo_email, first_name="Aarav")
    if not Commitment.objects.filter(user=user).exists():
        call_command("seed_demo", email=user.email)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("home")


@require_POST
def logout_view(request: HttpRequest) -> HttpResponse:
    """Sign the current user out cleanly via POST."""
    logout(request)
    return redirect("/accounts/login/?logged_out=1")


@login_required
def post_login_view(request: HttpRequest) -> HttpResponse:
    """Route newly signed-in users to onboarding until completed."""
    profile = get_or_create_profile(request.user)
    if not profile.onboarding_completed:
        return redirect("accounts:onboarding")
    return redirect("home")


def _build_onboarding_form(step: int, profile: object, data: object = None) -> object:
    """Instantiate the form for onboarding step 1..4 bound or seeded from profile."""
    if step == 1:
        return OnboardingStep1Form(data=data, initial={"role": profile.role})  # type: ignore[attr-defined]
    if step == 2:
        return OnboardingStep2Form(
            data=data,
            initial={
                "monthly_budget": profile.monthly_budget,  # type: ignore[attr-defined]
                "currency": profile.currency,  # type: ignore[attr-defined]
            },
        )
    if step == 3:
        return OnboardingStep3Form(data=data, initial={"purposes": profile.purposes})  # type: ignore[attr-defined]
    return OnboardingStep4Form(
        data=data,
        initial={
            "check_in_frequency": profile.check_in_frequency,  # type: ignore[attr-defined]
            "custom_check_in_days": profile.custom_check_in_days,  # type: ignore[attr-defined]
            "quiet_hours_start": profile.quiet_hours_start,  # type: ignore[attr-defined]
            "quiet_hours_end": profile.quiet_hours_end,  # type: ignore[attr-defined]
            "age_confirmed": profile.age_confirmed,  # type: ignore[attr-defined]
        },
    )


@login_required
def onboarding_view(request: HttpRequest) -> HttpResponse:
    """Render and persist the single-question onboarding flow for request.user."""
    profile = get_or_create_profile(request.user)
    raw_step = request.GET.get("step") or request.POST.get("step") or str(profile.onboarding_step)
    try:
        step = max(1, min(4, int(raw_step)))
    except ValueError:
        step = 1

    if request.method == "POST":
        action = request.POST.get("action", "next")
        if action == "skip":
            save_onboarding_step(profile, step, {}, skip=True)
            if step >= 4:
                messages.info(request, "Onboarding saved. You can update anything in Settings.")
                return redirect("home")
            return redirect(f"/onboarding/?step={step + 1}")

        form = _build_onboarding_form(step, profile, data=request.POST)
        if form.is_valid():  # type: ignore[attr-defined]
            save_onboarding_step(profile, step, form.cleaned_data, skip=False)  # type: ignore[attr-defined]
            if step >= 4:
                messages.success(request, "All set! Your profile preferences are saved.")
                return redirect("home")
            return redirect(f"/onboarding/?step={step + 1}")
    else:
        form = _build_onboarding_form(step, profile)

    currency = profile.currency
    budget_chips = [
        {"value": amt, "label": format_money(amt, currency, profile.locale)}
        for amt in (5000, 10000, 15000, 25000)
    ]

    return render(
        request,
        "accounts/onboarding.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "onboarding",
            "step": step,
            "step_meta": ONBOARDING_STEPS[step],
            "form": form,
            "profile": profile,
            "budget_chips": budget_chips,
        },
    )


@login_required
def settings_view(request: HttpRequest) -> HttpResponse:
    """Display and save profile, locale, cadence, and privacy settings."""
    profile = get_or_create_profile(request.user)

    if request.method == "POST":
        form = UserSettingsForm(request.POST)
        if form.is_valid():
            profile = update_profile_settings(profile, form.cleaned_data)
            messages.success(request, "Your preferences were saved.")
            return redirect("accounts:settings")
    else:
        form = UserSettingsForm(
            initial={
                "role": profile.role,
                "currency": profile.currency,
                "locale": profile.locale,
                "monthly_budget": profile.monthly_budget,
                "purposes": profile.purposes,
                "check_in_frequency": profile.check_in_frequency,
                "period_tracking_mode": profile.period_tracking_mode,
                "custom_check_in_days": profile.custom_check_in_days,
                "quiet_hours_start": profile.quiet_hours_start,
                "quiet_hours_end": profile.quiet_hours_end,
                "ask_less": profile.ask_less,
                "email_reminders_enabled": profile.email_reminders_enabled,
                "age_confirmed": profile.age_confirmed,
            }
        )

    gmail_connection = get_connection_for_user(request.user)

    return render(
        request,
        "accounts/settings.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
            "profile": profile,
            "form": form,
            "gmail_connection": gmail_connection,
            "example_large": format_money(123456, profile.currency, profile.locale),
            "budget_formatted": (
                format_money(profile.monthly_budget, profile.currency, profile.locale)
                if profile.monthly_budget is not None
                else "Not set yet"
            ),
        },
    )


@login_required
def delete_data_view(request: HttpRequest) -> HttpResponse:
    """Confirm and permanently delete all user data and the account."""
    if request.method == "POST":
        form = DeleteAccountForm(request.POST)
        if form.is_valid():
            user = request.user
            logout(request)
            delete_user_account_data(user)
            return redirect("/accounts/login/?deleted=1")
    else:
        form = DeleteAccountForm()

    return render(
        request,
        "accounts/delete_data.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
            "form": form,
        },
    )


def privacy_view(request: HttpRequest) -> HttpResponse:
    """Display plain-language privacy, consent, Limited Use, retention, and contact info."""
    return render(
        request,
        "accounts/privacy.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "settings",
        },
    )


def terms_view(request: HttpRequest) -> HttpResponse:
    """Display plain-language Terms of Service."""
    return render(
        request,
        "accounts/terms.html",
        {
            "app_name": settings.APP_NAME,
            "active_nav": "terms",
        },
    )


@login_required
def export_data_view(request: HttpRequest) -> HttpResponse:
    """Download strictly request.user's own records as formatted JSON."""
    payload = export_user_data_payload(request.user)
    response = HttpResponse(
        json.dumps(payload, indent=2),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="unregret-data-export.json"'
    return response
