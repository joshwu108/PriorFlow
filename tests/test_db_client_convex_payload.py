from datetime import UTC, datetime

import pytest

import tools.db_client as db_client
from shared.models import EligibilityResult, PARequest, PAStatusEnum, PAStatusUpdate, Portal, ReviewField


@pytest.mark.asyncio
async def test_save_eligibility_result_omits_none_optionals(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    async def fake_ensure_pa_request_entry(**_kwargs):
        return True

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)
    monkeypatch.setattr(db_client, "ensure_pa_request_entry", fake_ensure_pa_request_entry)

    result = EligibilityResult(
        mrn="MRN-00421",
        portal=Portal.STEDI,
        payer="Aetna",
        coverage_active=True,
        copay=None,
        deductible=None,
        out_of_pocket_max=None,
        pa_required=True,
        pa_required_reason=None,
        raw_response=None,
        checked_at=datetime.now(UTC),
    )

    await db_client.save_eligibility_result(result)

    assert captured["function_name"] == "eligibilityChecks:upsert"
    args = captured["args"]
    assert isinstance(args, dict)
    assert "copay" not in args
    assert "deductible" not in args
    assert "outOfPocketMax" not in args
    assert "paRequiredReason" not in args
    assert "rawResponse" not in args
    assert isinstance(args["checkedAt"], int)


@pytest.mark.asyncio
async def test_save_pa_request_omits_none_optionals(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        justification_summary=None,
        submission_id=None,
        gif_path=None,
        created_at=now,
        updated_at=now,
    )

    await db_client.save_pa_request(request)

    assert captured["function_name"] == "paRequests:upsertByMrnPortal"
    args = captured["args"]
    assert isinstance(args, dict)
    assert "justificationSummary" not in args
    assert "submissionId" not in args
    assert "gifPath" not in args
    assert isinstance(args["createdAt"], int)
    assert isinstance(args["updatedAt"], int)


@pytest.mark.asyncio
async def test_save_pa_request_falls_back_to_create_when_upsert_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)

    calls: list[str] = []

    async def fake_mutation(function_name: str, args: dict):
        calls.append(function_name)
        if function_name == "paRequests:upsertByMrnPortal":
            raise RuntimeError("Function not found")
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        created_at=now,
        updated_at=now,
    )

    await db_client.save_pa_request(request)

    assert calls == ["paRequests:upsertByMrnPortal", "paRequests:create"]


@pytest.mark.asyncio
async def test_save_pa_request_includes_review_fields_when_present(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    now = datetime.now(UTC)
    request = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_name"],
        gaps_detected=[],
        policy_rules_ref="policy_rules:aetna:humira:abc123",
        confidence_score=0.82,
        requires_human_review=True,
        review_fields=[
            ReviewField(
                field_name="patient_first_name",
                source_key="patient.first_name",
                value="Jane",
                llm_certainty=0.9,
                semantic_similarity=1.0,
                historical_accuracy=0.8,
                confidence=0.9,
                hitl_required=False,
            )
        ],
        created_at=now,
        updated_at=now,
    )

    await db_client.save_pa_request(request)

    assert captured["function_name"] == "paRequests:upsertByMrnPortal"
    args = captured["args"]
    assert isinstance(args, dict)
    assert args["policyRulesRef"] == "policy_rules:aetna:humira:abc123"
    assert args["confidenceScore"] == 0.82
    assert args["requiresHumanReview"] is True
    assert args["reviewFields"][0]["fieldName"] == "patient_first_name"


@pytest.mark.asyncio
async def test_save_status_update_uses_mrn_portal_convex_contract(monkeypatch, tmp_path):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    update = PAStatusUpdate(
        request_id="pa-MRN-00421",
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        status=PAStatusEnum.APPROVED,
        checked_at=datetime.now(UTC),
    )

    await db_client.save_status_update(update)

    assert captured["function_name"] == "paRequests:updateStatusByMrnPortal"
    args = captured["args"]
    assert isinstance(args, dict)
    assert args["mrn"] == "MRN-00421"
    assert args["portal"] == "covermymeds"
    assert args["status"] == "approved"
    assert isinstance(args["updatedAt"], int)
    assert "notes" not in args
    assert "denialReason" not in args
