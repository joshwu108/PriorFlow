import logging

import httpx

import tools.memory_client as memory_client


def test_store_policy_rules_returns_ref_in_demo_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)

    policy_ref = memory_client.store_policy_rules(
        payer="Aetna",
        medication="Humira",
        policy_payload={
            "policy_version_hash": "abc123",
            "criteria": [{"criterion": "Document prior therapy"}],
        },
    )

    assert policy_ref == "policy_rules:aetna:humira:abc123"
    assert (tmp_path / "policy_rules_aetna_humira.json").exists()


def test_store_pa_outcome_demo_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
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
    assert list(tmp_path.glob("pa_outcome_MRN-001_*.json"))


def test_store_pa_outcome_success(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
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
            policy_rules_ref="policy_rules:aetna:humira:abc123",
            confidence_score=0.91,
        )
        is True
    )
    assert captured["url"] == "https://api.supermemory.ai/v4/memories"
    assert captured["headers"]["Authorization"] == "Bearer memory-secret"
    assert captured["json"]["containerTag"] == "priorflow:aetna"
    assert captured["json"]["memories"][0]["metadata"]["policy_rules_ref"] == "policy_rules:aetna:humira:abc123"
    assert captured["json"]["memories"][0]["metadata"]["confidence_score"] == 0.91


def test_store_pa_outcome_logs_failure(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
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


def test_get_memory_insights_returns_local_summary_and_contract_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(memory_client, "_cache", {})
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)

    memory_client.store_policy_rules(
        payer="Aetna",
        medication="Humira",
        policy_payload={
            "policy_version_hash": "abc123",
            "criteria": [{"criterion": "Document prior therapy"}],
        },
    )
    memory_client.store_pa_outcome(
        mrn="MRN-001",
        payer="Aetna",
        medication="Humira",
        status="approved",
        justification="Justification text",
        confidence_score=0.87,
        review_fields=[{"field_name": "patient_first_name", "confidence": 0.9}],
    )

    payload = memory_client.get_memory_insights(
        mrn="MRN-001",
        payer="Aetna",
        medication="Humira",
        diagnosis="M06.9",
    )

    assert payload["memory_enabled"] is False
    assert payload["policy_rules_ref"] == "policy_rules:aetna:humira:abc123"
    assert payload["source"] == "local"
    assert payload["payer_insights"][0]["payer"] == "Aetna"
    assert payload["patient_history"][0]["mrn"] == "MRN-001"
    assert payload["historical_accuracy_by_field"]["patient_first_name"] == 0.9
    assert payload["successful_patterns"][0]["field_name"] == "patient_first_name"


def test_get_memory_insights_uses_remote_results_when_available(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
    monkeypatch.setattr(memory_client, "_cache", {})
    monkeypatch.setenv("SUPERMEMORY_API_KEY", "memory-secret")
    monkeypatch.setattr(
        memory_client,
        "_search_remote_memories",
        lambda **_kwargs: [{"id": "remote-1", "memory": "Prior success pattern", "updatedAt": "2026-01-01T00:00:00Z"}],
    )

    payload = memory_client.get_memory_insights(mrn="MRN-001", payer="Aetna")

    assert payload["memory_enabled"] is True
    assert payload["source"] == "hybrid"
    assert payload["entries"][0]["type"] == "remote_memory"
    assert payload["payer_insights"][0]["summary"] == "Prior success pattern"
