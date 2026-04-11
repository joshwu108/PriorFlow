"""PHI redaction utility for sanitizing strings before external transmission.

Used to strip Protected Health Information from Laminar trace previews
and any other data sent to third-party observability infrastructure.

Two-layer sanitization per masterplan §11:
  1. Regex-based pattern matching for high-confidence PHI tokens (SSNs,
     phone numbers, dates, NPI numbers, email addresses, labeled MRNs).
  2. Demographics-aware scan replacing any token found in the current
     workflow's patient demographics with [REDACTED].
"""

import re
from typing import Any

REDACTED = "[REDACTED]"

# ──────────────────────────────────────────────────────────────────────────────
# Layer 1: Regex patterns for structured PHI tokens
# ──────────���─────────────────────────────────────��─────────────────────────────

# SSN with dashes: 123-45-6789
_SSN_DASH = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
# SSN without dashes: 9 consecutive digits that aren't part of a longer number
_SSN_NODASH = re.compile(r"(?<!\d)\d{9}(?!\d)")

# US phone: (555) 867-5309 or 555-867-5309
_PHONE_PARENS = re.compile(r"\(\d{3}\)\s*\d{3}-\d{4}")
_PHONE_DASHED = re.compile(r"\b\d{3}-\d{3}-\d{4}\b")

# Email addresses
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)

# NPI: exactly 10 digits preceded by "NPI" label
_NPI = re.compile(r"(?:NPI[:\s]*)\d{10}\b", re.IGNORECASE)
# Standalone 10-digit number (fallback NPI detection)
_TEN_DIGITS = re.compile(r"(?<!\d)\d{10}(?!\d)")

# MRNs / medical record numbers with explicit labels
_MRN_LABELED = re.compile(
    r"\b(?:MRN|Medical Record Number)[:#\s-]*[A-Z0-9][A-Z0-9-]*\b",
    re.IGNORECASE,
)

# Dates: MM/DD/YYYY or M/D/YYYY
_DATE_SLASH = re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b")
# Dates: YYYY-MM-DD (ISO-8601)
_DATE_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

_REGEX_PATTERNS = [
    _SSN_DASH,
    _SSN_NODASH,
    _PHONE_PARENS,
    _PHONE_DASHED,
    _EMAIL,
    _NPI,
    _TEN_DIGITS,
    _MRN_LABELED,
    _DATE_SLASH,
    _DATE_ISO,
]


# ──────────────────────────────────────────────────────────────────────────────
# Layer 2: Demographics-aware token replacement
# ──────────────��───────────────────────────────────────────────────────────────


def _dob_variants(dob_iso: str) -> list[str]:
    """Generate common date format variants from an ISO-8601 DOB string."""
    variants = [dob_iso]
    parts = dob_iso.split("-")
    if len(parts) == 3:
        yyyy, mm, dd = parts
        # MM/DD/YYYY
        variants.append(f"{mm}/{dd}/{yyyy}")
        # M/D/YYYY (no leading zeros)
        variants.append(f"{int(mm)}/{int(dd)}/{yyyy}")
    return variants


def _collect_demographic_tokens(demographics: dict[str, Any]) -> list[str]:
    """Extract all non-empty string tokens from the demographics dict."""
    tokens: list[str] = []

    for key in ("name", "first_name", "last_name", "mrn", "member_id", "group_number"):
        val = demographics.get(key)
        if val and isinstance(val, str) and val.strip():
            tokens.append(val.strip())

    dob = demographics.get("dob")
    if dob and isinstance(dob, str) and dob.strip():
        tokens.extend(_dob_variants(dob.strip()))

    return tokens


# ──────────────────────────────────────────────────────────────────────────────
# Public API
# ───────────────────────────────────────────────────────��──────────────────────


def phi_redact(text: str, demographics: dict[str, Any] | None = None) -> str:
    """Remove PHI from *text* using regex patterns and demographic tokens.

    Args:
        text: The string to sanitize.
        demographics: Optional dict with keys like ``name``, ``first_name``,
            ``last_name``, ``dob``, ``member_id``, ``group_number``.

    Returns:
        A copy of *text* with all detected PHI replaced by ``[REDACTED]``.
    """
    if not text:
        return text

    result = text

    # Layer 2 first: replace known demographic tokens (longer matches first
    # to avoid partial replacements).
    if demographics:
        tokens = _collect_demographic_tokens(demographics)
        # Sort longest-first so "Maria Santos" is replaced before "Maria"
        tokens.sort(key=len, reverse=True)
        for token in tokens:
            if token:
                pattern = re.compile(re.escape(token), re.IGNORECASE)
                result = pattern.sub(REDACTED, result)

    # Layer 1: regex patterns for structured PHI
    for pattern in _REGEX_PATTERNS:
        result = pattern.sub(REDACTED, result)

    return result
