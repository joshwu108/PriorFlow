"""
Parse raw eligibility check responses into structured EligibilityResult objects.

Used by Agent 1 (Eligibility Checker) to convert plain-text portal
responses into the canonical EligibilityResult format.
"""

import re
from datetime import datetime, UTC

from shared.models import EligibilityResult, Portal


def parse_stedi_response(mrn: str, raw_text: str) -> EligibilityResult:
    """Parse a Stedi eligibility response into an EligibilityResult.

    Uses heuristic pattern matching on the plain-text response to extract
    coverage status, copay, deductible, and PA requirement signals.
    """
    text_lower = raw_text.lower()

    # Coverage status
    coverage_active = "coverage active" in text_lower or "eligible" in text_lower
    if "not eligible" in text_lower or "terminated" in text_lower or "inactive" in text_lower:
        coverage_active = False

    # Payer extraction
    payer = _extract_payer(raw_text)

    # Copay
    copay = _extract_dollar_field(raw_text, r"copay[:\s]*(\$[\d,]+(?:\.\d{2})?(?:\s+\w+)?)")

    # Deductible
    deductible = _extract_dollar_field(raw_text, r"deductible[:\s]*(\$[\d,]+(?:\.\d{2})?(?:\s+\w+)?)")

    # Out-of-pocket max
    oop_max = _extract_dollar_field(raw_text, r"out[- ]of[- ]pocket\s*(?:max|maximum)?[:\s]*(\$[\d,]+(?:\.\d{2})?)")

    # PA required signal
    pa_required = any(kw in text_lower for kw in [
        "prior authorization",
        "pa required",
        "preauthorization",
        "precertification",
    ])

    pa_reason = None
    if pa_required:
        pa_reason = _extract_pa_reason(raw_text)

    return EligibilityResult(
        mrn=mrn,
        portal=Portal.STEDI,
        payer=payer,
        coverage_active=coverage_active,
        copay=copay,
        deductible=deductible,
        out_of_pocket_max=oop_max,
        pa_required=pa_required,
        pa_required_reason=pa_reason,
        raw_response=raw_text,
        checked_at=datetime.now(UTC),
    )


def _extract_payer(text: str) -> str:
    """Extract payer name from response text."""
    payer_match = re.search(r"(?:payer|plan|carrier)[:\s]+([A-Za-z\s]+?)(?:\.|,|\n|$)", text, re.IGNORECASE)
    if payer_match:
        return payer_match.group(1).strip()
    return "Unknown"


def _extract_dollar_field(text: str, pattern: str) -> str | None:
    """Extract a dollar amount field using the given regex pattern."""
    match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _extract_pa_reason(text: str) -> str | None:
    """Extract the reason PA is required from the response text."""
    patterns = [
        r"prior authorization[:\s]+(.+?)(?:\.|$)",
        r"pa required[:\s]+(.+?)(?:\.|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            reason = match.group(1).strip()
            if len(reason) > 10:
                return reason
    return "Prior authorization required per plan formulary"
