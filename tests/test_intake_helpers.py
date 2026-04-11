import json

import pytest
from fastapi.testclient import TestClient

import server.routes.intake as intake
from server.main import app
from tools.minimax_client import MiniMaxClientError


def test_load_chart_if_exists_returns_none_when_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path)

    assert intake._load_chart_if_exists("MRN-404") is None


def test_load_chart_if_exists_reads_existing_chart(monkeypatch, tmp_path):
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path)
    (tmp_path / "MRN-001.json").write_text(json.dumps({"patient": {"mrn": "MRN-001"}}))

    assert intake._load_chart_if_exists("MRN-001") == {"patient": {"mrn": "MRN-001"}}


def test_find_existing_mrn_matches_member_id(monkeypatch, tmp_path):
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path)
    (tmp_path / "MRN-001.json").write_text(
        json.dumps(
            {
                "patient": {"mrn": "MRN-001", "first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03"},
                "insurance": {"member_id": "MEM-123"},
            }
        )
    )

    mrn = intake._find_existing_mrn(
        {
            "patient": {"first_name": "Other", "last_name": "Person", "dob": "2000-01-01"},
            "insurance": {"member_id": "MEM-123"},
        }
    )

    assert mrn == "MRN-001"


def test_find_existing_mrn_matches_name_and_dob_and_skips_bad_files(monkeypatch, tmp_path):
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path)
    (tmp_path / "MRN-BAD.json").write_text("not json")
    (tmp_path / "MRN-002.json").write_text(
        json.dumps(
            {
                "patient": {"mrn": "MRN-002", "first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03"},
                "insurance": {"member_id": "MEM-456"},
            }
        )
    )

    mrn = intake._find_existing_mrn(
        {
            "patient": {"first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03"},
            "insurance": {"member_id": "OTHER"},
        }
    )

    assert mrn == "MRN-002"


def test_find_existing_mrn_ignores_malformed_chart_when_no_match(monkeypatch, tmp_path):
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path)
    (tmp_path / "MRN-BAD.json").write_text("not json")

    mrn = intake._find_existing_mrn(
        {
            "patient": {"first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03"},
            "insurance": {"member_id": "OTHER"},
        }
    )

    assert mrn is None


def test_generate_mrn_uses_expected_prefix():
    assert intake._generate_mrn().startswith("MRN-AUTO-")


def test_build_new_chart_applies_defaults():
    chart = intake._build_new_chart("MRN-001", {"patient": {"first_name": "Alex"}})

    assert chart["patient"]["name"] == "Alex Patient"
    assert chart["patient"]["dob"] == "1970-01-01"
    assert chart["insurance"]["payer"] == "Unknown Payer"
    assert chart["diagnosis"]["icd10"] == "R69"
    assert chart["provider"]["npi"] == "0000000000"


def test_merge_chart_updates_non_blank_values_only():
    existing = {
        "patient": {
            "name": "Alex Rivera",
            "first_name": "Alex",
            "last_name": "Rivera",
            "dob": "1990-02-03",
            "mrn": "MRN-001",
        },
        "insurance": {"payer": "Aetna", "member_id": "MEM-123", "bin": "111111", "pcn": "OLD", "rx_group": "OLD"},
        "diagnosis": {"icd10": "M06.9", "description": "RA"},
        "medication": {"name": "Humira", "dose": "40mg", "frequency": "q2w", "ndc": None},
        "procedure": None,
        "prior_therapies": ["Methotrexate"],
        "labs": {"CRP": "12"},
        "imaging": {},
        "provider": {
            "name": "Dr. Smith",
            "npi": "1234567890",
            "practice": "Clinic",
            "phone": "555-111-2222",
            "fax": "555-111-3333",
        },
    }

    merged = intake._merge_chart(
        existing,
        {
            "patient": {"first_name": "Jamie", "last_name": "", "dob": "1991-04-05"},
            "insurance": {"pcn": "NEWPCN"},
            "medication": {"dose": "80mg"},
            "clinical_support": {"prior_therapies": ["Methotrexate", "Enbrel"], "labs": {"ESR": "42"}},
        },
    )

    assert merged["patient"]["name"] == "Jamie Rivera"
    assert merged["patient"]["last_name"] == "Rivera"
    assert merged["insurance"]["pcn"] == "NEWPCN"
    assert merged["medication"]["dose"] == "80mg"
    assert merged["prior_therapies"] == ["Methotrexate", "Enbrel"]
    assert merged["labs"] == {"ESR": "42"}


def test_merge_chart_initializes_missing_medication_and_imaging():
    merged = intake._merge_chart(
        {
            "patient": {"name": "Alex Rivera", "first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03", "mrn": "MRN-001"},
            "insurance": {"payer": "Aetna", "member_id": "MEM-123", "bin": "111111", "pcn": "OLD", "rx_group": "OLD"},
            "diagnosis": {"icd10": "M06.9", "description": "RA"},
            "medication": None,
            "procedure": None,
            "prior_therapies": [],
            "labs": {},
            "imaging": {},
            "provider": {
                "name": "Dr. Smith",
                "npi": "1234567890",
                "practice": "Clinic",
                "phone": "555-111-2222",
                "fax": "555-111-3333",
            },
        },
        {
            "medication": {"name": "Humira", "dose": "40mg", "frequency": "q2w"},
            "clinical_support": {"imaging": {"MRI": "Completed"}},
        },
    )

    assert merged["medication"]["name"] == "Humira"
    assert merged["imaging"] == {"MRI": "Completed"}


def test_set_if_ignores_blank_values_and_creates_nested_paths():
    payload = {}

    intake._set_if(payload, ["provider", "phone"], " 555-111-2222 ")
    intake._set_if(payload, ["provider", "fax"], " ")
    intake._set_if(payload, ["provider", "name"], None)

    assert payload == {"provider": {"phone": "555-111-2222"}}


@pytest.mark.asyncio
async def test_persist_patient_to_convex_returns_early_when_disabled(monkeypatch, sample_chart):
    monkeypatch.setattr(intake.convex_client, "base_url", "")
    monkeypatch.setattr(intake.convex_client, "deploy_key", "")

    async def fake_mutation(*_args, **_kwargs):
        raise AssertionError("mutation should not be called")

    monkeypatch.setattr(intake.convex_client, "mutation", fake_mutation)

    await intake._persist_patient_to_convex(sample_chart)


@pytest.mark.asyncio
async def test_persist_patient_to_convex_includes_optional_plan_and_procedure(monkeypatch):
    monkeypatch.setattr(intake.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(intake.convex_client, "deploy_key", "dev:test")
    captured: dict[str, object] = {}

    async def fake_mutation(function_name: str, args: dict):
        captured["function_name"] = function_name
        captured["args"] = args
        return "doc_1"

    monkeypatch.setattr(intake.convex_client, "mutation", fake_mutation)

    chart = {
        "patient": {
            "name": "Jane Doe",
            "first_name": "Jane",
            "last_name": "Doe",
            "dob": "1989-02-03",
            "mrn": "MRN-00421",
        },
        "insurance": {
            "payer": "Aetna",
            "member_id": "A12345",
            "bin": "610502",
            "pcn": "ADV",
            "rx_group": "RX100",
            "plan_name": "Gold Plan",
        },
        "diagnosis": {"icd10": "M06.9", "description": "RA"},
        "medication": {"name": "Humira", "ndc": "12345", "dose": "40 mg", "frequency": "q2w"},
        "procedure": {"cpt": "12345", "description": "Procedure"},
        "prior_therapies": [],
        "labs": {},
        "imaging": {},
        "provider": {
            "name": "Dr. Smith",
            "npi": "1234567890",
            "practice": "Clinic",
            "phone": "555-555-0100",
            "fax": "555-555-0200",
        },
    }

    await intake._persist_patient_to_convex(chart)

    assert captured["function_name"] == "patients:upsertByMrn"
    assert captured["args"]["insurance"]["planName"] == "Gold Plan"
    assert captured["args"]["medication"]["ndc"] == "12345"
    assert captured["args"]["procedure"]["cpt"] == "12345"


@pytest.mark.asyncio
async def test_persist_patient_to_convex_logs_when_create_fails(monkeypatch, caplog, sample_chart):
    monkeypatch.setattr(intake.convex_client, "base_url", "https://convex.example")
    monkeypatch.setattr(intake.convex_client, "deploy_key", "dev:test")

    async def fake_mutation(*_args, **_kwargs):
        raise RuntimeError("convex down")

    monkeypatch.setattr(intake.convex_client, "mutation", fake_mutation)

    with caplog.at_level("WARNING", logger="server.routes.intake"):
        await intake._persist_patient_to_convex(sample_chart)

    assert "Failed to persist intake patient to Convex via patients:create" in caplog.text


def test_intake_pdf_returns_502_on_minimax_error(monkeypatch, tmp_path):
    client = TestClient(app)
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(intake, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(
        intake,
        "extract_pdf_to_pa_fields",
        lambda _path: (_ for _ in ()).throw(MiniMaxClientError("upload failed")),
    )

    response = client.post(
        "/api/intake/pdf",
        files={"file": ("chart.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )

    assert response.status_code == 502
    assert "MiniMax extraction failed" in response.json()["detail"]


def test_intake_pdf_returns_422_on_generic_parse_error(monkeypatch, tmp_path):
    client = TestClient(app)
    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(intake, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(
        intake,
        "extract_pdf_to_pa_fields",
        lambda _path: (_ for _ in ()).throw(RuntimeError("bad parse")),
    )

    response = client.post(
        "/api/intake/pdf",
        files={"file": ("chart.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )

    assert response.status_code == 422
    assert "Failed to parse intake PDF: bad parse" == response.json()["detail"]


def test_intake_pdf_updates_existing_patient(monkeypatch, tmp_path):
    client = TestClient(app)
    charts_dir = tmp_path / "charts"
    uploads_dir = tmp_path / "uploads"
    charts_dir.mkdir()
    monkeypatch.setattr(intake, "CHARTS_DIR", charts_dir)
    monkeypatch.setattr(intake, "UPLOADS_DIR", uploads_dir)
    existing_chart = {
        "patient": {
            "name": "Alex Rivera",
            "first_name": "Alex",
            "last_name": "Rivera",
            "dob": "1990-02-03",
            "mrn": "MRN-001",
        },
        "insurance": {"payer": "Aetna", "member_id": "MEM-123", "bin": "111111", "pcn": "OLD", "rx_group": "OLD"},
        "diagnosis": {"icd10": "M06.9", "description": "RA"},
        "medication": {"name": "Humira", "dose": "40mg", "frequency": "q2w", "ndc": None},
        "procedure": None,
        "prior_therapies": [],
        "labs": {},
        "imaging": {},
        "provider": {
            "name": "Dr. Smith",
            "npi": "1234567890",
            "practice": "Clinic",
            "phone": "555-111-2222",
            "fax": "555-111-3333",
        },
    }
    (charts_dir / "MRN-001.json").write_text(json.dumps(existing_chart))

    monkeypatch.setattr(
        intake,
        "extract_pdf_to_pa_fields",
        lambda _pdf: {
            "patient": {"first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03"},
            "insurance": {"member_id": "MEM-123", "pcn": "NEWPCN"},
            "diagnosis": {},
            "medication": {"dose": "80mg"},
            "provider": {},
            "clinical_support": {},
            "missing_fields": [],
        },
    )
    monkeypatch.setattr(intake, "save_extraction", lambda mrn, payload: tmp_path / f"{mrn}.json")

    async def fake_persist(_chart):
        return None

    async def fake_dispatch(_mrn: str):
        return {}

    monkeypatch.setattr(intake, "_persist_patient_to_convex", fake_persist)
    monkeypatch.setattr(intake.orchestrator, "dispatch_full_flow", fake_dispatch)

    response = client.post(
        "/api/intake/pdf",
        files={"file": ("chart.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )

    payload = response.json()
    assert response.status_code == 200
    assert payload["data"]["patient_created"] is False
    assert payload["data"]["patient_updated"] is True
    saved = json.loads((charts_dir / "MRN-001.json").read_text())
    assert saved["insurance"]["pcn"] == "NEWPCN"
    assert saved["medication"]["dose"] == "80mg"
