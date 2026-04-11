"""
Unit tests for orchestrator internal helper functions.

Coverage:
  • _is_live_execution logic per agent type
  • _artifact_path_for mapping
  • _artifact_written_after_start timestamp comparison
  • _log_step appends to run state
  • _lookup_patient_name from chart file
  • _read_pa_required from eligibility output
  • _write_fixture_output copies fixtures
"""

import json
import logging
import pytest
from datetime import datetime, UTC
from pathlib import Path

from server.services import orchestrator
from shared.models import AgentType, Portal


# ──────────────────────────────────────────────────────────────────────────────
# _is_live_execution
# ────────────────────────────────────────────────────────��─────────────────────


class TestIsLiveExecution:
    def test_eligibility_always_live(self, monkeypatch):
        monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", False)
        assert orchestrator._is_live_execution(AgentType.ELIGIBILITY) is True

    def test_pa_filler_respects_flag_off(self, monkeypatch):
        monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", False)
        assert orchestrator._is_live_execution(AgentType.PA_FORM_FILLER) is False

    def test_pa_filler_respects_flag_on(self, monkeypatch):
        monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", True)
        assert orchestrator._is_live_execution(AgentType.PA_FORM_FILLER) is True

    def test_status_monitor_respects_flag_off(self, monkeypatch):
        monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", False)
        assert orchestrator._is_live_execution(AgentType.STATUS_MONITOR) is False

    def test_status_monitor_respects_flag_on(self, monkeypatch):
        monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", True)
        assert orchestrator._is_live_execution(AgentType.STATUS_MONITOR) is True


# ──────────────────────────────────────────────────────────────────────────────
# _artifact_path_for
# ──────────────────────────────────────────────────────────────────────────────


class TestArtifactPathFor:
    def test_eligibility_path(self):
        path = orchestrator._artifact_path_for(AgentType.ELIGIBILITY, "MRN-001")
        assert path is not None
        assert "eligibility_MRN-001.json" in str(path)

    def test_pa_filler_path(self):
        path = orchestrator._artifact_path_for(AgentType.PA_FORM_FILLER, "MRN-001")
        assert path is not None
        assert "pa_submission_MRN-001.json" in str(path)

    def test_status_monitor_path(self):
        path = orchestrator._artifact_path_for(AgentType.STATUS_MONITOR, "MRN-001")
        assert path is not None
        assert "status_MRN-001.json" in str(path)


# ──────────────────────────────────────────────────────────────────────────────
# _artifact_written_after_start
# ──────────────────────────────────────────────────────────────────────────────


class TestArtifactWrittenAfterStart:
    def test_returns_true_when_artifact_is_newer(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        # Create artifact file
        artifact = tmp_path / "eligibility_MRN-001.json"
        artifact.write_text("{}")

        run_state = {
            "agent_type": "eligibility",
            "mrn": "MRN-001",
            "started_at": datetime(2020, 1, 1, tzinfo=UTC).isoformat(),
        }
        assert orchestrator._artifact_written_after_start(run_state) is True

    def test_returns_false_when_no_artifact(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        run_state = {
            "agent_type": "eligibility",
            "mrn": "MRN-MISSING",
            "started_at": datetime.now(UTC).isoformat(),
        }
        assert orchestrator._artifact_written_after_start(run_state) is False

    def test_returns_false_on_invalid_state(self):
        assert orchestrator._artifact_written_after_start({}) is False
        assert orchestrator._artifact_written_after_start({"agent_type": "bad"}) is False


# ──────────────────────────────────────────────────────────────────────────────
# _log_step
# ──────────────────────────────────────────────────────────────────────────────


class TestLogStep:
    def test_appends_message(self):
        run_id = "test-log-001"
        orchestrator._run_states[run_id] = {"logs": []}
        orchestrator._log_step(run_id, "Test message")
        assert len(orchestrator._run_states[run_id]["logs"]) == 1
        assert "Test message" in orchestrator._run_states[run_id]["logs"][0]
        # Cleanup
        del orchestrator._run_states[run_id]

    def test_includes_timestamp(self):
        run_id = "test-log-002"
        orchestrator._run_states[run_id] = {"logs": []}
        orchestrator._log_step(run_id, "Msg")
        log_entry = orchestrator._run_states[run_id]["logs"][0]
        # Should have format [HH:MM:SS] Msg
        assert log_entry.startswith("[")
        assert "]" in log_entry
        del orchestrator._run_states[run_id]

    def test_noop_for_unknown_run(self):
        # Should not raise
        orchestrator._log_step("nonexistent-run", "Should not crash")


# ──────────────────────────────────────────────────────────────────────────────
# _lookup_patient_name
# ──────────────────────────────────────────────────────────────────────────────


class TestLookupPatientName:
    def test_returns_name_from_chart(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "CHARTS_DIR", tmp_path)
        chart = {"patient": {"first_name": "Jane", "last_name": "Doe"}}
        (tmp_path / "MRN-001.json").write_text(json.dumps(chart))
        assert orchestrator._lookup_patient_name("MRN-001") == "Jane Doe"

    def test_returns_mrn_when_no_chart(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "CHARTS_DIR", tmp_path)
        assert orchestrator._lookup_patient_name("MRN-MISSING") == "MRN-MISSING"

    def test_returns_mrn_on_malformed_chart(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "CHARTS_DIR", tmp_path)
        (tmp_path / "MRN-BAD.json").write_text("not json")
        assert orchestrator._lookup_patient_name("MRN-BAD") == "MRN-BAD"


# ──────────────────────────────────────────────────────────────────────────────
# _read_pa_required
# ──────────────────────────────────────────────────────────────────────────────


class TestReadPARequired:
    def test_returns_true_from_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        (tmp_path / "eligibility_MRN-001.json").write_text(
            json.dumps({"pa_required": True})
        )
        assert orchestrator._read_pa_required("MRN-001") is True

    def test_returns_false_from_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        (tmp_path / "eligibility_MRN-002.json").write_text(
            json.dumps({"pa_required": False})
        )
        assert orchestrator._read_pa_required("MRN-002") is False

    def test_defaults_true_when_no_file(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        assert orchestrator._read_pa_required("MRN-MISSING") is True

    def test_defaults_true_and_logs_when_file_is_malformed(self, tmp_path, monkeypatch, caplog):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        (tmp_path / "eligibility_MRN-BAD.json").write_text("not json")

        with caplog.at_level(logging.WARNING, logger="server.services.orchestrator"):
            assert orchestrator._read_pa_required("MRN-BAD") is True

        assert "Failed to read PA requirement flag for MRN-BAD" in caplog.text


# ──────────────────────────────────────────────────────────────────────────────
# _write_fixture_output
# ──────────────────────────────────────────────────────────────────────────────


class TestWriteFixtureOutput:
    @pytest.mark.asyncio
    async def test_copies_eligibility_fixture(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        fixtures_dir = tmp_path / "fixtures"
        fixtures_dir.mkdir()
        monkeypatch.setattr(orchestrator, "FIXTURES_DIR", fixtures_dir)

        fixture_data = {"mrn": "TEMPLATE", "payer": "Aetna", "coverage_active": True}
        (fixtures_dir / "eligibility_sample.json").write_text(json.dumps(fixture_data))

        await orchestrator._write_fixture_output("MRN-TEST", "eligibility")

        output = tmp_path / "eligibility_MRN-TEST.json"
        assert output.exists()
        data = json.loads(output.read_text())
        assert data["mrn"] == "MRN-TEST"  # MRN replaced
        assert data["payer"] == "Aetna"

    @pytest.mark.asyncio
    async def test_noop_when_fixture_missing(self, tmp_path, monkeypatch):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        monkeypatch.setattr(orchestrator, "FIXTURES_DIR", tmp_path / "empty")
        (tmp_path / "empty").mkdir()

        # Should not raise
        await orchestrator._write_fixture_output("MRN-TEST", "eligibility")
        assert not (tmp_path / "eligibility_MRN-TEST.json").exists()

    @pytest.mark.asyncio
    async def test_logs_when_fixture_is_malformed(self, tmp_path, monkeypatch, caplog):
        monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
        fixtures_dir = tmp_path / "fixtures"
        fixtures_dir.mkdir()
        monkeypatch.setattr(orchestrator, "FIXTURES_DIR", fixtures_dir)

        (fixtures_dir / "eligibility_sample.json").write_text("not json")

        with caplog.at_level(logging.WARNING, logger="server.services.orchestrator"):
            await orchestrator._write_fixture_output("MRN-TEST", "eligibility")

        assert not (tmp_path / "eligibility_MRN-TEST.json").exists()
        assert "Failed to copy fixture output for MRN-TEST (eligibility)" in caplog.text


@pytest.mark.asyncio
async def test_persist_output_file_normalizes_pa_submission_without_timestamp_drift(
    tmp_path, monkeypatch
):
    import tools.db_client as db_client

    original = {
        "mrn": "MRN-00421",
        "portal": "covermymeds",
        "medication_or_procedure": "Humira 40mg",
        "status": "submitted",
        "fields_filled": ["patient_first_name"],
        "gaps_detected": ["GAP: patient_address — using placeholder"],
        "justification_summary": "Clinical justification",
        "created_at": "2026-03-01T01:02:03+00:00",
        "updated_at": "2026-03-01T01:04:05+00:00",
    }
    (tmp_path / "pa_submission_MRN-00421.json").write_text(json.dumps(original))

    captured: dict[str, object] = {}

    async def fake_save_pa_request(request):
        captured["request"] = request
        return True

    async def fake_send_alert(mrn: str, data: dict):
        captured["alert_mrn"] = mrn
        captured["alert_data"] = data

    monkeypatch.setattr(db_client, "save_pa_request", fake_save_pa_request)
    monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "_send_pa_submission_alert", fake_send_alert)
    orchestrator._pa_results.clear()

    await orchestrator._persist_output_file("MRN-00421", "pa_submission")

    request = captured["request"]
    assert request.created_at.isoformat() == "2026-03-01T01:02:03+00:00"
    assert request.updated_at.isoformat() == "2026-03-01T01:04:05+00:00"
    assert request.status.value == "submitted"
    assert orchestrator._pa_results["MRN-00421"]["created_at"] == "2026-03-01T01:02:03Z"
    assert orchestrator._pa_results["MRN-00421"]["updated_at"] == "2026-03-01T01:04:05Z"
    assert captured["alert_mrn"] == "MRN-00421"
    assert captured["alert_data"]["status"] == "submitted"


@pytest.mark.asyncio
async def test_get_run_status_logs_convex_query_failure(monkeypatch, caplog):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name: str, args=None):
            raise RuntimeError("convex unavailable")

    monkeypatch.setattr(orchestrator, "convex_client", FakeConvexClient())

    with caplog.at_level(logging.WARNING, logger="server.services.orchestrator"):
        status = await orchestrator.get_run_status("run-missing")

    assert status is None
    assert "Failed to query Convex run status for run-missing" in caplog.text


@pytest.mark.asyncio
async def test_dispatch_full_flow_returns_actual_pa_required(monkeypatch):
    async def fake_dispatch_eligibility(_mrn: str):
        return "elig-run"

    async def fake_dispatch_pa_submission(_mrn: str):
        return "pa-run"

    async def fake_wait_for_run(run_id: str):
        if run_id == "elig-run":
            return ({"success": True}, None)
        return ({"success": True}, None)

    async def fake_dispatch_status_check(_mrn: str):
        raise AssertionError("status check should not run when pa_required is false")

    monkeypatch.setattr(orchestrator, "dispatch_eligibility", fake_dispatch_eligibility)
    monkeypatch.setattr(orchestrator, "dispatch_pa_submission", fake_dispatch_pa_submission)
    monkeypatch.setattr(orchestrator, "wait_for_run", fake_wait_for_run)
    monkeypatch.setattr(orchestrator, "_read_pa_required", lambda _mrn: False)
    monkeypatch.setattr(orchestrator, "dispatch_status_check", fake_dispatch_status_check)

    payload = await orchestrator.dispatch_full_flow("MRN-00421")

    assert payload["pa_required"] is False
    assert payload["status_run_id"] is None
