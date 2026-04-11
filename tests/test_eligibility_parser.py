"""
Unit tests for tools.eligibility_parser — the Stedi response parser.

Coverage:
  • Coverage status detection (active/inactive/eligible/covered)
  • PA requirement detection (multiple phrase variants)
  • Copay/deductible/out-of-pocket extraction via regex
  • Payer name detection from known list
  • Edge cases: empty text, no matches, multiple values
"""

import pytest

from tools.eligibility_parser import parse_stedi_response
from shared.models import Portal


class TestCoverageStatus:
    def test_active_coverage(self):
        result = parse_stedi_response("MRN-001", "Coverage Status: Active. Plan: Aetna Choice POS II.")
        assert result.coverage_active is True

    def test_inactive_coverage(self):
        result = parse_stedi_response("MRN-001", "Coverage Status: Inactive. Plan terminated.")
        assert result.coverage_active is False

    def test_eligible_implies_active(self):
        result = parse_stedi_response("MRN-001", "Patient is eligible for benefits under UHC plan.")
        assert result.coverage_active is True

    def test_covered_implies_active(self):
        result = parse_stedi_response("MRN-001", "Patient is covered under this plan.")
        assert result.coverage_active is True

    def test_no_status_keywords_defaults_to_inactive(self):
        result = parse_stedi_response("MRN-001", "No information available.")
        assert result.coverage_active is False

    def test_inactive_overrides_active_keyword(self):
        result = parse_stedi_response("MRN-001", "Coverage was active but is now inactive.")
        assert result.coverage_active is False


class TestPARequired:
    def test_prior_authorization_required(self):
        result = parse_stedi_response("MRN-001", "Prior authorization is required for this medication.")
        assert result.pa_required is True

    def test_prior_auth_shorthand(self):
        result = parse_stedi_response("MRN-001", "Prior auth needed before dispensing.")
        assert result.pa_required is True

    def test_pa_required_phrase(self):
        result = parse_stedi_response("MRN-001", "PA required for specialty drugs.")
        assert result.pa_required is True

    def test_requires_authorization(self):
        result = parse_stedi_response("MRN-001", "Drug requires authorization from Aetna.")
        assert result.pa_required is True

    def test_no_pa_required(self):
        result = parse_stedi_response("MRN-001", "Coverage active. No restrictions.")
        assert result.pa_required is False

    def test_pa_required_reason_extracted(self):
        result = parse_stedi_response(
            "MRN-001",
            "Coverage: active. Prior authorization required for specialty biologics."
        )
        assert result.pa_required is True
        assert result.pa_required_reason is not None
        assert "prior authorization" in result.pa_required_reason.lower()


class TestFinancialExtraction:
    def test_copay_extracted(self):
        result = parse_stedi_response("MRN-001", "Copay: $30 per visit. Deductible: $500.")
        assert result.copay is not None
        assert "$30" in result.copay

    def test_deductible_extracted(self):
        result = parse_stedi_response("MRN-001", "Deductible: $1,500 remaining.")
        assert result.deductible is not None
        assert "$1,500" in result.deductible

    def test_out_of_pocket_max(self):
        result = parse_stedi_response("MRN-001", "Out-of-pocket maximum: $6,000.")
        assert result.out_of_pocket_max is not None
        assert "$6,000" in result.out_of_pocket_max

    def test_out_of_pocket_max_alternate_format(self):
        result = parse_stedi_response("MRN-001", "Out of pocket max: $8,000 individual.")
        assert result.out_of_pocket_max is not None

    def test_no_financial_data(self):
        result = parse_stedi_response("MRN-001", "Coverage active. No cost sharing info.")
        assert result.copay is None
        assert result.deductible is None
        assert result.out_of_pocket_max is None


class TestPayerDetection:
    def test_aetna_detected(self):
        result = parse_stedi_response("MRN-001", "Payer: Aetna. Coverage active.")
        assert result.payer == "Aetna"

    def test_cigna_detected(self):
        result = parse_stedi_response("MRN-001", "Plan through Cigna PPO.")
        assert result.payer == "Cigna"

    def test_uhc_detected(self):
        result = parse_stedi_response("MRN-001", "UnitedHealthcare plan active.")
        assert result.payer == "UnitedHealthcare"

    def test_unknown_payer(self):
        result = parse_stedi_response("MRN-001", "Coverage active.")
        assert result.payer == "Unknown"


class TestMetadata:
    def test_mrn_passed_through(self):
        result = parse_stedi_response("MRN-TEST", "Coverage active with Aetna.")
        assert result.mrn == "MRN-TEST"

    def test_portal_is_stedi(self):
        result = parse_stedi_response("MRN-001", "Coverage active.")
        assert result.portal == Portal.STEDI

    def test_raw_response_stored(self):
        raw = "Full eligibility response text goes here."
        result = parse_stedi_response("MRN-001", raw)
        assert result.raw_response == raw

    def test_checked_at_is_set(self):
        result = parse_stedi_response("MRN-001", "Coverage active.")
        assert result.checked_at is not None
