"""Phase 1 sample data for the clickable UI skin (no database persistence yet)."""

from typing import TypedDict


class CommitmentSample(TypedDict):
    """Sample subscription or bill shown in Phase 1 skin templates."""

    slug: str
    merchant: str
    category: str
    amount: int
    amount_formatted: str
    billing_cycle: str
    next_due_label: str
    cancel_deadline_label: str
    days_to_deadline: int | None
    source: str
    status: str
    scope_tag: str
    promised_uses: int
    actual_uses: int
    utilization_pct: int
    cost_per_use: int
    cost_per_use_formatted: str
    worth_score: float
    verdict: str
    verdict_tone: str
    preference_weight: int
    buddy_note: str
    recommendation: str
    recommendation_reason: str
    next_steps: list[str]
    tap_replies: list[str]


class QueueItemSample(TypedDict):
    """Sample detected receipt or bill waiting in the review queue."""

    item_id: str
    merchant: str
    category: str
    amount: int
    amount_formatted: str
    billing_cycle: str
    due_label: str
    sender_domain: str
    source: str
    snippet: str
    confidence: str
    missing_note: str


def format_inr(amount: int) -> str:
    """Format an integer rupee amount using Indian numbering (e.g. ₹1,23,456)."""
    sign = "-" if amount < 0 else ""
    digits = str(abs(int(amount)))
    if len(digits) <= 3:
        return f"{sign}₹{digits}"
    last_three = digits[-3:]
    rest = digits[:-3]
    groups: list[str] = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    grouped = ",".join(reversed(groups))
    return f"{sign}₹{grouped},{last_three}"


SAMPLE_USER = {
    "name": "Aarav",
    "role": "Employee",
    "monthly_budget": 15000,
    "monthly_budget_formatted": format_inr(15000),
    "currency": "INR",
    "locale": "en-IN",
    "example_large_inr": format_inr(123456),
    "check_in_frequency": "Every 2 days",
    "quiet_hours": "10:00 PM – 8:00 AM",
    "optimism_multiplier": "0.62x (based on 5 items — you tend to use about 62% of planned days)",
    "discretionary_budget": 6000,
}

SAMPLE_COMMITMENTS: list[CommitmentSample] = [
    {
        "slug": "morning-roast-pass",
        "merchant": "Morning Roast Coffee Pass",
        "category": "Food & Drink",
        "amount": 1800,
        "billing_cycle": "Monthly",
        "next_due_label": "Nov 29, 2026",
        "cancel_deadline_label": "Cancel by Nov 29 (1 day left)",
        "days_to_deadline": 1,
        "source": "Manual",
        "status": "Ending soon",
        "scope_tag": "Personal",
        "promised_uses": 16,
        "actual_uses": 3,
        "utilization_pct": 19,
        "cost_per_use": 600,
        "worth_score": 0.24,
        "verdict": "Regret",
        "verdict_tone": "regret",
        "preference_weight": 2,
        "buddy_note": (
            "You planned 16 coffee pickups this month and used 3 — about ₹600 per cup. "
            "No guilt at all, life gets busy; tomorrow is your last free-cancel day."
        ),
        "recommendation": "Cancel",
        "recommendation_reason": (
            "19% utilization is below your 40% Employee threshold, and paying per coffee would "
            "have cost around ₹750 total — saving ₹1,800 next month."
        ),
        "next_steps": [
            "Open the Morning Roast app -> Account -> Coffee Pass.",
            "Tap Pause or End Renewal before 11:59 PM on Nov 29.",
            "Screenshot your confirmation number for peace of mind.",
        ],
        "tap_replies": [
            "I'll cancel it today",
            "Keep one more month",
            "Why is ₹600 high?",
        ],
    },
    {
        "slug": "ironcore-gym",
        "merchant": "IronCore Neighborhood Gym",
        "category": "Fitness",
        "amount": 2400,
        "billing_cycle": "Monthly",
        "next_due_label": "Dec 5, 2026",
        "cancel_deadline_label": "Cancel by Dec 2 (4 days left)",
        "days_to_deadline": 4,
        "source": "Gmail",
        "status": "Ending soon",
        "scope_tag": "Personal",
        "promised_uses": 12,
        "actual_uses": 4,
        "utilization_pct": 33,
        "cost_per_use": 600,
        "worth_score": 0.34,
        "verdict": "Regret",
        "verdict_tone": "regret",
        "preference_weight": 3,
        "buddy_note": (
            "You made it 4 times out of the 12 days you hoped for. That still counts, "
            "and your regret window closes in 4 days if you want to pause for December."
        ),
        "recommendation": "Pause",
        "recommendation_reason": (
            "At 33% of your planned 12 days (₹600/visit), a 1-month freeze or pay-per-visit "
            "pass frees up ₹2,400 until your routine settles."
        ),
        "next_steps": [
            "Message IronCore front desk or open Member Portal -> Freeze Plan.",
            "Request the 30-day freeze before Dec 2.",
            "Set a smaller goal of 6 days when you restart.",
        ],
        "tap_replies": [
            "I went today (+1)",
            "Freeze for December",
            "Show cheaper option",
        ],
    },
    {
        "slug": "cloudnotes-plus",
        "merchant": "CloudNotes Plus",
        "category": "Productivity",
        "amount": 499,
        "billing_cycle": "Monthly",
        "next_due_label": "Dec 5, 2026",
        "cancel_deadline_label": "Trial ends Dec 5 (7 days left)",
        "days_to_deadline": 7,
        "source": "Pasted",
        "status": "Active",
        "scope_tag": "Personal",
        "promised_uses": 15,
        "actual_uses": 12,
        "utilization_pct": 80,
        "cost_per_use": 42,
        "worth_score": 0.84,
        "verdict": "Worth it",
        "verdict_tone": "good",
        "preference_weight": 4,
        "buddy_note": (
            "Nice, you opened CloudNotes 12 times out of 15 — ₹42 a session. "
            "Feels like a steady daily tool for you."
        ),
        "recommendation": "Renew",
        "recommendation_reason": (
            "80% utilization and ₹42 per use easily pass your threshold. Keep it active if "
            "you still want it after the trial ends Dec 5."
        ),
        "next_steps": [
            "No action needed unless you want the annual discount.",
            "Double-check you aren't paying twice under another email.",
        ],
        "tap_replies": [
            "Feels worth it",
            "Check annual price",
            "Remind me Dec 4",
        ],
    },
    {
        "slug": "codeflow-pro",
        "merchant": "CodeFlow Pro Workspace",
        "category": "Learning & Tools",
        "amount": 1200,
        "billing_cycle": "Monthly",
        "next_due_label": "Dec 14, 2026",
        "cancel_deadline_label": "Renews Dec 14 (16 days left)",
        "days_to_deadline": 16,
        "source": "Gmail",
        "status": "Active",
        "scope_tag": "Business",
        "promised_uses": 20,
        "actual_uses": 19,
        "utilization_pct": 95,
        "cost_per_use": 63,
        "worth_score": 0.91,
        "verdict": "Worth it",
        "verdict_tone": "good",
        "preference_weight": 5,
        "buddy_note": (
            "You used CodeFlow 19 of your planned 20 days — ₹63 per workday. "
            "Clearly pulling its weight."
        ),
        "recommendation": "Renew",
        "recommendation_reason": "95% utilization and your highest personal rating (5/5).",
        "next_steps": [
            "Keep on monthly billing or switch to annual when ready.",
        ],
        "tap_replies": [
            "Definitely keeping",
            "Tag as personal instead",
        ],
    },
    {
        "slug": "streambox-cinema",
        "merchant": "StreamBox Cinema HD",
        "category": "Streaming",
        "amount": 649,
        "billing_cycle": "Monthly",
        "next_due_label": "Dec 19, 2026",
        "cancel_deadline_label": "Renews Dec 19 (21 days left)",
        "days_to_deadline": 21,
        "source": "Manual",
        "status": "Active",
        "scope_tag": "Personal",
        "promised_uses": 8,
        "actual_uses": 5,
        "utilization_pct": 63,
        "cost_per_use": 130,
        "worth_score": 0.62,
        "verdict": "Okay",
        "verdict_tone": "okay",
        "preference_weight": 3,
        "buddy_note": (
            "Nice — 5 cozy watch nights out of 8 (₹130 each). "
            "You mostly watch on your laptop, so a lighter plan might fit just as well."
        ),
        "recommendation": "Downgrade",
        "recommendation_reason": (
            "Moving from the ₹649 4K plan to the ₹299 single-screen plan keeps your 5 nights "
            "and saves ₹350/month."
        ),
        "next_steps": [
            "Open StreamBox -> Plan Settings -> Change Plan.",
            "Pick Standard (₹299/mo); change takes effect on Dec 19.",
        ],
        "tap_replies": [
            "Switch to ₹299 plan",
            "Keep 4K for family",
        ],
    },
]

SAMPLE_QUEUE_ITEMS: list[QueueItemSample] = [
    {
        "item_id": "q-figma",
        "merchant": "Figma Starter Seat",
        "category": "Design Tools",
        "amount": 1050,
        "billing_cycle": "Monthly",
        "due_label": "Dec 10, 2026",
        "sender_domain": "billing.example-design.test",
        "source": "Gmail (redacted snippet)",
        "snippet": "Receipt: Figma Starter plan renews Dec 10 for ₹1,050. Manage plan anytime.",
        "confidence": "High (rule match)",
        "missing_note": "",
    },
    {
        "item_id": "q-nimbus",
        "merchant": "Nimbus Cloud Backup",
        "category": "Storage",
        "amount": 199,
        "billing_cycle": "Monthly",
        "due_label": "Dec 8, 2026",
        "sender_domain": "noreply.example-cloud.test",
        "source": "Gmail (redacted snippet)",
        "snippet": "Upcoming charge ₹199 on Dec 8 for 200GB backup.",
        "confidence": "Medium",
        "missing_note": "Cancel deadline was not listed in the email.",
    },
    {
        "item_id": "q-metro",
        "merchant": "City Metro Card Top-up",
        "category": "Transit",
        "amount": 800,
        "billing_cycle": "One-time",
        "due_label": "Nov 25, 2026",
        "sender_domain": "Pasted receipt text",
        "source": "Pasted",
        "snippet": "Metro smart card reload ₹800 successful on Nov 25.",
        "confidence": "High",
        "missing_note": "",
    },
]

SAMPLE_UPCOMING_30_DAYS = [
    {"date": "Nov 29", "merchant": "Morning Roast Coffee Pass", "amount": 1800, "urgent": True},
    {"date": "Dec 5", "merchant": "IronCore Neighborhood Gym", "amount": 2400, "urgent": True},
    {"date": "Dec 5", "merchant": "CloudNotes Plus", "amount": 499, "urgent": False},
    {"date": "Dec 14", "merchant": "CodeFlow Pro Workspace", "amount": 1200, "urgent": False},
    {"date": "Dec 19", "merchant": "StreamBox Cinema HD", "amount": 649, "urgent": False},
]

SAMPLE_MEMORY_NOTES = [
    {
        "kind": "Preference",
        "text": "Prefers calm reminders every 2 days, never after 10:00 PM.",
        "source": "Onboarding",
    },
    {
        "kind": "Goal",
        "text": "Wants to check which subscriptions are actually worth the money.",
        "source": "Onboarding",
    },
    {
        "kind": "Pattern",
        "text": (
            "Used about 62% of planned sessions across 5 tracked items (still building history)."
        ),
        "source": "Computed summary",
    },
]


def get_commitment(slug: str) -> CommitmentSample | None:
    """Return an enriched sample commitment matching slug, or None."""
    for item in get_commitments():
        if item["slug"] == slug:
            return item
    return None


def get_commitments() -> list[CommitmentSample]:
    """Return sample commitments enriched with INR formatted labels."""
    enriched: list[CommitmentSample] = []
    for item in SAMPLE_COMMITMENTS:
        copy = dict(item)
        copy["amount_formatted"] = format_inr(item["amount"])
        copy["cost_per_use_formatted"] = format_inr(item["cost_per_use"])
        enriched.append(copy)  # type: ignore[arg-type]
    return enriched


def get_queue_items() -> list[QueueItemSample]:
    """Return sample review queue items enriched with INR formatted labels."""
    enriched: list[QueueItemSample] = []
    for item in SAMPLE_QUEUE_ITEMS:
        copy = dict(item)
        copy["amount_formatted"] = format_inr(item["amount"])
        enriched.append(copy)  # type: ignore[arg-type]
    return enriched


def get_upcoming_items() -> list[dict[str, object]]:
    """Return upcoming 30-day items with formatted INR amounts."""
    return [
        {
            **item,
            "amount_formatted": format_inr(int(item["amount"])),
        }
        for item in SAMPLE_UPCOMING_30_DAYS
    ]


def compute_sample_allocation(discretionary_budget: int) -> dict[str, object]:
    """Compute initial Phase 1 allocation breakdown matching the engine formula."""
    items = SAMPLE_COMMITMENTS
    raw_weights = [item["preference_weight"] * (0.5 + item["worth_score"]) for item in items]
    total_weight = sum(raw_weights) or 1.0

    allocated_items = []
    total_allocated = 0
    for idx, item in enumerate(items):
        raw_share = discretionary_budget * (raw_weights[idx] / total_weight)
        capped_share = min(int(round(raw_share)), item["amount"])
        total_allocated += capped_share
        pct_of_budget = (
            round((capped_share / discretionary_budget) * 100, 1)
            if discretionary_budget > 0
            else 0.0
        )
        allocated_items.append(
            {
                "slug": item["slug"],
                "merchant": item["merchant"],
                "category": item["category"],
                "cost": item["amount"],
                "cost_formatted": format_inr(item["amount"]),
                "worth_score": item["worth_score"],
                "preference_weight": item["preference_weight"],
                "suggested_share": capped_share,
                "suggested_formatted": format_inr(capped_share),
                "pct_of_budget": pct_of_budget,
                "seg_index": idx % 5,
                "explanation": (
                    f"Weight {item['preference_weight']}/5 and worth {item['worth_score']:.2f}"
                ),
            }
        )

    leftover = max(discretionary_budget - total_allocated, 0)
    leftover_pct = (
        round((leftover / discretionary_budget) * 100, 1) if discretionary_budget > 0 else 0.0
    )
    return {
        "discretionary_budget": discretionary_budget,
        "discretionary_formatted": format_inr(discretionary_budget),
        "items": allocated_items,
        "total_allocated": total_allocated,
        "total_allocated_formatted": format_inr(total_allocated),
        "leftover": leftover,
        "leftover_formatted": format_inr(leftover),
        "leftover_pct": leftover_pct,
    }
