import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import server.routes.agents as agent_routes
import server.routes.eligibility as eligibility_routes
import server.routes.pa_requests as pa_routes
import server.routes.patients as patient_routes
from server.main import app
from server.services import orchestrator
from shared.models import PatientChart, Portal, TriggerEligibilityRequest, TriggerPARequest, TriggerStatusCheckRequest


@pytest.mark.asyncio
async def test_list_agent_runs_marks_finished_task_as_failed(monkeypatch):
    monkeypatch.setattr(orchestrator, "_run_states", {})
    monkeypatch.setattr(orchestrator, "_running_tasks", {})
    run_id = "agent-run-failed"
    orchestrator._run_states[run_id] = {
        "run_id": run_id,
        "agent_type": "eligibility",
        "mrn": "MRN-001",
        "portal": "stedi",
        "status": "started",
    }

    async def _boom():
        raise RuntimeError("agent exploded")

    task = asyncio.create_task(_boom())
    with pytest.raises(RuntimeError):
        await task
    orchestrator._running_tasks[run_id] = task
    monkeypatch.setattr(agent_routes, "convex_client", SimpleNamespace(enabled=False))

    results = await agent_routes.list_agent_runs(type="eligibility")

    assert len(results) == 1
    assert results[0]["status"] == "failed"
    assert "agent exploded" in results[0]["error_message"]


@pytest.mark.asyncio
async def test_list_agent_runs_merges_convex_results_without_duplicates(monkeypatch):
    monkeypatch.setattr(orchestrator, "_run_states", {})
    monkeypatch.setattr(orchestrator, "_running_tasks", {})

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "agentRuns:list"
            return [
                {"runId": "remote-only", "mrn": "MRN-002"},
                {"runId": "duplicate", "mrn": "MRN-003"},
            ]

    orchestrator._run_states["duplicate"] = {
        "run_id": "duplicate",
        "agent_type": "eligibility",
        "mrn": "MRN-003",
        "portal": "stedi",
        "status": "started",
    }
    monkeypatch.setattr(agent_routes, "convex_client", FakeConvexClient())

    results = await agent_routes.list_agent_runs()

    run_ids = {item.get("run_id") or item.get("runId") for item in results}
    assert run_ids == {"duplicate", "remote-only"}


@pytest.mark.asyncio
async def test_list_agent_runs_logs_convex_failure_and_applies_mrn_filter(monkeypatch, caplog):
    monkeypatch.setattr(orchestrator, "_run_states", {
        "one": {"run_id": "one", "mrn": "MRN-001", "status": "started", "agent_type": "eligibility"}
    })
    monkeypatch.setattr(orchestrator, "_running_tasks", {})

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            raise RuntimeError("convex down")

    monkeypatch.setattr(agent_routes, "convex_client", FakeConvexClient())

    with caplog.at_level("WARNING", logger="server.routes.agents"):
        results = await agent_routes.list_agent_runs(mrn="MRN-404")

    assert results == []
    assert "Convex query failed for agentRuns:list" in caplog.text


@pytest.mark.asyncio
async def test_get_agent_run_falls_back_to_convex(monkeypatch):
    async def fake_status(_run_id: str):
        return None

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "agentRuns:getByRunId"
            assert args == {"runId": "remote-run"}
            return {"runId": "remote-run", "mrn": "MRN-004"}

    monkeypatch.setattr(orchestrator, "get_run_status", fake_status)
    monkeypatch.setattr(agent_routes, "convex_client", FakeConvexClient())

    result = await agent_routes.get_agent_run("remote-run")

    assert result["runId"] == "remote-run"


@pytest.mark.asyncio
async def test_get_agent_run_returns_in_memory_status(monkeypatch):
    async def fake_status(_run_id: str):
        return {"run_id": "in-memory", "status": "completed"}

    monkeypatch.setattr(orchestrator, "get_run_status", fake_status)

    result = await agent_routes.get_agent_run("in-memory")

    assert result["status"] == "completed"


@pytest.mark.asyncio
async def test_get_agent_run_handles_convex_error(monkeypatch):
    async def fake_status(_run_id: str):
        return None

    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            raise RuntimeError("convex down")

    monkeypatch.setattr(orchestrator, "get_run_status", fake_status)
    monkeypatch.setattr(agent_routes, "convex_client", FakeConvexClient())

    with pytest.raises(HTTPException, match="Run missing not found"):
        await agent_routes.get_agent_run("missing")


@pytest.mark.asyncio
async def test_download_agent_gif_validates_and_returns_file(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_routes, "OUTPUT_DIR", tmp_path)
    gif_path = tmp_path / "trace.gif"
    gif_path.write_bytes(b"GIF89a")

    response = await agent_routes.download_agent_gif("trace.gif")
    assert response.media_type == "image/gif"
    assert response.path == gif_path

    with pytest.raises(HTTPException, match="Only .gif files supported"):
        await agent_routes.download_agent_gif("trace.txt")

    with pytest.raises(HTTPException, match="not found"):
        await agent_routes.download_agent_gif("missing.gif")


@pytest.mark.asyncio
async def test_trigger_eligibility_dispatches_when_env_present(monkeypatch):
    monkeypatch.setenv("BROWSER_USE_API_KEY", "test-key")
    monkeypatch.setenv("STEDI_EMAIL", "stedi@example.com")
    monkeypatch.setenv("STEDI_PASSWORD", "secret")

    async def fake_dispatch(mrn: str, portal: Portal):
        assert portal == Portal.STEDI
        return "elig-run-1"

    monkeypatch.setattr(eligibility_routes.orchestrator, "dispatch_eligibility", fake_dispatch)

    response = await eligibility_routes.trigger_eligibility_check(
        TriggerEligibilityRequest(mrn="MRN-001", portal=Portal.STEDI)
    )

    assert response.success is True
    assert response.data == {"run_id": "elig-run-1", "mrn": "MRN-001"}


def test_load_local_eligibility_results_skips_bad_files(monkeypatch, tmp_path):
    outputs = tmp_path / "output"
    fixtures = tmp_path / "fixtures"
    outputs.mkdir()
    fixtures.mkdir()

    (outputs / "eligibility_bad.json").write_text("not json")
    (fixtures / "eligibility_sample.json").write_text(
        json.dumps({"mrn": "MRN-00421", "payer": "Aetna"})
    )

    monkeypatch.setattr(eligibility_routes, "OUTPUT_DIR", outputs)
    monkeypatch.setattr(eligibility_routes, "FIXTURES_DIR", fixtures)

    results = eligibility_routes._load_local_eligibility_results()

    assert results == [{"mrn": "MRN-00421", "payer": "Aetna"}]


def test_load_local_eligibility_results_returns_empty_without_fixture(monkeypatch, tmp_path):
    outputs = tmp_path / "output"
    fixtures = tmp_path / "fixtures"
    outputs.mkdir()
    fixtures.mkdir()

    monkeypatch.setattr(eligibility_routes, "OUTPUT_DIR", outputs)
    monkeypatch.setattr(eligibility_routes, "FIXTURES_DIR", fixtures)

    assert eligibility_routes._load_local_eligibility_results() == []
    assert eligibility_routes._load_local_eligibility_for_mrn("MRN-UNKNOWN") == []


@pytest.mark.asyncio
async def test_get_eligibility_returns_convex_match(monkeypatch):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "eligibilityChecks:getByMrn"
            return [{"mrn": "MRN-001"}]

    monkeypatch.setattr(eligibility_routes, "convex_client", FakeConvexClient())

    assert await eligibility_routes.get_eligibility("MRN-001") == [{"mrn": "MRN-001"}]


@pytest.mark.asyncio
async def test_trigger_pa_submission_returns_run_id(monkeypatch):
    async def fake_dispatch(mrn: str, portal: Portal):
        assert portal == Portal.COVERMYMEDS
        return "pa-run-1"

    monkeypatch.setattr(pa_routes.orchestrator, "dispatch_pa_submission", fake_dispatch)

    response = await pa_routes.trigger_pa_submission(
        TriggerPARequest(mrn="MRN-001", portal=Portal.COVERMYMEDS)
    )

    assert response.success is True
    assert response.data == {"run_id": "pa-run-1", "mrn": "MRN-001"}


@pytest.mark.asyncio
async def test_trigger_status_check_returns_run_id(monkeypatch):
    async def fake_dispatch(mrn: str, portal: Portal | None):
        assert portal == Portal.COVERMYMEDS
        return "status-run-1"

    monkeypatch.setattr(pa_routes.orchestrator, "dispatch_status_check", fake_dispatch)

    response = await pa_routes.trigger_status_check(
        TriggerStatusCheckRequest(mrn="MRN-001", portal=Portal.COVERMYMEDS)
    )

    assert response.success is True
    assert response.data == {"run_id": "status-run-1", "mrn": "MRN-001"}


@pytest.mark.asyncio
async def test_get_pa_request_reads_fixture_when_convex_disabled(monkeypatch, tmp_path):
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr(pa_routes, "FIXTURES_DIR", tmp_path)
    (tmp_path / "pa_submission_sample.json").write_text(
        json.dumps({"id": "fixture-pa", "mrn": "MRN-001"})
    )

    result = await pa_routes.get_pa_request("fixture-pa")

    assert result["mrn"] == "MRN-001"


@pytest.mark.asyncio
async def test_list_pa_requests_uses_fixture_when_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(orchestrator, "_pa_results", {})
    monkeypatch.setattr(pa_routes, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(pa_routes, "FIXTURES_DIR", tmp_path / "fixtures")
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))
    pa_routes.FIXTURES_DIR.mkdir()
    pa_routes.OUTPUT_DIR.mkdir()
    (pa_routes.FIXTURES_DIR / "pa_submission_sample.json").write_text(
        json.dumps({"mrn": "MRN-FIXTURE", "portal": "covermymeds", "status": "submitted"})
    )

    results = await pa_routes.list_pa_requests()

    assert results == [{"mrn": "MRN-FIXTURE", "portal": "covermymeds", "status": "submitted"}]


@pytest.mark.asyncio
async def test_list_pa_requests_filters_and_logs_bad_local_files(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(orchestrator, "_pa_results", {"one": {"mrn": "MRN-001", "portal": "covermymeds", "status": "submitted"}})
    monkeypatch.setattr(pa_routes, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))
    (tmp_path / "pa_submission_bad.json").write_text("not json")
    (tmp_path / "pa_submission_MRN-002.json").write_text(
        json.dumps({"mrn": "MRN-001", "portal": "covermymeds", "status": "submitted"})
    )

    with caplog.at_level("WARNING", logger="server.routes.pa_requests"):
        results = await pa_routes.list_pa_requests(mrn="MRN-001", status="submitted")

    assert results == [{"mrn": "MRN-001", "portal": "covermymeds", "status": "submitted"}]
    assert "Failed to read" in caplog.text


@pytest.mark.asyncio
async def test_list_pa_requests_filter_excludes_non_matching_items(monkeypatch, tmp_path):
    monkeypatch.setattr(orchestrator, "_pa_results", {
        "one": {"mrn": "MRN-001", "portal": "covermymeds", "status": "submitted"},
        "two": {"mrn": "MRN-002", "portal": "covermymeds", "status": "approved"},
    })
    monkeypatch.setattr(pa_routes, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))

    results = await pa_routes.list_pa_requests(mrn="MRN-404", status="denied")

    assert results == []


@pytest.mark.asyncio
async def test_list_pa_requests_filter_excludes_status_mismatch(monkeypatch, tmp_path):
    monkeypatch.setattr(orchestrator, "_pa_results", {
        "one": {"mrn": "MRN-001", "portal": "covermymeds", "status": "submitted"},
    })
    monkeypatch.setattr(pa_routes, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))

    results = await pa_routes.list_pa_requests(mrn="MRN-001", status="approved")

    assert results == []


@pytest.mark.asyncio
async def test_list_pa_requests_logs_convex_failure(monkeypatch, tmp_path, caplog):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            raise RuntimeError("convex down")

    monkeypatch.setattr(orchestrator, "_pa_results", {})
    monkeypatch.setattr(pa_routes, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pa_routes, "convex_client", FakeConvexClient())

    with caplog.at_level("WARNING", logger="server.routes.pa_requests"):
        results = await pa_routes.list_pa_requests()

    assert results == []
    assert "Convex query failed for paRequests" in caplog.text


@pytest.mark.asyncio
async def test_get_pa_request_returns_convex_match(monkeypatch):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            return [{"_id": "convex-id", "mrn": "MRN-001"}]

    monkeypatch.setattr(pa_routes, "convex_client", FakeConvexClient())

    result = await pa_routes.get_pa_request("convex-id")

    assert result["mrn"] == "MRN-001"


@pytest.mark.asyncio
async def test_get_pa_request_raises_when_convex_enabled_and_missing(monkeypatch):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "paRequests:list"
            return []

    monkeypatch.setattr(pa_routes, "convex_client", FakeConvexClient())

    with pytest.raises(HTTPException, match="not found"):
        await pa_routes.get_pa_request("missing")


@pytest.mark.asyncio
async def test_get_pa_request_logs_convex_failure_before_404(monkeypatch, caplog):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            raise RuntimeError("convex down")

    monkeypatch.setattr(pa_routes, "convex_client", FakeConvexClient())

    with caplog.at_level("WARNING", logger="server.routes.pa_requests"):
        with pytest.raises(HTTPException, match="not found"):
            await pa_routes.get_pa_request("missing")

    assert "Convex query failed for paRequests:list" in caplog.text


@pytest.mark.asyncio
async def test_get_pa_request_raises_404_when_fixture_id_mismatches(monkeypatch, tmp_path):
    monkeypatch.setattr(pa_routes, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr(pa_routes, "FIXTURES_DIR", tmp_path)
    (tmp_path / "pa_submission_sample.json").write_text(json.dumps({"id": "other-id"}))

    with pytest.raises(HTTPException, match="PA request missing not found"):
        await pa_routes.get_pa_request("missing")


@pytest.mark.asyncio
async def test_get_pa_emails_returns_history(monkeypatch):
    monkeypatch.setattr(
        "tools.alert_sender.get_pa_email_history",
        lambda mrn: [{"mrn": mrn, "subject": "Approval received"}],
    )

    response = await pa_routes.get_pa_emails("MRN-001")

    assert response.success is True
    assert response.data["count"] == 1
    assert response.data["emails"][0]["subject"] == "Approval received"


def test_chart_to_convex_args_omits_none_optionals(sample_chart):
    sample_chart["insurance"]["plan_name"] = None
    sample_chart["medication"]["ndc"] = None
    chart = PatientChart(**sample_chart)

    args = patient_routes._chart_to_convex_args(chart)

    assert "planName" not in args["insurance"]
    assert "ndc" not in args["medication"]
    assert "procedure" not in args


def test_chart_to_convex_args_includes_optional_fields(sample_chart):
    sample_chart["insurance"]["plan_name"] = "Gold Plan"
    sample_chart["medication"]["ndc"] = "12345"
    sample_chart["procedure"] = {"cpt": "76543", "description": "Procedure"}
    chart = PatientChart(**sample_chart)

    args = patient_routes._chart_to_convex_args(chart)

    assert args["insurance"]["planName"] == "Gold Plan"
    assert args["medication"]["ndc"] == "12345"
    assert args["procedure"]["cpt"] == "76543"


def test_chart_to_convex_args_drops_missing_medication(sample_chart):
    sample_chart["medication"] = None
    chart = PatientChart(**sample_chart)

    args = patient_routes._chart_to_convex_args(chart)

    assert "medication" not in args


def test_load_chart_file_raises_404_when_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(patient_routes, "DATA_DIR", tmp_path)

    with pytest.raises(HTTPException, match="Patient MRN-404 not found"):
        patient_routes._load_chart_file("MRN-404")


@pytest.mark.asyncio
async def test_get_patient_returns_convex_match(monkeypatch):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "patients:getByMrn"
            return {"mrn": "MRN-001"}

    monkeypatch.setattr(patient_routes, "convex_client", FakeConvexClient())

    result = await patient_routes.get_patient("MRN-001")

    assert result["mrn"] == "MRN-001"


@pytest.mark.asyncio
async def test_create_patient_falls_back_to_create_mutation(monkeypatch, tmp_path, sample_chart):
    chart = PatientChart(**sample_chart)
    calls: list[str] = []

    class FakeConvexClient:
        enabled = True

        async def mutation(self, function_name, args=None):
            calls.append(function_name)
            if function_name == "patients:upsertByMrn":
                raise RuntimeError("upsert unavailable")
            return "doc_1"

    monkeypatch.setattr(patient_routes, "DATA_DIR", tmp_path)
    monkeypatch.setattr(patient_routes, "convex_client", FakeConvexClient())

    response = await patient_routes.create_patient(chart)

    assert response.success is True
    assert calls == ["patients:upsertByMrn", "patients:create"]
    assert (tmp_path / f"{chart.patient.mrn}.json").exists()


@pytest.mark.asyncio
async def test_create_patient_logs_when_both_mutations_fail(monkeypatch, tmp_path, sample_chart, caplog):
    chart = PatientChart(**sample_chart)

    class FakeConvexClient:
        enabled = True

        async def mutation(self, function_name, args=None):
            raise RuntimeError(f"{function_name} failed")

    monkeypatch.setattr(patient_routes, "DATA_DIR", tmp_path)
    monkeypatch.setattr(patient_routes, "convex_client", FakeConvexClient())

    with caplog.at_level("WARNING", logger="server.routes.patients"):
        response = await patient_routes.create_patient(chart)

    assert response.success is True
    assert "Convex mutation failed for patients:create" in caplog.text


def test_memory_insights_route_returns_api_response(monkeypatch):
    client = TestClient(app)

    monkeypatch.setattr(
        "tools.memory_client.get_memory_insights",
        lambda **kwargs: {
            "payer_insights": [{"payer": kwargs["payer"]}],
            "patient_history": [{"mrn": kwargs["mrn"]}],
            "successful_patterns": [],
            "memory_enabled": False,
        },
    )

    response = client.get(
        "/api/memory/insights/MRN-001",
        params={"payer": "Aetna", "medication": "Humira"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["payer_insights"][0]["payer"] == "Aetna"
