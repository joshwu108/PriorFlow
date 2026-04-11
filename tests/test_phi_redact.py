"""
Unit tests for phi_redact() — the PHI redaction utility.

Per masterplan §10 Level 1 testing strategy:
  Assertions that fixture patient names, DOBs, member IDs, and SSN patterns
  are fully redacted from output strings. Written first (TDD) before the
  function is used anywhere.

Coverage:
  • Patient names (first, last, full)
  • DOBs in MM/DD/YYYY and ISO-8601 formats
  • Member IDs (pattern: alphanumeric with hyphens)
  • MRNs / medical record numbers
  • Email addresses
  • SSN patterns (XXX-XX-XXXX)
  • NPI numbers (10-digit)
  • Phone numbers (XXX-XXX-XXXX, (XXX) XXX-XXXX)
  • Preserves non-PHI text
  • Handles empty/None demographics gracefully
"""

import pytest

from tools.phi_redact import phi_redact


# ──────────────────────────────────────────────────────────────────────────────
# Fixture demographics used across tests (matches Maria vignette from masterplan)
# ───────────��──────────────────────────���───────────────────────────────────────

MARIA_DEMOGRAPHICS = {
    "name": "Maria Santos",
    "first_name": "Maria",
    "last_name": "Santos",
    "dob": "1972-05-14",
    "mrn": "MRN-00421",
    "member_id": "UHC-9928374",
    "group_number": "GRP-44210",
}

JANE_DEMOGRAPHICS = {
    "name": "Jane Doe",
    "first_name": "Jane",
    "last_name": "Doe",
    "dob": "1985-03-15",
    "mrn": "MRN-00522",
    "member_id": "W123456789",
    "group_number": "RX1234",
}


# ──────────────────────��───────────────────────────────────────────────────────
# Patient name redaction
# ──────────────────────────────────────────────────────────────────────────────


class TestNameRedaction:
    def test_full_name_redacted(self):
        text = "Patient Maria Santos was prescribed Humira."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "Maria" not in result
        assert "Santos" not in result

    def test_first_name_only_redacted(self):
        text = "Maria's oncologist recommended treatment."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "Maria" not in result

    def test_last_name_only_redacted(self):
        text = "Santos presented with chronic symptoms."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "Santos" not in result

    def test_name_case_insensitive(self):
        text = "MARIA SANTOS was seen today. maria santos confirmed."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "MARIA" not in result
        assert "maria" not in result
        assert "SANTOS" not in result
        assert "santos" not in result

    def test_redacted_placeholder_present(self):
        text = "Patient Maria Santos was prescribed Humira."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "[REDACTED]" in result

    def test_non_phi_text_preserved(self):
        text = "Patient Maria Santos was prescribed Humira 40mg for RA."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "Humira" in result
        assert "40mg" in result
        assert "RA" in result


# ─���───────────────────────────��────────────────────────────────────────────────
# DOB redaction (ISO-8601 and MM/DD/YYYY formats)
# ──────────────────────��────────────────────────────────���──────────────────────


class TestDOBRedaction:
    def test_iso_format_dob_redacted(self):
        text = "DOB: 1972-05-14. Coverage active."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "1972-05-14" not in result

    def test_mmddyyyy_format_dob_redacted(self):
        text = "Date of Birth: 05/14/1972. Plan: UHC."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "05/14/1972" not in result

    def test_mdyyyy_slash_format_redacted(self):
        text = "DOB: 5/14/1972."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "5/14/1972" not in result

    def test_dob_with_different_patient(self):
        text = "DOB: 1985-03-15 and 03/15/1985"
        result = phi_redact(text, JANE_DEMOGRAPHICS)
        assert "1985-03-15" not in result
        assert "03/15/1985" not in result


# ─────��──────────────────────��─────────────────────────────────────────────────
# Member ID redaction
# ──────────────────────────��───────────────────────────────────────────────────


class TestMemberIDRedaction:
    def test_member_id_redacted(self):
        text = "Member ID: UHC-9928374. Copay: $30."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "UHC-9928374" not in result

    def test_group_number_redacted(self):
        text = "Group: GRP-44210. Plan active."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "GRP-44210" not in result

    def test_alphanumeric_member_id(self):
        text = "Member W123456789 is eligible."
        result = phi_redact(text, JANE_DEMOGRAPHICS)
        assert "W123456789" not in result


class TestMRNRedaction:
    def test_mrn_token_redacted(self):
        text = "Patient MRN-00421 is ready for review."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "MRN-00421" not in result

    def test_labeled_mrn_redacted_without_demographics(self):
        text = "MRN: MRN-00421. Coverage active."
        result = phi_redact(text, {})
        assert "MRN-00421" not in result


class TestEmailRedaction:
    def test_email_redacted(self):
        text = "Send email to prescriber@example.com for signature."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "prescriber@example.com" not in result

    def test_mixed_case_email_redacted(self):
        text = "Contact PRESCRIBER@EXAMPLE.COM for confirmation."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "PRESCRIBER@EXAMPLE.COM" not in result


# ───────────────────────────────────────────────────────────────���──────────────
# SSN pattern redaction (regex-based, not demographics-dependent)
# ────────────────────────────────────────────────���─────────────────────────────


class TestSSNRedaction:
    def test_ssn_pattern_redacted(self):
        text = "SSN: 123-45-6789. Coverage active."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "123-45-6789" not in result

    def test_ssn_no_dashes_redacted(self):
        text = "SSN: 123456789. Coverage active."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "123456789" not in result

    def test_multiple_ssns_redacted(self):
        text = "Primary: 111-22-3333, Spouse: 444-55-6666"
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "111-22-3333" not in result
        assert "444-55-6666" not in result


# ───────────────────────────────────────────────────────────────────��──────────
# NPI number redaction (regex-based)
# ──────────────────────────────────────────────────────────────────────────────


class TestNPIRedaction:
    def test_npi_10_digit_redacted(self):
        text = "Provider NPI: 1234567890. Fax sent."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "1234567890" not in result

    def test_npi_with_label_redacted(self):
        text = "NPI 9876543210 is on file."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "9876543210" not in result


# ───���───────────────────────────────────────────────────��──────────────────────
# Phone number redaction (regex-based)
# ──────────��─────────────────────────────��─────────────────────────────────────


class TestPhoneRedaction:
    def test_dashed_phone_redacted(self):
        text = "Call 555-867-5309 for questions."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "555-867-5309" not in result

    def test_parens_phone_redacted(self):
        text = "Phone: (555) 867-5309."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "(555) 867-5309" not in result


# ──────��───────────────────────────────────────────────────────────────────────
# Edge cases
# ──────────────────────────��───────────────────────────────────────────────────


class TestEdgeCases:
    def test_empty_string_returns_empty(self):
        assert phi_redact("", MARIA_DEMOGRAPHICS) == ""

    def test_no_phi_in_text_unchanged(self):
        text = "The PA was submitted to CoverMyMeds portal."
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert result == text

    def test_empty_demographics(self):
        text = "SSN: 123-45-6789. Phone: 555-867-5309."
        result = phi_redact(text, {})
        # Regex patterns should still fire even without demographics
        assert "123-45-6789" not in result
        assert "555-867-5309" not in result

    def test_none_demographics_fields_handled(self):
        demographics = {
            "name": None,
            "first_name": None,
            "last_name": None,
            "dob": None,
            "member_id": None,
        }
        text = "SSN: 123-45-6789."
        result = phi_redact(text, demographics)
        assert "123-45-6789" not in result

    def test_multiple_phi_types_in_one_string(self):
        text = (
            "Patient Maria Santos (MRN: MRN-00421, DOB: 1972-05-14, "
            "Member: UHC-9928374, Email: prescriber@example.com) "
            "SSN: 111-22-3333, Phone: 555-867-5309"
        )
        result = phi_redact(text, MARIA_DEMOGRAPHICS)
        assert "Maria" not in result
        assert "Santos" not in result
        assert "MRN-00421" not in result
        assert "1972-05-14" not in result
        assert "UHC-9928374" not in result
        assert "prescriber@example.com" not in result
        assert "111-22-3333" not in result
        assert "555-867-5309" not in result

    def test_laminar_preview_scenario(self):
        """Simulate the Laminar input_preview/output_preview scenario from masterplan §11."""
        input_preview = (
            "Generate clinical justification for Maria Santos "
            "(MRN: MRN-00421, DOB: 05/14/1972, Member ID: UHC-9928374). "
            "Notify prescriber@example.com. Diagnosis: M06.9 Rheumatoid arthritis."
        )
        result = phi_redact(input_preview, MARIA_DEMOGRAPHICS)
        assert "Maria" not in result
        assert "Santos" not in result
        assert "MRN-00421" not in result
        assert "UHC-9928374" not in result
        assert "05/14/1972" not in result
        assert "prescriber@example.com" not in result
        # Medical content should be preserved
        assert "M06.9" in result
        assert "Rheumatoid arthritis" in result
