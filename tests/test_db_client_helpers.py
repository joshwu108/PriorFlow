import logging
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

import tools.db_client as db_client
from shared.models import EligibilityResult, PARequest, PAStatusEnum, PAStatusUpdate, Portal


def test_parse_datetime_normalizes_inputs():
    naive = datetime(2026, 3, 1, 12, 0, 0)
    from_ms = db_client._parse_datetime(1_700_000_000_000)
    from_iso = db_client._parse_datetime("2026-03-01T12:00:00Z")

    assert db_client._parse_datetime(naive).tzinfo == UTC
    assert from_ms.tzinfo == UTC
    assert from_iso.isoformat() == "2026-03-01T12:00:00+00:00"


def test_parse_datetime_uses_default_for_invalid_string():
    default = datetime(2026, 1, 1, tzinfo=UTC)

    assert db_client._parse_datetime("not-a-date", default=default) == default


def test_coerce_helpers_fall_back_for_invalid_values():
    assert db_client._coerce_str_list("not-a-list") == []
    assert db_client._coerce_status("totally-unknown") == PAStatusEnum.PENDING
    assert db_client._coerce_portal("not-a-portal") == Portal.COVERMYMEDS


def test_parse_pa_request_payload_handles_camel_case_and_defaults():
    payload = db_client.parse_pa_request_payload(
        {
            "_id": "convex-id",
            "portal": "covermymeds",
            "medicationOrProcedure": "Humira 40mg",
            "status": "submitted",
            "fieldsFilled": ["patient_first_name", 123],
            "gapsDetected": ["gap"],
            "submissionId": "SUB-1",
            "gifPath": "/tmp/trace.gif",
            "_creationTime": 1_700_000_000_000,
        },
        mrn="MRN-001",
    )

    assert payload.id == "convex-id"
    assert payload.mrn == "MRN-001"
    assert payload.portal == Portal.COVERMYMEDS
    assert payload.fields_filled == ["patient_first_name", "123"]
    assert payload.submission_id == "SUB-1"
    assert payload.gif_path == "/tmp/trace.gif"


@pytest.mark.asyncio
async def test_save_eligibility_result_includes_optional_fields(monkeypatch, tmp_path):
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    async def fake_ensure(**kwargs):
        captured["ensure"] = kwargs
        return True

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)
    monkeypatch.setattr(db_client, "ensure_pa_request_entry", fake_ensure)

    result = EligibilityResult(
        mrn="MRN-001",
        portal=Portal.STEDI,
        payer="Aetna",
        coverage_active=True,
        copay="$30",
        deductible="$100",
        out_of_pocket_max="$1000",
        pa_required=True,
        pa_required_reason="Step therapy",
        raw_response="raw",
        checked_at=datetime.now(UTC),
    )

    assert await db_client.save_eligibility_result(result) is True
    assert captured["function_name"] == "eligibilityChecks:upsert"
    assert captured["args"]["copay"] == "$30"
    assert captured["args"]["deductible"] == "$100"
    assert captured["args"]["outOfPocketMax"] == "$1000"
    assert captured["args"]["paRequiredReason"] == "Step therapy"
    assert captured["args"]["rawResponse"] == "raw"
    assert captured["ensure"] == {"mrn": "MRN-001", "payer": "Aetna"}
    assert (tmp_path / "pa_submission_MRN-001.json").exists()


@pytest.mark.asyncio
async def test_save_eligibility_result_logs_convex_failure(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    async def fake_mutation(*_args, **_kwargs):
        raise RuntimeError("convex unavailable")

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    result = EligibilityResult(
        mrn="MRN-001",
        portal=Portal.STEDI,
        payer="Aetna",
        coverage_active=True,
        pa_required=True,
        checked_at=datetime.now(UTC),
    )

    with caplog.at_level(logging.WARNING, logger="tools.db_client"):
        assert await db_client.save_eligibility_result(result) is True

    assert "Failed to persist eligibility result to Convex" in caplog.text


@pytest.mark.asyncio
async def test_save_pa_request_includes_optional_fields(monkeypatch, tmp_path):
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured.setdefault("calls", []).append(function_name)
        captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    request = PARequest(
        mrn="MRN-001",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_first_name"],
        gaps_detected=["gap"],
        justification_summary="Justification",
        submission_id="SUB-1",
        gif_path="/tmp/trace.gif",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    assert await db_client.save_pa_request(request) is True
    assert captured["calls"] == ["paRequests:upsertByMrnPortal"]
    assert captured["args"]["justificationSummary"] == "Justification"
    assert captured["args"]["submissionId"] == "SUB-1"
    assert captured["args"]["gifPath"] == "/tmp/trace.gif"


@pytest.mark.asyncio
async def test_save_pa_request_logs_non_fallback_convex_failure(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    async def fake_mutation(*_args, **_kwargs):
        raise RuntimeError("write failed")

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    request = PARequest(
        mrn="MRN-001",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    with caplog.at_level(logging.WARNING, logger="tools.db_client"):
        assert await db_client.save_pa_request(request) is True

    assert "Failed to persist PA request to Convex" in caplog.text


@pytest.mark.asyncio
async def test_save_status_update_merges_notes_and_logs_convex_failure(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    async def fake_mutation(*_args, **_kwargs):
        raise RuntimeError("convex unavailable")

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)
    (tmp_path / "pa_submission_MRN-001.json").write_text(
        '{"mrn":"MRN-001","portal":"covermymeds","status":"submitted","created_at":"2026-01-01T00:00:00+00:00","updated_at":"2026-01-01T00:00:00+00:00","fields_filled":[],"gaps_detected":[],"medication_or_procedure":"Humira"}'
    )

    update = PAStatusUpdate(
        request_id="req-1",
        mrn="MRN-001",
        portal=Portal.COVERMYMEDS,
        status=PAStatusEnum.DENIED,
        denial_reason="Not medically necessary",
        notes="Need more chart notes",
        checked_at=datetime.now(UTC),
    )

    with caplog.at_level(logging.WARNING, logger="tools.db_client"):
        assert await db_client.save_status_update(update) is True

    payload = json.loads((tmp_path / "pa_submission_MRN-001.json").read_text())
    assert payload["notes"] == "Need more chart notes"
    assert payload["denial_reason"] == "Not medically necessary"
    assert "Failed to persist status update to Convex" in caplog.text


@pytest.mark.asyncio
async def test_ensure_pa_request_entry_returns_true_when_disabled(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "")

    assert await db_client.ensure_pa_request_entry("MRN-001") is True


@pytest.mark.asyncio
async def test_ensure_pa_request_entry_success(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")
    calls: list[tuple[str, dict]] = []

    async def fake_mutation(function_name: str, args: dict):
        calls.append((function_name, args))
        return "doc_1"

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    assert await db_client.ensure_pa_request_entry("MRN-001") is True
    assert calls[0][0] == "paRequests:upsertByMrnPortal"
    assert calls[0][1]["mrn"] == "MRN-001"


@pytest.mark.asyncio
async def test_ensure_pa_request_entry_returns_false_on_convex_error(monkeypatch):
    monkeypatch.setattr(db_client.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(db_client.convex_client, "deploy_key", "dev:test")

    async def fake_mutation(*_args, **_kwargs):
        raise RuntimeError("convex unavailable")

    monkeypatch.setattr(db_client.convex_client, "mutation", fake_mutation)

    assert await db_client.ensure_pa_request_entry("MRN-001") is False
