"""Parse Stedi eligibility check plain-text summaries into EligibilityResult."""

import re
from datetime import datetime, UTC

from shared.models import EligibilityResult, Portal


def parse_stedi_response(mrn: str, raw_summary: str) -> EligibilityResult:
    """Convert a Stedi plain-text eligibility summary into an EligibilityResult.

    This is a heuristic parser for demo purposes. Real production code would
    parse structured 270/271 EDI or JSON responses from the Stedi API.
    """
    lower = raw_summary.lower()

    # Coverage status
    coverage_active = "inactive" not in lower and (
        "active" in lower or "eligible" in lower or "covered" in lower
    )

    # PA required
    pa_required = any(
        phrase in lower
        for phrase in (
            "prior authorization",
            "prior auth",
            "pa required",
            "requires authorization",
            "requires prior",
        )
    )
    pa_required_reason: str | None = None
    if pa_required:
        for phrase in ("prior authorization", "prior auth"):
            idx = lower.find(phrase)
            if idx != -1:
                snippet = raw_summary[max(0, idx - 5) : idx + 80].strip()
                pa_required_reason = snippet
                break

    # Copay extraction
    copay: str | None = None
    copay_match = re.search(r"copay[:\s]*(\$[\d,.]+(?:\s+\w+)*)", raw_summary, re.IGNORECASE)
    if copay_match:
        copay = copay_match.group(1).strip().rstrip(".")

    # Deductible extraction
    deductible: str | None = None
    ded_match = re.search(r"deductible[:\s]*(\$[\d,.]+(?:\s+\w+)*)", raw_summary, re.IGNORECASE)
    if ded_match:
        deductible = ded_match.group(1).strip().rstrip(".")

    # Out-of-pocket extraction
    oop: str | None = None
    oop_match = re.search(
        r"out[- ]of[- ]pocket(?:\s+max(?:imum)?)?[:\s]*(\$[\d,.]+(?:\s+\w+)*)",
        raw_summary,
        re.IGNORECASE,
    )
    if oop_match:
        oop = oop_match.group(1).strip().rstrip(".")

    # Payer: default to "Unknown" if not inferable from summary
    payer = "Unknown"
    for known in ("Aetna", "UnitedHealthcare", "Cigna", "Humana", "BCBS", "BlueCross"):
        if known.lower() in lower:
            payer = known
            break

    return EligibilityResult(
        mrn=mrn,
        portal=Portal.STEDI,
        payer=payer,
        coverage_active=coverage_active,
        copay=copay,
        deductible=deductible,
        out_of_pocket_max=oop,
        pa_required=pa_required,
        pa_required_reason=pa_required_reason,
        raw_response=raw_summary,
        checked_at=datetime.now(UTC),
    )
