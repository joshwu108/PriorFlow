"""Tests for the EHR integration v1 endpoint."""

import json
import pytest
from fastapi.testclient import TestClient

from server.main import app
from server.services import orchestrator
import server.routes.ehr_integration as ehr_mod

client = TestClient(app)

VALID_PAYLOAD = {
    "patient": {
        "first_name": "Maria",
        "last_name": "Santos",
        "date_of_birth": "1972-03-15",
        "member_id": "UHC-9928374",
    },
    "clinical": {
        "diagnosis_codes": ["C50.911"],
        "procedure_codes": ["J9271"],
    },
    "provider": {"npi": "1234567890"},
    "payer": {"name": "UnitedHealthcare", "portal": "mock"},
}


def test_create_pa_request_returns_201(monkeypatch, tmp_path):
    monkeypatch.setattr(ehr_mod, "CHARTS_DIR", tmp_path)
    orchestrator._pa_results.clear()

    resp = client.post("/api/v1/pa-requests", json=VALID_PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "queued"
    assert "workflow_id" in body
    assert body["tracking_url"].startswith("/api/v1/pa-requests/")

    orchestrator._pa_results.clear()


def test_create_pa_request_persists_chart(monkeypatch, tmp_path):
    monkeypatch.setattr(ehr_mod, "CHARTS_DIR", tmp_path)
    orchestrator._pa_results.clear()

    resp = client.post("/api/v1/pa-requests", json=VALID_PAYLOAD)
    assert resp.status_code == 201

    chart_file = tmp_path / "MRN-28374.json"
    assert chart_file.exists()
    chart = json.loads(chart_file.read_text())
    assert chart["patient"]["first_name"] == "Maria"
    assert chart["patient"]["last_name"] == "Santos"
    assert chart["diagnosis"]["icd10"] == "C50.911"
    assert chart["provider"]["npi"] == "1234567890"

    orchestrator._pa_results.clear()


def test_422_for_empty_diagnosis_codes():
    payload = {**VALID_PAYLOAD, "clinical": {"diagnosis_codes": [], "procedure_codes": []}}
    resp = client.post("/api/v1/pa-requests", json=payload)
    assert resp.status_code == 422
    assert "diagnosis code" in resp.json()["detail"].lower()


def test_422_for_missing_required_fields():
    resp = client.post("/api/v1/pa-requests", json={"patient": {"first_name": "X"}})
    assert resp.status_code == 422


def test_409_for_duplicate_submission(monkeypatch, tmp_path):
    monkeypatch.setattr(ehr_mod, "CHARTS_DIR", tmp_path)
    # Pre-populate an active PA for this MRN+portal
    orchestrator._pa_results["MRN-28374"] = {
        "mrn": "MRN-28374",
        "portal": "mock",
        "status": "submitted",
    }

    resp = client.post("/api/v1/pa-requests", json=VALID_PAYLOAD)
    assert resp.status_code == 409
    assert "already exists" in resp.json()["detail"]

    orchestrator._pa_results.clear()


def test_webhook_url_stored(monkeypatch, tmp_path):
    monkeypatch.setattr(ehr_mod, "CHARTS_DIR", tmp_path)
    orchestrator._pa_results.clear()
    ehr_mod._webhook_urls.clear()

    payload = {**VALID_PAYLOAD, "webhook_url": "https://ehr.example.com/hook"}
    resp = client.post("/api/v1/pa-requests", json=payload)
    assert resp.status_code == 201

    run_id = resp.json()["workflow_id"]
    assert ehr_mod.get_webhook_url(run_id) == "https://ehr.example.com/hook"

    orchestrator._pa_results.clear()
    ehr_mod._webhook_urls.clear()


def test_pa_submit_409_duplicate(monkeypatch):
    orchestrator._pa_results["MRN-DUP"] = {
        "mrn": "MRN-DUP",
        "portal": "covermymeds",
        "status": "pending",
    }

    resp = client.post(
        "/api/pa/submit",
        json={"mrn": "MRN-DUP", "portal": "covermymeds"},
    )
    assert resp.status_code == 409

    orchestrator._pa_results.clear()
