from pathlib import Path
from fastapi.testclient import TestClient
import json

from server.config import settings
from server.main import app

client = TestClient(app)


def test_health():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"


def test_root_health_alias():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"


def test_protected_route_requires_api_key_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "PRIORFLOW_API_KEY", "test-key")
    resp = client.get("/api/patients")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Missing X-API-Key header"


def test_protected_route_accepts_valid_api_key(monkeypatch):
    monkeypatch.setattr(settings, "PRIORFLOW_API_KEY", "test-key")
    resp = client.get("/api/patients", headers={"X-API-Key": "test-key"})
    assert resp.status_code == 200


def test_list_patients():
    resp = client.get("/api/patients")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(item.get("patient", {}).get("mrn") == "MRN-00421" or item.get("mrn") == "MRN-00421" for item in data)


def test_get_patient_fixture():
    resp = client.get("/api/patients/MRN-00421")
    assert resp.status_code == 200
    data = resp.json()
    # Should contain MRN either at root or under patient
    assert data.get("mrn") == "MRN-00421" or data.get("patient", {}).get("mrn") == "MRN-00421"


def test_memory_insights_route_uses_local_fallback(monkeypatch, tmp_path):
    import tools.memory_client as memory_client

    monkeypatch.setattr(memory_client, "MEMORY_DIR", tmp_path)
    monkeypatch.delenv("SUPERMEMORY_API_KEY", raising=False)
    memory_client._cache.clear()

    policy_ref = memory_client.store_policy_rules(
        payer="Aetna",
        medication="Humira",
        policy_payload={
            "policy_version_hash": "route123hash",
            "criteria": [{"criterion_id": "criterion_1", "criterion": "Humira requires prior auth."}],
        },
    )
    memory_client.store_pa_outcome(
        mrn="MRN-00421",
        payer="Aetna",
        medication="Humira 40mg",
        status="submitted",
        justification="Clinical justification",
        policy_rules_ref=policy_ref,
        confidence_score=0.81,
        review_fields=[],
    )

    resp = client.get("/api/memory/insights/MRN-00421?payer=Aetna&medication=Humira")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert payload["data"]["source"] == "local"
    assert payload["data"]["policy_rules_ref"] == policy_ref


def test_list_patients_falls_back_to_local_when_convex_enabled_and_query_fails(monkeypatch):
    import server.routes.patients as patients

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            raise RuntimeError("convex unavailable")

    monkeypatch.setattr(patients, "convex_client", FakeConvexClient())

    resp = client.get("/api/patients")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(item.get("patient", {}).get("mrn") == "MRN-00421" for item in data)


def test_get_patient_returns_404_when_convex_enabled_and_not_found(monkeypatch):
    import server.routes.patients as patients

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            return None

    monkeypatch.setattr(patients, "convex_client", FakeConvexClient())

    resp = client.get("/api/patients/MRN-00421")
    assert resp.status_code == 404


def test_get_patient_falls_back_to_local_when_convex_query_fails(monkeypatch):
    import server.routes.patients as patients

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            raise RuntimeError("convex unavailable")

    monkeypatch.setattr(patients, "convex_client", FakeConvexClient())

    resp = client.get("/api/patients/MRN-00421")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("patient", {}).get("mrn") == "MRN-00421"


def test_get_eligibility_fixture():
    resp = client.get("/api/eligibility/MRN-00421")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) > 0


def test_list_eligibility_reads_convex_when_enabled(monkeypatch):
    import server.routes.eligibility as eligibility

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            assert function_name == "eligibilityChecks:list"
            return [
                {
                    "mrn": "MRN-00421",
                    "portal": "stedi",
                    "payer": "Aetna",
                    "coverageActive": True,
                    "paRequired": True,
                    "checkedAt": 1740787200000,
                }
            ]

    monkeypatch.setattr(eligibility, "convex_client", FakeConvexClient())

    resp = client.get("/api/eligibility")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["mrn"] == "MRN-00421"


def test_get_eligibility_skips_fixture_when_convex_enabled(monkeypatch, tmp_path):
    import server.routes.eligibility as eligibility

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            return []

    monkeypatch.setattr(eligibility, "convex_client", FakeConvexClient())
    monkeypatch.setattr(eligibility, "OUTPUT_DIR", tmp_path)

    resp = client.get("/api/eligibility/MRN-00421")
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_eligibility_falls_back_when_convex_query_fails(monkeypatch):
    import server.routes.eligibility as eligibility

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            raise RuntimeError("convex unavailable")

    monkeypatch.setattr(eligibility, "convex_client", FakeConvexClient())

    resp = client.get("/api/eligibility")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) > 0


def test_get_eligibility_falls_back_when_convex_query_fails(monkeypatch, tmp_path):
    import server.routes.eligibility as eligibility

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            raise RuntimeError("convex unavailable")

    monkeypatch.setattr(eligibility, "convex_client", FakeConvexClient())
    monkeypatch.setattr(eligibility, "OUTPUT_DIR", tmp_path)

    resp = client.get("/api/eligibility/MRN-00421")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 1


def test_pa_list_fixture():
    resp = client.get("/api/pa")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_pa_list_merges_local_and_convex_results(monkeypatch, tmp_path):
    import server.routes.pa_requests as pa_requests

    local_payload = {
        "mrn": "MRN-LOCAL",
        "portal": "covermymeds",
        "medication_or_procedure": "Humira 40mg",
        "status": "pending",
        "fields_filled": [],
        "gaps_detected": [],
        "created_at": "2026-03-01T00:00:00+00:00",
        "updated_at": "2026-03-01T00:00:00+00:00",
    }
    with open(tmp_path / "pa_submission_MRN-LOCAL.json", "w") as f:
        json.dump(local_payload, f)

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            assert function_name == "paRequests:list"
            return [
                {
                    "mrn": "MRN-REMOTE",
                    "portal": "covermymeds",
                    "medicationOrProcedure": "Stelara 45mg",
                    "status": "submitted",
                    "fieldsFilled": [],
                    "gapsDetected": [],
                    "createdAt": 1740787200000,
                    "updatedAt": 1740787200000,
                }
            ]

    monkeypatch.setattr(pa_requests, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pa_requests, "convex_client", FakeConvexClient())

    resp = client.get("/api/pa")
    assert resp.status_code == 200
    data = resp.json()
    mrns = {item.get("mrn") for item in data}
    assert "MRN-LOCAL" in mrns
    assert "MRN-REMOTE" in mrns


def test_agents_runs_fixture():
    resp = client.get("/api/agents/runs")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_run_polling_endpoint_not_found():
    resp = client.get("/api/agents/runs/does-not-exist")
    assert resp.status_code == 404


def test_trigger_eligibility_requires_live_env(monkeypatch):
    monkeypatch.delenv("BROWSER_USE_API_KEY", raising=False)
    monkeypatch.delenv("STEDI_EMAIL", raising=False)
    monkeypatch.delenv("STEDI_PASSWORD", raising=False)
    resp = client.post(
        "/api/eligibility/check",
        json={"mrn": "MRN-00421", "portal": "stedi"},
    )
    assert resp.status_code == 400
    assert "Missing required environment variables" in resp.json().get("detail", "")


def test_intake_pdf_creates_patient_and_starts_flow(monkeypatch, tmp_path):
    import server.routes.intake as intake

    monkeypatch.setattr(intake, "CHARTS_DIR", tmp_path / "charts")
    monkeypatch.setattr(intake, "UPLOADS_DIR", tmp_path / "uploads")

    def fake_extract(_pdf_path):
        return {
            "patient": {"first_name": "Alex", "last_name": "Rivera", "dob": "1990-02-03", "gender": "Female"},
            "insurance": {"payer": "Aetna", "member_id": "M-123", "bin": "123456", "pcn": "ADV", "rx_group": "RX1"},
            "diagnosis": {"icd10": "M06.9", "description": "Rheumatoid arthritis"},
            "medication": {"name": "Humira", "dose": "40mg", "frequency": "q2w", "quantity": "1", "days_supply": "30", "dosage_form": "Kit"},
            "provider": {"name": "Dr. Smith", "npi": "1234567890", "phone": "5551112222", "fax": "5551113333"},
            "clinical_support": {"prior_therapies": [], "labs": {}, "imaging": {}},
            "confidence": {},
            "missing_fields": [],
            "source": {"minimax_file_id": "file_1", "extracted_at": "2026-01-01T00:00:00Z"},
        }

    started: dict[str, str] = {}

    async def fake_dispatch(mrn: str):
        started["mrn"] = mrn
        return {"eligibility_run_id": "x", "pa_run_id": "y", "status_run_id": "z", "pa_required": True}

    monkeypatch.setattr(intake, "extract_pdf_to_pa_fields", fake_extract)
    monkeypatch.setattr(intake, "save_extraction", lambda mrn, payload: Path(tmp_path / f"{mrn}.json"))
    monkeypatch.setattr(intake.orchestrator, "dispatch_full_flow", fake_dispatch)

    resp = client.post(
        "/api/intake/pdf",
        files={"file": ("chart.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["success"] is True
    assert payload["data"]["flow_started"] is True
    assert payload["data"]["mrn"].startswith("MRN-")
    assert started["mrn"] == payload["data"]["mrn"]


def test_intake_pdf_rejects_non_pdf():
    resp = client.post(
        "/api/intake/pdf",
        files={"file": ("chart.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400


def test_agentmail_webhook_optional_secret_accepts(monkeypatch):
    monkeypatch.setattr(settings, "AGENTMAIL_WEBHOOK_SECRET", "")
    resp = client.post("/api/webhooks/agentmail", json={})
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"


def test_agentmail_webhook_rejects_without_secret_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "AGENTMAIL_WEBHOOK_SECRET", "test-webhook-secret")
    resp = client.post("/api/webhooks/agentmail", json={})
    assert resp.status_code == 403


def test_agentmail_webhook_accepts_valid_secret_header(monkeypatch):
    monkeypatch.setattr(settings, "AGENTMAIL_WEBHOOK_SECRET", "test-webhook-secret")
    resp = client.post(
        "/api/webhooks/agentmail",
        json={},
        headers={"X-Priorflow-Webhook-Secret": "test-webhook-secret"},
    )
    assert resp.status_code == 200
