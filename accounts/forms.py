"""Forms for onboarding, user profile settings, and account deletion."""

from django import forms

from accounts.models import UserProfile

PURPOSE_CHOICES = [
    ("track", "Keep track of recurring money — upcoming payments & cancel deadlines."),
    ("worth", "Check what's worth it — compare what I promised vs how often I use it."),
    ("advice", "Get calm renewal nudges — Renew, Downgrade, Pause, or Cancel suggestions."),
]


class OnboardingStep1Form(forms.Form):
    """Step 1: user role."""

    role = forms.ChoiceField(
        choices=UserProfile.Role.choices,
        widget=forms.RadioSelect,
        label="Your situation",
    )


class OnboardingStep2Form(forms.Form):
    """Step 2: monthly budget and currency."""

    monthly_budget = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=12,
        decimal_places=2,
        label="Monthly budget",
    )
    currency = forms.ChoiceField(
        choices=UserProfile.Currency.choices,
        label="Currency",
    )


class OnboardingStep3Form(forms.Form):
    """Step 3: dashboard focus multi-select."""

    purposes = forms.MultipleChoiceField(
        choices=PURPOSE_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Choose one or more",
    )


class OnboardingStep4Form(forms.Form):
    """Step 4: check-in frequency, quiet hours, and 18+ confirmation."""

    check_in_frequency = forms.ChoiceField(
        choices=UserProfile.Frequency.choices,
        label="Check-in rhythm",
    )
    custom_check_in_days = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=30,
        label="Custom check-in every N days",
    )
    quiet_hours_start = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        label="Quiet hours start",
    )
    quiet_hours_end = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        label="Quiet hours end",
    )
    age_confirmed = forms.BooleanField(
        required=False,
        label="I confirm I am 18 or older",
    )

    def clean(self) -> dict[str, object]:
        """Require custom_check_in_days when Custom rhythm is selected."""
        cleaned = super().clean() or {}
        if cleaned.get("check_in_frequency") == UserProfile.Frequency.CUSTOM and not cleaned.get(
            "custom_check_in_days"
        ):
            self.add_error(
                "custom_check_in_days",
                "Enter how many days between check-ins (1 to 30).",
            )
        return cleaned


class UserSettingsForm(forms.Form):
    """Settings form for updating UserProfile fields."""

    role = forms.ChoiceField(choices=UserProfile.Role.choices, label="Role")
    currency = forms.ChoiceField(
        choices=UserProfile.Currency.choices,
        label="Currency & grouping",
    )
    locale = forms.ChoiceField(
        choices=[
            ("en-IN", "India (₹1,23,456 grouping)"),
            ("en-US", "Standard international (123,456 grouping)"),
        ],
        label="Number formatting",
    )
    monthly_budget = forms.DecimalField(
        required=False,
        min_value=0,
        max_digits=12,
        decimal_places=2,
        label="Monthly target budget",
    )
    purposes = forms.MultipleChoiceField(
        choices=PURPOSE_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Dashboard modules",
    )
    check_in_frequency = forms.ChoiceField(
        choices=UserProfile.Frequency.choices,
        label="Check-in frequency",
    )
    period_tracking_mode = forms.ChoiceField(
        choices=UserProfile.PeriodMode.choices,
        label="How tracking periods divide",
        required=False,
    )
    custom_check_in_days = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=30,
        label="Custom interval (days)",
    )
    quiet_hours_start = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        label="Quiet hours start",
    )
    quiet_hours_end = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}),
        label="Quiet hours end",
    )
    ask_less = forms.BooleanField(
        required=False,
        label="Ask me less (longer cooldown between prompts)",
    )
    email_reminders_enabled = forms.BooleanField(
        required=False,
        label="Send calm email summaries for due alerts (in-app inbox always stays on)",
    )
    age_confirmed = forms.BooleanField(
        required=False,
        label="I confirm I am 18 or older (required for optional Gmail connection)",
    )

    def clean(self) -> dict[str, object]:
        """Require custom_check_in_days when Custom frequency is selected."""
        cleaned = super().clean() or {}
        if cleaned.get("check_in_frequency") == UserProfile.Frequency.CUSTOM and not cleaned.get(
            "custom_check_in_days"
        ):
            self.add_error(
                "custom_check_in_days",
                "Enter how many days between check-ins (1 to 30).",
            )
        return cleaned


class DevLoginForm(forms.Form):
    """DEBUG-only login form accepting an email address for local testing."""

    email = forms.EmailField(label="Dev account email", initial="aarav@example.com")


class DemoLoginForm(forms.Form):
    """Env-gated preview workspace sign-in form requiring configured demo passcode."""

    passcode = forms.CharField(
        max_length=128,
        label="Demo access code",
        widget=forms.PasswordInput(
            attrs={"class": "input", "autocomplete": "current-password"},
        ),
    )


class DeleteAccountForm(forms.Form):
    """Explicit confirmation form before deleting all user data."""

    confirmation = forms.CharField(
        max_length=16,
        label="Type DELETE to permanently erase your account and data",
    )

    def clean_confirmation(self) -> str:
        """Validate exact uppercase DELETE confirmation."""
        val = (self.cleaned_data.get("confirmation") or "").strip()
        if val != "DELETE":
            raise forms.ValidationError("Please type DELETE exactly to confirm.")
        return val
