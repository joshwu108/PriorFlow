from datetime import datetime, UTC

import httpx
import pytest

from shared.models import AlertPayload, Portal
from tools.alert_sender import create_pa_inbox, get_pa_email_history, send_pa_alert


def test_create_pa_inbox_success(monkeypatch):
    monkeypatch.setenv("AGENTMAIL_API_KEY", "agentmail-secret")
    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)

    assert create_pa_inbox("MRN-001") is True
    assert captured["url"] == "https://api.agentmail.to/inboxes"
    assert captured["headers"] == {"Authorization": "Bearer agentmail-secret"}
    assert captured["json"] == {"mrn": "MRN-001", "label": "PA-MRN-001"}
    assert captured["timeout"] == 10.0


@pytest.mark.asyncio
async def test_send_pa_alert_success(monkeypatch):
    monkeypatch.setenv("AGENTMAIL_API_KEY", "agentmail-secret")
    captured: dict[str, object] = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

    class FakeAsyncClient:
        def __init__(self, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    payload = AlertPayload(
        patient_name="Jane Doe",
        mrn="MRN-001",
        event_type="submitted",
        portal=Portal.COVERMYMEDS,
        details="PA submitted",
        timestamp=datetime.now(UTC),
    )

    assert await send_pa_alert(payload) is True
    assert captured["url"] == "https://api.agentmail.to/send"
    assert captured["headers"] == {"Authorization": "Bearer agentmail-secret"}
    assert captured["json"]["mrn"] == "MRN-001"
    assert captured["timeout"] == 10.0


def test_get_pa_email_history_demo_mode(monkeypatch):
    monkeypatch.delenv("AGENTMAIL_API_KEY", raising=False)

    assert get_pa_email_history("MRN-001") == []


def test_get_pa_email_history_configured_mode(monkeypatch):
    monkeypatch.setenv("AGENTMAIL_API_KEY", "agentmail-secret")

    assert get_pa_email_history("MRN-001") == []
