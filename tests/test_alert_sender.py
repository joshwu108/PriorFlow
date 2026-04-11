"""
Unit tests for tools.alert_sender — Agentmail alert payload builders.

Coverage:
  • build_approval_alert payload structure
  • build_denial_alert payload structure
  • build_delay_alert payload structure with day count
  • send_pa_alert demo mode (no API key)
  • create_pa_inbox demo mode (no API key)
"""

import pytest
from datetime import datetime, UTC

from tools.alert_sender import (
    build_approval_alert,
    build_denial_alert,
    build_delay_alert,
    send_pa_alert,
    create_pa_inbox,
)
from shared.models import Portal


class TestBuildApprovalAlert:
    def test_event_type(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "PA approved")
        assert alert.event_type == "approved"

    def test_patient_name(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "PA approved")
        assert alert.patient_name == "Jane Doe"

    def test_mrn(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "PA approved")
        assert alert.mrn == "MRN-001"

    def test_portal(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "PA approved")
        assert alert.portal == Portal.COVERMYMEDS

    def test_details(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "12-month duration")
        assert alert.details == "12-month duration"

    def test_timestamp_set(self):
        alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "detail")
        assert alert.timestamp is not None


class TestBuildDenialAlert:
    def test_event_type(self):
        alert = build_denial_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "Not medically necessary")
        assert alert.event_type == "denied"

    def test_details_contain_reason(self):
        alert = build_denial_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "Not medically necessary")
        assert "Not medically necessary" in alert.details


class TestBuildDelayAlert:
    def test_event_type(self):
        alert = build_delay_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, 5)
        assert alert.event_type == "delayed"

    def test_details_contain_day_count(self):
        alert = build_delay_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, 7)
        assert "7 days" in alert.details

    def test_single_day(self):
        alert = build_delay_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, 1)
        assert "1 days" in alert.details


@pytest.mark.asyncio
async def test_send_pa_alert_demo_mode(monkeypatch):
    """In demo mode (no AGENTMAIL_API_KEY), send_pa_alert returns True without HTTP."""
    monkeypatch.delenv("AGENTMAIL_API_KEY", raising=False)
    alert = build_approval_alert("Jane Doe", "MRN-001", Portal.COVERMYMEDS, "detail")
    result = await send_pa_alert(alert)
    assert result is True


def test_create_pa_inbox_demo_mode(monkeypatch):
    """In demo mode (no AGENTMAIL_API_KEY), create_pa_inbox is a no-op."""
    monkeypatch.delenv("AGENTMAIL_API_KEY", raising=False)
    # Should not raise
    create_pa_inbox("MRN-001")
