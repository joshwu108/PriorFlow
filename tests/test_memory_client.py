import logging

import httpx

import tools.memory_client as memory_client


def test_store_pa_outcome_demo_mode(monkeypatch):
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)

    assert (
        memory_client.store_pa_outcome(
            mrn="MRN-001",
            payer="Aetna",
            medication="Humira",
            status="approved",
            justification="Strong clinical evidence",
        )
        is True
    )


def test_store_pa_outcome_success(monkeypatch):
    monkeypatch.setenv("SUPERMEMORY_API_KEY", "memory-secret")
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

    assert (
        memory_client.store_pa_outcome(
            mrn="MRN-001",
            payer="Aetna",
            medication="Humira",
            status="approved",
            justification="Justification text",
        )
        is True
    )
    assert captured["url"] == "https://api.supermemory.ai/v1/memories"
    assert captured["headers"] == {"Authorization": "Bearer memory-secret"}
    assert captured["timeout"] == 10.0
    assert captured["json"]["metadata"]["mrn"] == "MRN-001"
    assert "Humira" in captured["json"]["content"]


def test_store_pa_outcome_logs_failure(monkeypatch, caplog):
    monkeypatch.setenv("SUPERMEMORY_API_KEY", "memory-secret")

    def fake_post(*_args, **_kwargs):
        raise RuntimeError("supermemory unavailable")

    monkeypatch.setattr(httpx, "post", fake_post)

    with caplog.at_level(logging.WARNING, logger="tools.memory_client"):
        result = memory_client.store_pa_outcome(
            mrn="MRN-001",
            payer="Aetna",
            medication="Humira",
            status="approved",
            justification="Justification text",
        )

    assert result is False
    assert "Failed to store PA outcome in Supermemory for MRN-001" in caplog.text


def test_get_memory_insights_demo_mode(monkeypatch):
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)

    payload = memory_client.get_memory_insights(
        mrn="MRN-001",
        payer="Aetna",
        medication="Humira",
        diagnosis="M06.9",
    )

    assert payload["memory_enabled"] is False
    assert payload["payer_insights"][0]["payer"] == "Aetna"
    assert payload["patient_history"][0]["mrn"] == "MRN-001"
    assert "Humira" in payload["successful_patterns"][0]["pattern"]


def test_get_memory_insights_configured_mode(monkeypatch):
    monkeypatch.setenv("SUPERMEMORY_API_KEY", "memory-secret")

    payload = memory_client.get_memory_insights(mrn="MRN-001")

    assert payload["memory_enabled"] is True
    assert payload["payer_insights"] == []
    assert payload["successful_patterns"] == []
    assert payload["patient_history"][0]["summary"] == "Supermemory is ready for historical recall."
