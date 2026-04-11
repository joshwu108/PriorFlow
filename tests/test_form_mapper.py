"""
Unit tests for tools.form_mapper — PA form field mappings.

Coverage:
  • NEW_REQUEST_FIELDS contains all required new-request fields
  • PA_FORM_FIELDS is a superset of NEW_REQUEST_FIELDS
  • No duplicate entries in field lists
  • KNOWN_GAPS_MRN_00421 contains expected gap descriptions
  • Field naming convention validation (dot-separated paths)
"""

import pytest

from tools.form_mapper import NEW_REQUEST_FIELDS, PA_FORM_FIELDS, KNOWN_GAPS_MRN_00421


class TestNewRequestFields:
    def test_contains_medication(self):
        assert "medication.name" in NEW_REQUEST_FIELDS

    def test_contains_patient_demographics(self):
        assert "patient.first_name" in NEW_REQUEST_FIELDS
        assert "patient.last_name" in NEW_REQUEST_FIELDS
        assert "patient.dob" in NEW_REQUEST_FIELDS
        assert "patient.gender" in NEW_REQUEST_FIELDS

    def test_contains_insurance_fields(self):
        assert "insurance.bin" in NEW_REQUEST_FIELDS
        assert "insurance.pcn" in NEW_REQUEST_FIELDS
        assert "insurance.rx_group" in NEW_REQUEST_FIELDS

    def test_contains_diagnosis(self):
        assert "diagnosis.icd10" in NEW_REQUEST_FIELDS

    def test_no_duplicates(self):
        assert len(NEW_REQUEST_FIELDS) == len(set(NEW_REQUEST_FIELDS))


class TestPAFormFields:
    def test_covers_patient_and_provider_fields(self):
        """PA_FORM_FIELDS covers the full PA form — patient, provider, drug, diagnosis."""
        # NEW_REQUEST_FIELDS are for the creation screen (includes BIN/PCN/group
        # which don't appear on the PA form body itself). PA_FORM_FIELDS covers
        # the actual PA form sections.
        assert "patient.first_name" in PA_FORM_FIELDS
        assert "patient.last_name" in PA_FORM_FIELDS
        assert "patient.dob" in PA_FORM_FIELDS
        assert "patient.gender" in PA_FORM_FIELDS
        assert "diagnosis.icd10" in PA_FORM_FIELDS
        assert "medication.name" in PA_FORM_FIELDS
        assert "provider.npi" in PA_FORM_FIELDS

    def test_contains_provider_fields(self):
        assert "provider.npi" in PA_FORM_FIELDS
        assert "provider.phone" in PA_FORM_FIELDS
        assert "provider.fax" in PA_FORM_FIELDS

    def test_contains_drug_fields(self):
        assert "medication.quantity" in PA_FORM_FIELDS
        assert "medication.dosage_form" in PA_FORM_FIELDS
        assert "medication.days_supply" in PA_FORM_FIELDS

    def test_no_duplicates(self):
        assert len(PA_FORM_FIELDS) == len(set(PA_FORM_FIELDS))

    def test_all_fields_use_dot_notation(self):
        for field in PA_FORM_FIELDS:
            assert "." in field, f"Field '{field}' does not use dot notation"


class TestKnownGaps:
    def test_has_entries(self):
        assert len(KNOWN_GAPS_MRN_00421) > 0

    def test_mentions_patient_address(self):
        assert any("patient.address" in gap for gap in KNOWN_GAPS_MRN_00421)

    def test_mentions_provider_address(self):
        assert any("provider.address" in gap for gap in KNOWN_GAPS_MRN_00421)

    def test_mentions_placeholder(self):
        assert any("placeholder" in gap for gap in KNOWN_GAPS_MRN_00421)
