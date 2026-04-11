from pathlib import Path

import tools.memory_client as memory_client


def test_local_memory_insights_include_recent_outcome_and_policy_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)
    memory_client._cache.clear()

    policy_ref = memory_client.store_policy_rules(
        payer="Aetna",
        medication="Humira",
        policy_payload={
            "policy_version_hash": "abc123def456",
            "criteria": [
                {
                    "criterion_id": "criterion_1",
                    "criterion": "Humira is covered only if methotrexate failed.",
                }
            ],
        },
    )

    ok = memory_client.store_pa_outcome(
        mrn="MRN-00421",
        payer="Aetna",
        medication="Humira 40mg",
        status="submitted",
        justification="Failed methotrexate and remains symptomatic.",
        policy_rules_ref=policy_ref,
        confidence_score=0.82,
        review_fields=[
            {
                "field_name": "patient_first_name",
                "source_key": "patient.first_name",
                "value": "Jane",
                "llm_certainty": 0.9,
                "semantic_similarity": 1.0,
                "historical_accuracy": 0.75,
                "confidence": 0.9,
                "hitl_required": False,
            }
        ],
    )

    assert ok is True
    assert list(Path(tmp_path).glob("*.json"))

    insights = memory_client.get_memory_insights(
        mrn="MRN-00421",
        payer="Aetna",
        medication="Humira",
    )

    assert insights["source"] == "local"
    assert insights["recent_outcome"]["mrn"] == "MRN-00421"
    assert insights["recent_outcome"]["status"] == "submitted"
    assert insights["historical_accuracy_by_field"]["patient_first_name"] == 0.9
    assert insights["policy_rules_ref"] == policy_ref
