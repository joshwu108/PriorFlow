"""
Unit tests for tools.chart_loader — patient chart loading and validation.

Coverage:
  • load_chart returns valid PatientChart for known MRN
  • load_chart raises FileNotFoundError for unknown MRN
  • list_available_charts returns sorted list of MRNs
  • Loaded chart validates against Pydantic schema
"""

import pytest

from tools.chart_loader import load_chart, list_available_charts
from shared.models import PatientChart


class TestLoadChart:
    def test_loads_known_mrn(self):
        chart = load_chart("MRN-00421")
        assert isinstance(chart, PatientChart)
        assert chart.patient.mrn == "MRN-00421"

    def test_raises_for_unknown_mrn(self):
        with pytest.raises(FileNotFoundError):
            load_chart("MRN-NONEXISTENT")

    def test_returns_valid_pydantic_model(self):
        chart = load_chart("MRN-00421")
        assert chart.patient.name is not None
        assert chart.insurance.payer is not None
        assert chart.diagnosis.icd10 is not None
        assert chart.provider.npi is not None

    def test_loaded_chart_has_required_fields(self):
        chart = load_chart("MRN-00421")
        assert len(chart.patient.dob) > 0
        assert len(chart.insurance.member_id) > 0


class TestListAvailableCharts:
    def test_returns_list(self):
        charts = list_available_charts()
        assert isinstance(charts, list)

    def test_returns_nonempty(self):
        charts = list_available_charts()
        assert len(charts) > 0

    def test_contains_known_mrn(self):
        charts = list_available_charts()
        assert "MRN-00421" in charts

    def test_sorted_order(self):
        charts = list_available_charts()
        assert charts == sorted(charts)

    def test_all_entries_start_with_mrn(self):
        charts = list_available_charts()
        for mrn in charts:
            assert mrn.startswith("MRN-")
