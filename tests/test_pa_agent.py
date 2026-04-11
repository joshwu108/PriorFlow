"""Tests for PA Form Filler agent components.

Tests the justification generator, chart loader, and form mapper
without needing a live browser or CoverMyMeds credentials.
"""

import pytest
import json
import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
from tools.justification_gen import generate_justification
from tools.chart_loader import load_chart
from tools.form_mapper import PA_FORM_FIELDS, NEW_REQUEST_FIELDS, KNOWN_GAPS_MRN_00421


# ──────────────────────────────────────────────────────────────
# Justification tests
# ──────────────────────────────────────────────────────────────

def test_justification_generation():
    chart = load_chart("MRN-00421")
    narrative = generate_justification(chart)
    assert "Humira" in narrative or "adalimumab" in narrative
    assert "M06.9" in narrative  # diagnosis code
    assert "Methotrexate" in narrative  # prior therapy
    assert "medically necessary" in narrative.lower()


def test_justification_includes_labs():
    chart = load_chart("MRN-00421")
    narrative = generate_justification(chart)
    assert "ESR" in narrative
    assert "CRP" in narrative
    assert "TB_test" in narrative or "TB" in narrative


def test_justification_includes_provider():
    chart = load_chart("MRN-00421")
    narrative = generate_justification(chart)
    assert "Sarah Smith" in narrative
    assert chart.provider.npi in narrative


def test_justification_includes_imaging():
    chart = load_chart("MRN-00421")
    narrative = generate_justification(chart)
    assert "xray" in narrative.lower() or "x-ray" in narrative.lower() or "erosive" in narrative.lower()


def test_justification_includes_prior_therapies_detail():
    chart = load_chart("MRN-00421")
    narrative = generate_justification(chart)
    assert "Sulfasalazine" in narrative
    assert "Methotrexate" in narrative


# ──────────────────────────────────────────────────────────────
# Chart validation tests
# ──────────────────────────────────────────────────────────────

def test_chart_has_required_fields_for_pa():
    chart = load_chart("MRN-00421")
    assert chart.medication is not None
    assert chart.medication.name == "Humira"
    assert chart.insurance.bin  # BIN required for CoverMyMeds
    assert chart.insurance.pcn
    assert chart.insurance.rx_group
    assert chart.provider.npi


def test_chart_diagnosis():
    chart = load_chart("MRN-00421")
    assert chart.diagnosis.icd10 == "M06.9"
    assert "rheumatoid" in chart.diagnosis.description.lower()


def test_chart_prior_therapies():
    chart = load_chart("MRN-00421")
    assert len(chart.prior_therapies) >= 3
    therapy_text = " ".join(chart.prior_therapies).lower()
    assert "methotrexate" in therapy_text


# ──────────────────────────────────────────────────────────────
# Form mapper tests
# ──────────────────────────────────────────────────────────────

def test_form_mapper_new_request_fields():
    assert "medication.name" in NEW_REQUEST_FIELDS
    assert "patient.first_name" in NEW_REQUEST_FIELDS
    assert "patient.last_name" in NEW_REQUEST_FIELDS
    assert "patient.dob" in NEW_REQUEST_FIELDS
    assert "insurance.bin" in NEW_REQUEST_FIELDS
    assert "insurance.pcn" in NEW_REQUEST_FIELDS
    assert "insurance.rx_group" in NEW_REQUEST_FIELDS


def test_form_mapper_pa_fields_patient():
    assert "patient.first_name" in PA_FORM_FIELDS
    assert "patient.last_name" in PA_FORM_FIELDS
    assert "patient.dob" in PA_FORM_FIELDS
    assert "patient.gender" in PA_FORM_FIELDS
    assert "patient.address.street" in PA_FORM_FIELDS
    assert "patient.address.city" in PA_FORM_FIELDS
    assert "patient.address.state" in PA_FORM_FIELDS
    assert "patient.address.zip" in PA_FORM_FIELDS


def test_form_mapper_pa_fields_provider():
    assert "provider.npi" in PA_FORM_FIELDS
    assert "provider.first_name" in PA_FORM_FIELDS
    assert "provider.last_name" in PA_FORM_FIELDS
    assert "provider.phone" in PA_FORM_FIELDS


def test_form_mapper_pa_fields_drug():
    assert "medication.quantity" in PA_FORM_FIELDS
    assert "medication.dosage_form" in PA_FORM_FIELDS
    assert "medication.days_supply" in PA_FORM_FIELDS
    assert "diagnosis.icd10" in PA_FORM_FIELDS


def test_known_gaps_documented():
    assert len(KNOWN_GAPS_MRN_00421) > 0
    gap_text = " ".join(KNOWN_GAPS_MRN_00421)
    assert "patient.address" in gap_text or "patient.gender" in gap_text
    assert "provider.address" in gap_text


# ──────────────────────────────────────────────────────────────
# Phase 2: PARequest conformance tests
# ──────────────────────────────────────────────────────────────

def test_pa_request_model_creation():
    """Verify PARequest can be created with expected fields."""
    from datetime import datetime, timezone
    from shared.models import PARequest, PAStatusEnum, Portal

    now = datetime.now(timezone.utc)
    pa = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_first_name", "patient_last_name", "diagnosis_icd10"],
        gaps_detected=["GAP: patient_address — not in chart data"],
        justification_summary="Patient meets criteria for Humira...",
        created_at=now,
        updated_at=now,
    )
    assert pa.mrn == "MRN-00421"
    assert pa.portal == Portal.COVERMYMEDS
    assert pa.status == PAStatusEnum.SUBMITTED
    assert len(pa.fields_filled) == 3
    assert len(pa.gaps_detected) == 1


def test_pa_request_serialization():
    """Verify PARequest serializes to JSON correctly."""
    from datetime import datetime, timezone
    from shared.models import PARequest, PAStatusEnum, Portal

    now = datetime.now(timezone.utc)
    pa = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_first_name"],
        gaps_detected=[],
        justification_summary="Test justification",
        created_at=now,
        updated_at=now,
    )
    data = pa.model_dump()
    assert data["mrn"] == "MRN-00421"
    assert data["portal"] == "covermymeds"
    assert data["status"] == "submitted"
    assert isinstance(data["fields_filled"], list)
    assert isinstance(data["gaps_detected"], list)


def test_pa_request_with_gaps():
    """Verify PARequest properly stores gap information."""
    from datetime import datetime, timezone
    from shared.models import PARequest, PAStatusEnum, Portal

    now = datetime.now(timezone.utc)
    gaps = [
        "GAP: patient_address — not in chart data",
        "GAP: provider_address — not in chart data",
        "GAP: patient_phone — not in chart data",
    ]
    pa = PARequest(
        mrn="MRN-00421",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.PENDING,
        fields_filled=[],
        gaps_detected=gaps,
        created_at=now,
        updated_at=now,
    )
    assert len(pa.gaps_detected) == 3
    assert all(g.startswith("GAP:") for g in pa.gaps_detected)
    assert pa.status == PAStatusEnum.PENDING


def test_save_pa_request_creates_file(tmp_path, monkeypatch):
    """Verify save_pa_request writes conformant JSON to disk."""
    from datetime import datetime, timezone
    from shared.models import PARequest, PAStatusEnum, Portal
    import tools.db_client as db_client

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client, "convex_client", SimpleNamespace(enabled=False))

    now = datetime.now(timezone.utc)
    pa = PARequest(
        mrn="MRN-TEST",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_first_name", "diagnosis_icd10"],
        gaps_detected=["GAP: patient_address — not in chart"],
        justification_summary="Test justification narrative",
        created_at=now,
        updated_at=now,
    )
    asyncio.run(db_client.save_pa_request(pa))

    output_file = tmp_path / "pa_submission_MRN-TEST.json"
    assert output_file.exists()

    with open(output_file) as f:
        data = json.load(f)
    assert data["mrn"] == "MRN-TEST"
    assert data["status"] == "submitted"
    assert data["portal"] == "covermymeds"
    assert len(data["fields_filled"]) == 2
    assert data["justification_summary"] == "Test justification narrative"


@pytest.mark.asyncio
async def test_save_status_update_updates_existing_pa_request(tmp_path, monkeypatch):
    """Status updates should advance the same PA request entry used by the UI."""
    from datetime import datetime, timedelta, timezone
    from shared.models import PARequest, PAStatusEnum, PAStatusUpdate, Portal
    import tools.db_client as db_client

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client, "convex_client", SimpleNamespace(enabled=False))

    created_at = datetime.now(timezone.utc)
    request = PARequest(
        mrn="MRN-TEST",
        portal=Portal.COVERMYMEDS,
        medication_or_procedure="Humira 40mg",
        status=PAStatusEnum.SUBMITTED,
        fields_filled=["patient_first_name"],
        gaps_detected=[],
        created_at=created_at,
        updated_at=created_at,
    )
    await db_client.save_pa_request(request)

    status_update = PAStatusUpdate(
        request_id="pa-MRN-TEST",
        mrn="MRN-TEST",
        portal=Portal.COVERMYMEDS,
        status=PAStatusEnum.APPROVED,
        checked_at=created_at + timedelta(minutes=5),
    )
    await db_client.save_status_update(status_update)

    output_file = tmp_path / "pa_submission_MRN-TEST.json"
    with open(output_file) as f:
        data = json.load(f)

    assert data["mrn"] == "MRN-TEST"
    assert data["status"] == "approved"
    assert data["medication_or_procedure"] == "Humira 40mg"


# ──────────────────────────────────────────────────────────────
# Post-processing resilience tests
# ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_post_process_continues_when_justification_generation_fails(
    tmp_path, monkeypatch, sample_chart, caplog
):
    """A justification failure should be logged and replaced with a fallback narrative."""
    import agents.pa_form_filler as pa_form_filler
    import tools.db_client as db_client

    def _raise_justification_error(_chart):
        raise RuntimeError("LLM unavailable")

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr("tools.justification_gen.generate_justification", _raise_justification_error)
    monkeypatch.setattr("tools.memory_client.store_pa_outcome", lambda **_kwargs: True)

    with caplog.at_level(logging.WARNING, logger="agents.pa_form_filler"):
        submission = await pa_form_filler._post_process(
            "MRN-00421",
            sample_chart,
            SimpleNamespace(output="submitted"),
        )

    output_file = tmp_path / "pa_submission_MRN-00421.json"
    assert output_file.exists()
    with open(output_file) as f:
        data = json.load(f)

    assert submission["status"] == "submitted"
    assert data["justification_summary"] == "Clinical justification unavailable due to post-processing error."

    record = next(
        record
        for record in caplog.records
        if getattr(record, "step", "") == "generate_justification"
    )
    assert record.mrn == "MRN-00421"
    assert "PA post-processing step failed for MRN-00421 during generate_justification" in record.getMessage()


@pytest.mark.asyncio
async def test_post_process_delegates_to_finalization_service(monkeypatch, sample_chart):
    import agents.pa_form_filler as pa_form_filler

    calls: list[tuple[str, dict, str]] = []

    async def fake_finalize(mrn, chart, cloud_result, *, logger=None):
        calls.append((mrn, chart, getattr(cloud_result, "output", "")))
        assert logger is pa_form_filler.logger
        return {"status": "submitted", "mrn": mrn}

    monkeypatch.setattr("server.services.pa_finalization.finalize_pa_submission", fake_finalize)

    submission = await pa_form_filler._post_process(
        "MRN-00421",
        sample_chart,
        SimpleNamespace(output="submitted"),
    )

    assert submission == {"status": "submitted", "mrn": "MRN-00421"}
    assert calls == [("MRN-00421", sample_chart, "submitted")]


@pytest.mark.asyncio
async def test_post_process_falls_back_to_local_save_when_persistence_fails(
    tmp_path, monkeypatch, sample_chart, caplog
):
    """A PA persistence failure should still leave a local submission artifact behind."""
    import agents.pa_form_filler as pa_form_filler
    import tools.db_client as db_client

    async def _raise_save_error(_request):
        raise RuntimeError("Convex unavailable")

    memory_calls: list[dict] = []

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr("tools.justification_gen.generate_justification", lambda _chart: "Fallback-safe narrative")
    monkeypatch.setattr("tools.db_client.save_pa_request", _raise_save_error)
    monkeypatch.setattr(
        "tools.memory_client.store_pa_outcome",
        lambda **kwargs: memory_calls.append(kwargs) or True,
    )

    with caplog.at_level(logging.WARNING, logger="agents.pa_form_filler"):
        submission = await pa_form_filler._post_process(
            "MRN-00421",
            sample_chart,
            SimpleNamespace(output="submitted"),
        )

    output_file = tmp_path / "pa_submission_MRN-00421.json"
    assert output_file.exists()
    with open(output_file) as f:
        data = json.load(f)

    assert submission["status"] == "submitted"
    assert data["justification_summary"] == "Fallback-safe narrative"
    assert memory_calls and memory_calls[0]["status"] == "submitted"

    record = next(
        record
        for record in caplog.records
        if getattr(record, "step", "") == "save_pa_request"
    )
    assert record.mrn == "MRN-00421"
    assert "PA post-processing step failed for MRN-00421 during save_pa_request" in record.getMessage()


@pytest.mark.asyncio
async def test_post_process_continues_when_supermemory_storage_fails(
    tmp_path, monkeypatch, sample_chart, caplog
):
    import agents.pa_form_filler as pa_form_filler
    import tools.db_client as db_client

    def _raise_memory_error(**_kwargs):
        raise RuntimeError("supermemory unavailable")

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr("tools.memory_client.store_pa_outcome", _raise_memory_error)

    with caplog.at_level(logging.WARNING, logger="agents.pa_form_filler"):
        submission = await pa_form_filler._post_process(
            "MRN-00421",
            sample_chart,
            SimpleNamespace(output="submitted"),
        )

    output_file = tmp_path / "pa_submission_MRN-00421.json"
    assert output_file.exists()
    assert submission["status"] == "submitted"

    record = next(
        record
        for record in caplog.records
        if getattr(record, "step", "") == "store_pa_outcome"
    )
    assert record.mrn == "MRN-00421"
    assert "PA post-processing step failed for MRN-00421 during store_pa_outcome" in record.getMessage()


@pytest.mark.asyncio
async def test_post_process_persists_review_fields_and_policy_rules_ref(
    tmp_path, monkeypatch, sample_chart
):
    import agents.pa_form_filler as pa_form_filler
    import tools.db_client as db_client
    import tools.memory_client as memory_client

    monkeypatch.setattr(db_client, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(db_client, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path / "memory")
    memory_client._cache.clear()

    submission = await pa_form_filler._post_process(
        "MRN-00421",
        sample_chart,
        SimpleNamespace(output="submitted"),
    )

    output_file = tmp_path / "pa_submission_MRN-00421.json"
    assert output_file.exists()
    with open(output_file) as f:
        data = json.load(f)

    assert submission["status"] == "submitted"
    assert data["policy_rules_ref"].startswith("policy_rules:")
    assert isinstance(data["confidence_score"], float)
    assert isinstance(data["requires_human_review"], bool)
    assert data["review_fields"]
    assert any(field["field_name"] == "patient_first_name" for field in data["review_fields"])


# ──────────────────────────────────────────────────────────────
# Phase 3: Reliability + multi-MRN tests
# ──────────────────────────────────────────────────────────────

def test_phone_formatting():
    """Verify phone numbers are formatted to XXX-XXX-XXXX."""
    from agents.pa_form_filler import _format_phone

    assert _format_phone("555-0100") == "555-555-0100"
    assert _format_phone("5550100") == "555-555-0100"
    assert _format_phone("555-0401") == "555-555-0401"
    assert _format_phone("1234567890") == "123-456-7890"
    assert _format_phone("123-456-7890") == "123-456-7890"


def test_gender_inference():
    """Verify gender is correctly inferred from common first names."""
    from agents.pa_form_filler import _infer_gender

    assert _infer_gender("Jane") == "Female"
    assert _infer_gender("David") == "Male"
    assert _infer_gender("Lisa") == "Female"
    assert _infer_gender("Sarah") == "Female"
    assert _infer_gender("Michael") == "Male"


def test_mrn_00744_chart_loads():
    """Verify MRN-00744 (Stelara) chart loads for demo."""
    chart = load_chart("MRN-00744")
    assert chart.patient.first_name == "David"
    assert chart.patient.last_name == "Kim"
    assert chart.medication is not None
    assert chart.medication.name == "Stelara"
    assert chart.diagnosis.icd10 == "L40.50"


def test_mrn_00744_justification():
    """Verify justification works for MRN-00744 (Stelara)."""
    chart = load_chart("MRN-00744")
    narrative = generate_justification(chart)
    assert "Stelara" in narrative
    assert "L40.50" in narrative
    assert "Humira" in narrative  # prior therapy includes failed Humira


def test_pharmacy_flow_import():
    """Verify pharmacy-initiated flow function is importable."""
    from agents.pa_form_filler import fill_covermymeds_from_key
    import inspect
    sig = inspect.signature(fill_covermymeds_from_key)
    assert "access_key" in sig.parameters
    assert "patient_last" in sig.parameters
    assert "patient_dob" in sig.parameters
    assert "mrn" in sig.parameters


def test_all_chart_fixtures_load():
    """Verify all chart fixtures can be loaded and validated."""
    import os
    chart_dir = Path("data/charts")
    for f in chart_dir.glob("MRN-*.json"):
        mrn = f.stem
        chart = load_chart(mrn)
        assert chart.patient.name
        assert chart.diagnosis.icd10
        assert chart.provider.npi
