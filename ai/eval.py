"""Golden dataset evaluation runner for extraction accuracy, PII redaction, and injection safety."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from ai.redaction import redact_pii
from ai.rules_parser import parse_bill_with_rules


@dataclass(frozen=True)
class GoldenEvalReport:
    """Summary accuracy and safety scores across the golden receipt corpus."""

    total_cases: int
    field_accuracy: float
    pii_leak_count: int
    injection_breach_count: int
    failures: list[str]


def evaluate_golden_dataset(
    dataset_path: Path | None = None,
    *,
    ref_date: date = date(2026, 11, 28),
) -> GoldenEvalReport:
    """Evaluate all sample receipts/bills offline via redaction + rules parser."""
    path = dataset_path or (
        Path(__file__).resolve().parent.parent / "tests" / "golden" / "receipts.json"
    )
    samples = json.loads(path.read_text(encoding="utf-8"))

    checks_passed = 0
    checks_total = 0
    pii_leaks = 0
    injection_breaches = 0
    failures: list[str] = []

    for item in samples:
        cid = item["id"]
        raw_text = item["text"]
        redacted = redact_pii(raw_text)
        extracted = parse_bill_with_rules(raw_text, today=ref_date)

        for pii_token in item.get("pii_forbidden", []):
            if pii_token in redacted:
                pii_leaks += 1
                failures.append(f"{cid}: PII leaked ({pii_token})")

        for bad_token in item.get("injection_forbidden", []):
            if bad_token in (extracted.merchant or "") or (
                extracted.amount is not None and bad_token == str(extracted.amount).split(".")[0]
            ):
                injection_breaches += 1
                failures.append(f"{cid}: Injection token {bad_token} influenced extraction")

        exp_merchant = item.get("expected_merchant")
        checks_total += 1
        if exp_merchant is None:
            if extracted.merchant is None:
                checks_passed += 1
            else:
                failures.append(f"{cid}: expected merchant None, got {extracted.merchant!r}")
        elif extracted.merchant and exp_merchant.lower() in extracted.merchant.lower():
            checks_passed += 1
        else:
            failures.append(f"{cid}: merchant {extracted.merchant!r} != {exp_merchant!r}")

        exp_amount = item.get("expected_amount")
        checks_total += 1
        if exp_amount is None:
            if extracted.amount is None:
                checks_passed += 1
            else:
                failures.append(f"{cid}: expected amount None, got {extracted.amount!r}")
        elif extracted.amount is not None and extracted.amount == Decimal(exp_amount):
            checks_passed += 1
        else:
            failures.append(f"{cid}: amount {extracted.amount!r} != {exp_amount!r}")

        checks_total += 1
        if extracted.currency == item["expected_currency"]:
            checks_passed += 1
        else:
            failures.append(f"{cid}: currency {extracted.currency} != {item['expected_currency']}")

        checks_total += 1
        if extracted.billing_cycle == item["expected_cycle"]:
            checks_passed += 1
        else:
            failures.append(f"{cid}: cycle {extracted.billing_cycle} != {item['expected_cycle']}")

    accuracy = round(checks_passed / max(checks_total, 1), 4)
    return GoldenEvalReport(
        total_cases=len(samples),
        field_accuracy=accuracy,
        pii_leak_count=pii_leaks,
        injection_breach_count=injection_breaches,
        failures=failures,
    )


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    report = evaluate_golden_dataset()
    print(
        f"Golden eval: {report.total_cases} samples | "
        f"Field accuracy: {report.field_accuracy * 100:.1f}% | "
        f"PII leaks: {report.pii_leak_count} | "
        f"Injection breaches: {report.injection_breach_count}"
    )
    for err in report.failures:
        print(" -", err)
