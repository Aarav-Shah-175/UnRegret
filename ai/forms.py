"""Forms for pasting receipts/bills and editing persistent memory notes."""

from django import forms

from ai.models import MemoryNote


class PasteReceiptForm(forms.Form):
    """Form accepting pasted SMS, invoice, or receipt text for redacted extraction."""

    receipt_text = forms.CharField(
        max_length=4000,
        label="Receipt or renewal text",
        help_text=(
            "Personal details (emails, phones, card/account numbers, addresses) are stripped "
            "automatically before any processing, and the full text is never stored."
        ),
        widget=forms.Textarea(
            attrs={
                "class": "input",
                "id": "paste-receipt-text",
                "rows": 4,
                "placeholder": (
                    "e.g. Receipt from StreamBox Cinema — ₹649/month billed on Dec 19. "
                    "Cancel before Dec 18."
                ),
            }
        ),
    )


class MemoryNoteForm(forms.Form):
    """Form to create or update a user-owned MemoryNote item."""

    kind = forms.ChoiceField(
        choices=MemoryNote.Kind.choices,
        label="Note type",
        widget=forms.Select(attrs={"class": "select"}),
    )
    text = forms.CharField(
        max_length=500,
        label="What should I remember?",
        help_text="Kept short and editable — avoid adding card numbers or sensitive details.",
        widget=forms.TextInput(
            attrs={
                "class": "input",
                "placeholder": "e.g. Prefer lower-cost student tiers where available.",
            }
        ),
    )
