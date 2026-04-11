"""
Unit tests for tools.justification_gen — clinical justification narrative generator.

Coverage:
  • Full narrative generation with all chart sections populated
  • Narrative contains required clinical elements (diagnosis, therapies, labs, imaging)
  • Handles missing optional sections (no medication, no labs, no imaging)
  • Output format validation
"""

import pytest

from tools.justification_gen import generate_justification
from shared.models import (
    PatientChart,
    PatientInfo,
    InsuranceInfo,
    DiagnosisInfo,
    MedicationInfo,
    ProviderInfo,
)


@pytest.fixture
def full_chart():
    return PatientChart(
        patient=PatientInfo(
            name="Jane Doe", first_name="Jane", last_name="Doe",
            dob="1985-03-15", mrn="MRN-00421",
        ),
        insurance=InsuranceInfo(
            payer="Aetna", member_id="W123456789", bin="004336",
            pcn="ADV", rx_group="RX1234",
        ),
        diagnosis=DiagnosisInfo(icd10="M06.9", description="Rheumatoid arthritis, unspecified"),
        medication=MedicationInfo(name="Humira", dose="40mg", frequency="Every 2 weeks"),
        prior_therapies=["Methotrexate 15mg weekly x12 weeks"],
        labs={"ESR": "42 mm/hr", "CRP": "3.2 mg/dL"},
        imaging={"xray_hands": "erosive changes bilateral MCPs"},
        provider=ProviderInfo(
            name="Dr. Sarah Smith", npi="1234567890",
            practice="Metro Health Rheumatology", phone="555-0100", fax="555-0101",
        ),
    )


@pytest.fixture
def minimal_chart():
    return PatientChart(
        patient=PatientInfo(
            name="Bob Jones", first_name="Bob", last_name="Jones",
            dob="1990-01-01", mrn="MRN-00999",
        ),
        insurance=InsuranceInfo(
            payer="Cigna", member_id="C999999", bin="000000",
            pcn="X", rx_group="GRP1",
        ),
        diagnosis=DiagnosisInfo(icd10="C50.9", description="Breast cancer, unspecified"),
        medication=None,
        prior_therapies=[],
        labs={},
        imaging={},
        provider=ProviderInfo(
            name="Dr. Bob Builder", npi="9876543210",
            practice="City Oncology", phone="555-9999", fax="555-9998",
        ),
    )


class TestFullChartJustification:
    def test_contains_patient_name(self, full_chart):
        text = generate_justification(full_chart)
        assert "Jane Doe" in text

    def test_contains_mrn(self, full_chart):
        text = generate_justification(full_chart)
        assert "MRN-00421" in text

    def test_contains_diagnosis_code(self, full_chart):
        text = generate_justification(full_chart)
        assert "M06.9" in text

    def test_contains_diagnosis_description(self, full_chart):
        text = generate_justification(full_chart)
        assert "Rheumatoid arthritis" in text

    def test_contains_medication_name(self, full_chart):
        text = generate_justification(full_chart)
        assert "Humira" in text

    def test_contains_prior_therapy(self, full_chart):
        text = generate_justification(full_chart)
        assert "Methotrexate" in text

    def test_contains_lab_data(self, full_chart):
        text = generate_justification(full_chart)
        assert "ESR" in text
        assert "42 mm/hr" in text

    def test_contains_imaging_data(self, full_chart):
        text = generate_justification(full_chart)
        assert "erosive changes" in text

    def test_contains_provider_info(self, full_chart):
        text = generate_justification(full_chart)
        assert "Dr. Sarah Smith" in text
        assert "1234567890" in text

    def test_contains_clinical_necessity_section(self, full_chart):
        text = generate_justification(full_chart)
        assert "CLINICAL NECESSITY" in text

    def test_contains_prescribed_regimen(self, full_chart):
        text = generate_justification(full_chart)
        assert "PRESCRIBED REGIMEN" in text
        assert "Every 2 weeks" in text

    def test_returns_nonempty_string(self, full_chart):
        text = generate_justification(full_chart)
        assert isinstance(text, str)
        assert len(text) > 200


class TestMinimalChartJustification:
    def test_no_medication_uses_fallback(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "the requested medication" in text

    def test_no_prior_therapies_omits_section(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "PRIOR THERAPY HISTORY" not in text

    def test_no_labs_omits_section(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "SUPPORTING LABORATORY DATA" not in text

    def test_no_imaging_omits_section(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "IMAGING FINDINGS" not in text

    def test_still_contains_diagnosis(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "C50.9" in text
        assert "Breast cancer" in text

    def test_still_contains_clinical_necessity(self, minimal_chart):
        text = generate_justification(minimal_chart)
        assert "CLINICAL NECESSITY" in text
