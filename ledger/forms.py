"""Forms for creating, editing, promising, and checking in on commitments."""

from django import forms

from accounts.models import UserProfile
from ledger.models import Commitment


class CommitmentForm(forms.ModelForm):
    """Form to add or edit a tracked subscription, bill, or purchase."""

    class Meta:
        """ModelForm metadata mapping fields and accessible HTML5 widgets."""

        model = Commitment
        fields = [
            "merchant",
            "category",
            "amount",
            "currency",
            "billing_cycle",
            "next_due",
            "cancel_deadline",
            "cycle_start",
            "status",
            "personal_or_business",
            "cancel_url",
        ]
        labels = {
            "merchant": "Merchant or service name",
            "category": "Category",
            "amount": "Amount per billing cycle",
            "currency": "Currency",
            "billing_cycle": "Billing cycle",
            "next_due": "Next payment date",
            "cancel_deadline": "Last day to cancel / return",
            "cycle_start": "Cycle / subscription start date (optional)",
            "status": "Current status",
            "personal_or_business": "Personal or business?",
            "cancel_url": "Cancellation or manage page (optional)",
        }
        help_texts = {
            "merchant": "The subscription, gym, bill, or one-time item you want to track.",
            "category": "Optional grouping such as Fitness, Streaming, Software, or Learning.",
            "amount": "What you actually get charged for one cycle.",
            "next_due": "Optional — used to show your 30-day upcoming payments timeline.",
            "cancel_deadline": "Optional — triggers calm alerts 30, 14, 7, and 1 day before.",
            "cycle_start": (
                "Used to score pace fairly by day of cycle (defaults to today when adding)."
            ),
            "personal_or_business": "Helps keep personal and work expenses cleanly separated.",
            "cancel_url": "Save a link to find the cancel button fast later.",
        }
        widgets = {
            "merchant": forms.TextInput(
                attrs={
                    "class": "input",
                    "placeholder": "e.g. CityFit Gym or StreamBox",
                    "autocomplete": "organization",
                }
            ),
            "category": forms.TextInput(
                attrs={
                    "class": "input",
                    "placeholder": "e.g. Fitness, Streaming, Tools",
                }
            ),
            "amount": forms.NumberInput(
                attrs={
                    "class": "input",
                    "step": "0.01",
                    "min": "0",
                    "inputmode": "decimal",
                    "placeholder": "499.00",
                }
            ),
            "currency": forms.Select(
                choices=UserProfile.Currency.choices,
                attrs={"class": "select"},
            ),
            "billing_cycle": forms.Select(attrs={"class": "select"}),
            "next_due": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "class": "input"},
            ),
            "cancel_deadline": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "class": "input"},
            ),
            "cycle_start": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "class": "input"},
            ),
            "status": forms.Select(attrs={"class": "select"}),
            "personal_or_business": forms.Select(attrs={"class": "select"}),
            "cancel_url": forms.URLInput(
                attrs={
                    "class": "input",
                    "placeholder": "https://example.com/account",
                }
            ),
        }

    def __init__(self, *args: object, show_scope_tag: bool = True, **kwargs: object) -> None:
        """Optionally hide Personal/Business selector when user is not a Business owner."""
        super().__init__(*args, **kwargs)
        self.fields["currency"].choices = UserProfile.Currency.choices
        if not show_scope_tag and "personal_or_business" in self.fields:
            self.fields.pop("personal_or_business")


class PromisePlanForm(forms.Form):
    """Single-question monthly usage goal form with 'Not sure yet' support."""

    promised_uses_per_month = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=31,
        label="Planned days per month",
        help_text="Pick a number from 1 to 31, tap a preset chip, or choose Not sure yet.",
        widget=forms.NumberInput(
            attrs={
                "class": "input",
                "min": "1",
                "max": "31",
                "inputmode": "numeric",
                "placeholder": "e.g. 12",
            }
        ),
    )


class CheckinForm(forms.Form):
    """POST validation for one-tap commitment check-ins and subtractions."""

    choice = forms.ChoiceField(
        choices=[
            ("yes", "Yes"),
            ("no", "No"),
            ("count", "How many times"),
            ("minus", "Minus 1"),
            ("subtract", "Subtract uses"),
            ("skip", "Skip for now"),
        ]
    )
    count = forms.IntegerField(required=False, min_value=1, max_value=60, initial=1)

    def clean(self) -> dict[str, object]:
        """Default count to 1 when using count or subtract mode if omitted."""
        cleaned = super().clean() or {}
        if cleaned.get("choice") in ("count", "subtract") and not cleaned.get("count"):
            cleaned["count"] = 1
        return cleaned


class RatingPreferenceForm(forms.Form):
    """Optional importance weight (1-5) and 'was it worth it?' rating (1-5)."""

    preference_weight = forms.IntegerField(required=False, min_value=1, max_value=5)
    user_rating = forms.IntegerField(required=False, min_value=1, max_value=5)


class BuddyQuestionForm(forms.Form):
    """Single-question item box or scripted tap reply (no open chat)."""

    question = forms.CharField(required=False, max_length=200)
    tap_reply = forms.CharField(required=False, max_length=120)

    def resolved_question(self) -> str:
        """Return trimmed user question or tapped reply label."""
        cleaned = getattr(self, "cleaned_data", {})
        return str(cleaned.get("tap_reply") or cleaned.get("question") or "").strip()
