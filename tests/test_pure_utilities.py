"""
Unit tests for pure-function utilities across all three agents.

These tests have zero network/browser/Convex dependencies — every function
under test is a pure transformation or simple heuristic.

Coverage:
  • agents.status_monitor: _extract_status, _extract_delay_days, _build_task_prompt
  • agents.pa_form_filler: _format_phone, _infer_gender, _build_task_prompt
"""

import pytest

import agents.status_monitor as status_monitor
import agents.pa_form_filler as pa_filler
from shared.models import PAStatusEnum
from shared.constants import COVERMYMEDS_URL


# ──────────────────────────────────────────────────────────────────────────────
# _extract_status
# ──────────────────────────────────────────────────────────────────────────────


class TestExtractStatus:
    """Comprehensive mapping tests for _extract_status."""

    def test_approved_keyword(self):
        assert status_monitor._extract_status("Request approved by payer") == PAStatusEnum.APPROVED

    def test_approval_alias(self):
        assert status_monitor._extract_status("Final approval received") == PAStatusEnum.APPROVED

    def test_denied_keyword(self):
        assert status_monitor._extract_status("Final denial received") == PAStatusEnum.DENIED

    def test_denial_alias(self):
        assert status_monitor._extract_status("Denial issued by plan") == PAStatusEnum.DENIED

    def test_more_info_needed_exact(self):
        assert (
            status_monitor._extract_status("More info needed from provider")
            == PAStatusEnum.MORE_INFO_NEEDED
        )

    def test_additional_info_alias(self):
        assert (
            status_monitor._extract_status("Additional info required")
            == PAStatusEnum.MORE_INFO_NEEDED
        )

    def test_submitted(self):
        assert status_monitor._extract_status("Submitted to plan") == PAStatusEnum.SUBMITTED

    def test_pending_fallback(self):
        assert status_monitor._extract_status("Still in review") == PAStatusEnum.PENDING

    def test_empty_string_falls_back_to_pending(self):
        assert status_monitor._extract_status("") == PAStatusEnum.PENDING

    def test_case_insensitive_approved(self):
        assert status_monitor._extract_status("APPROVED") == PAStatusEnum.APPROVED

    def test_case_insensitive_denied(self):
        assert status_monitor._extract_status("DENIED") == PAStatusEnum.DENIED

    def test_case_insensitive_more_info(self):
        assert (
            status_monitor._extract_status("MORE INFO NEEDED")
            == PAStatusEnum.MORE_INFO_NEEDED
        )

    def test_approved_takes_priority_over_denial_words(self):
        # "approval" appears before any denial language
        result = status_monitor._extract_status("Approval granted; no denial issued")
        assert result == PAStatusEnum.APPROVED

    def test_mixed_case_submitted(self):
        assert status_monitor._extract_status("Submitted To Plan") == PAStatusEnum.SUBMITTED

    def test_noise_text_returns_pending(self):
        assert status_monitor._extract_status("Under medical review") == PAStatusEnum.PENDING

    def test_multiline_summary_approved(self):
        summary = (
            "Status: Approved\n"
            "Determination date: 2026-04-01\n"
            "Duration: 12 months"
        )
        assert status_monitor._extract_status(summary) == PAStatusEnum.APPROVED


# ──────────────────────────────────────────────────────────────────────────────
# _extract_delay_days
# ──────────────────────────────────────────────────────────────────────────────


class TestExtractDelayDays:
    def test_single_digit(self):
        assert status_monitor._extract_delay_days("Pending for 6 days") == 6

    def test_two_digit(self):
        assert status_monitor._extract_delay_days("Awaiting decision in 14 days") == 14

    def test_one_day(self):
        assert status_monitor._extract_delay_days("1 day remaining") == 1

    def test_no_number(self):
        assert status_monitor._extract_delay_days("No delay info") is None

    def test_empty_string(self):
        assert status_monitor._extract_delay_days("") is None

    def test_day_without_number(self):
        assert status_monitor._extract_delay_days("pending this day") is None

    def test_case_insensitive_day(self):
        assert status_monitor._extract_delay_days("delayed 3 DAY(s)") == 3


# ──────────────────────────────────────────────────────────────────────────────
# status_monitor._build_task_prompt
# ──────────────────────────────────────────────────────────────────────────────


class TestStatusMonitorBuildTaskPrompt:
    def setup_method(self):
        self.prompt = status_monitor._build_task_prompt("MRN-00421", "Jane Doe")

    def test_contains_mrn(self):
        assert "MRN-00421" in self.prompt

    def test_contains_patient_name(self):
        assert "Jane Doe" in self.prompt

    def test_contains_covermymeds_url(self):
        assert COVERMYMEDS_URL in self.prompt

    def test_references_username_placeholder(self):
        assert "cmm_username" in self.prompt

    def test_references_password_placeholder(self):
        assert "cmm_password" in self.prompt

    def test_mentions_status_fields(self):
        lower = self.prompt.lower()
        assert any(word in lower for word in ("status", "approved", "denied", "pending"))

    def test_different_mrn_appears_in_prompt(self):
        prompt = status_monitor._build_task_prompt("MRN-99999", "Bob Smith")
        assert "MRN-99999" in prompt
        assert "Bob Smith" in prompt
        assert "MRN-00421" not in prompt

    def test_returns_string(self):
        assert isinstance(self.prompt, str)
        assert len(self.prompt) > 50


# ──────────────────────────────────────────────────────────────────────────────
# _format_phone
# ──────────────────────────────────────────────────────────────────────────────


class TestFormatPhone:
    def test_ten_digit_raw(self):
        assert pa_filler._format_phone("1234567890") == "123-456-7890"

    def test_already_formatted(self):
        assert pa_filler._format_phone("123-456-7890") == "123-456-7890"

    def test_seven_digit_prefixes_555(self):
        assert pa_filler._format_phone("5550100") == "555-555-0100"

    def test_seven_digit_with_dash_prefixes_555(self):
        assert pa_filler._format_phone("555-0100") == "555-555-0100"

    def test_dots_separators(self):
        assert pa_filler._format_phone("123.456.7890") == "123-456-7890"

    def test_parens_format(self):
        assert pa_filler._format_phone("(123) 456-7890") == "123-456-7890"

    def test_spaces_separators(self):
        assert pa_filler._format_phone("123 456 7890") == "123-456-7890"

    def test_unformattable_returned_as_is(self):
        # Very short — can't normalise; return original.
        raw = "123"
        assert pa_filler._format_phone(raw) == raw

    def test_eleven_digit_with_leading_1(self):
        # 11-digit number is neither 7 nor 10, so returned as-is.
        raw = "12345678901"
        assert pa_filler._format_phone(raw) == raw


# ──────────────────────────────────────────────────────────────────────────────
# _infer_gender
# ──────────────────────────────────────────────────────────────────────────────


class TestInferGender:
    def test_female_jane(self):
        assert pa_filler._infer_gender("Jane") == "Female"

    def test_female_sarah(self):
        assert pa_filler._infer_gender("Sarah") == "Female"

    def test_female_lisa(self):
        assert pa_filler._infer_gender("Lisa") == "Female"

    def test_female_emily(self):
        assert pa_filler._infer_gender("Emily") == "Female"

    def test_male_david(self):
        assert pa_filler._infer_gender("David") == "Male"

    def test_male_michael(self):
        assert pa_filler._infer_gender("Michael") == "Male"

    def test_male_john(self):
        assert pa_filler._infer_gender("John") == "Male"

    def test_unknown_defaults_to_female(self):
        assert pa_filler._infer_gender("Unknown") == "Female"

    def test_case_insensitive_female(self):
        assert pa_filler._infer_gender("JANE") == "Female"

    def test_case_insensitive_male(self):
        assert pa_filler._infer_gender("DAVID") == "Male"

    def test_lowercase_female(self):
        assert pa_filler._infer_gender("emma") == "Female"

    def test_lowercase_male(self):
        assert pa_filler._infer_gender("mark") == "Male"


# ──────────────────────────────────────────────────────────────────────────────
# pa_filler._build_task_prompt — output validation
# ──────────────────────────────────────────────────────────────────────────────


MRN_00421_CHART = {
    "patient": {
        "name": "Alex Morgan",
        "first_name": "Alex",
        "last_name": "Morgan",
        "dob": "1985-03-15",
        "mrn": "MRN-00421",
    },
    "insurance": {
        "payer": "Aetna",
        "member_id": "W123456789",
        "bin": "004336",
        "pcn": "ADV",
        "rx_group": "RX1234",
        "plan_name": "Aetna Choice POS II",
    },
    "diagnosis": {"icd10": "M06.9", "description": "Rheumatoid arthritis, unspecified"},
    "medication": {"name": "Humira", "ndc": "00074-4339-02", "dose": "40mg", "frequency": "Every 2 weeks"},
    "procedure": None,
    "prior_therapies": ["Methotrexate 15mg weekly x12 weeks"],
    "labs": {"ESR": "42 mm/hr", "CRP": "3.2 mg/dL"},
    "imaging": {"xray_hands": "erosive changes bilateral MCPs"},
    "provider": {
        "name": "Dr. Sarah Smith",
        "npi": "1234567890",
        "practice": "Metro Health Rheumatology",
        "phone": "555-0100",
        "fax": "555-0101",
    },
}

PRESCRIBER_EMAIL = "prescriber@example.com"


class TestPAFillerBuildTaskPrompt:
    def setup_method(self):
        self.prompt = pa_filler._build_task_prompt(
            "MRN-00421",
            MRN_00421_CHART,
            prescriber_email=PRESCRIBER_EMAIL,
        )

    def test_returns_nonempty_string(self):
        assert isinstance(self.prompt, str) and len(self.prompt) > 100

    def test_contains_medication_name(self):
        assert "Humira" in self.prompt

    def test_contains_diagnosis_code(self):
        assert "M06.9" in self.prompt

    def test_contains_provider_npi(self):
        assert "1234567890" in self.prompt

    def test_contains_bin(self):
        assert "004336" in self.prompt

    def test_contains_pcn(self):
        assert "ADV" in self.prompt

    def test_contains_rx_group(self):
        assert "RX1234" in self.prompt

    def test_dob_reformatted_to_mmddyyyy(self):
        # 1985-03-15 → 03/15/1985
        assert "03/15/1985" in self.prompt

    def test_provider_phone_formatted(self):
        # raw "555-0100" (7 digits) → "555-555-0100"
        assert "555-555-0100" in self.prompt

    def test_mentions_covermymeds(self):
        assert "CoverMyMeds" in self.prompt or "covermymeds" in self.prompt.lower()

    def test_patient_first_name_present(self):
        assert "Alex" in self.prompt

    def test_patient_last_name_present(self):
        assert "Morgan" in self.prompt

    def test_provider_first_name_parsed(self):
        # "Dr. Sarah Smith" → first="Sarah", last="Smith"
        assert "Sarah" in self.prompt

    def test_provider_last_name_parsed(self):
        assert "Smith" in self.prompt

    def test_contains_prescriber_email(self):
        assert PRESCRIBER_EMAIL in self.prompt

    def test_does_not_contain_committed_personal_email(self):
        assert "abhi.pasam@gmail.com" not in self.prompt

    def test_with_extracted_overrides_chart_fields(self):
        extracted = {
            "patient": {"first_name": "Alexandra", "last_name": "Morgan"},
            "insurance": {"bin": "999999"},
            "diagnosis": {},
            "medication": {},
            "provider": {},
        }
        prompt = pa_filler._build_task_prompt(
            "MRN-00421",
            MRN_00421_CHART,
            prescriber_email=PRESCRIBER_EMAIL,
            extracted=extracted,
        )
        assert "Alexandra" in prompt
        assert "999999" in prompt

    def test_missing_fields_listed_when_extraction_provided(self):
        extracted = {
            "patient": {},
            "insurance": {},
            "diagnosis": {},
            "medication": {},
            "provider": {},
            "missing_fields": ["patient.address", "provider.fax"],
        }
        prompt = pa_filler._build_task_prompt(
            "MRN-00421",
            MRN_00421_CHART,
            prescriber_email=PRESCRIBER_EMAIL,
            extracted=extracted,
        )
        assert "patient.address" in prompt
        assert "provider.fax" in prompt

    def test_no_extracted_says_none_for_missing(self):
        prompt = pa_filler._build_task_prompt(
            "MRN-00421",
            MRN_00421_CHART,
            prescriber_email=PRESCRIBER_EMAIL,
            extracted=None,
        )
        assert "none" in prompt.lower()

    def test_policy_fixture_wired_into_prompt_for_aetna_humira(self):
        assert "POLICY CONTEXT (HPSE flat extraction" in self.prompt
        assert "aetna_humira.txt" in self.prompt
        assert "Structured JSON" in self.prompt
