import pytest

from server.services import orchestrator
from shared.models import AgentType, Portal


@pytest.mark.asyncio
async def test_run_pa_submission_raises_when_agent_returns_empty(monkeypatch, tmp_path):
    run_id = "pa-test-empty"
    orchestrator._run_states[run_id] = {
        "run_id": run_id,
        "agent_type": AgentType.PA_FORM_FILLER.value,
        "mrn": "MRN-00421",
        "portal": "covermymeds",
        "status": "started",
        "logs": [],
    }
    monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", True)

    async def fake_fill(_mrn: str):
        return None

    async def fake_persist(_mrn: str, _prefix: str):
        return None

    monkeypatch.setattr("agents.pa_form_filler.fill_covermymeds_pa", fake_fill)
    monkeypatch.setattr(orchestrator, "_persist_output_file", fake_persist)

    with pytest.raises(RuntimeError, match="returned empty result"):
        await orchestrator._run_pa_submission("MRN-00421", Portal.COVERMYMEDS)


@pytest.mark.asyncio
async def test_run_pa_submission_raises_when_output_missing(monkeypatch, tmp_path):
    run_id = "pa-test-no-output"
    orchestrator._run_states[run_id] = {
        "run_id": run_id,
        "agent_type": AgentType.PA_FORM_FILLER.value,
        "mrn": "MRN-00421",
        "portal": "covermymeds",
        "status": "started",
        "logs": [],
    }
    monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", True)

    async def fake_fill(_mrn: str):
        return {"status": "submitted"}

    async def fake_persist(_mrn: str, _prefix: str):
        return None

    monkeypatch.setattr("agents.pa_form_filler.fill_covermymeds_pa", fake_fill)
    monkeypatch.setattr(orchestrator, "_persist_output_file", fake_persist)

    with pytest.raises(RuntimeError, match="output file was not created"):
        await orchestrator._run_pa_submission("MRN-00421", Portal.COVERMYMEDS)


@pytest.mark.asyncio
async def test_run_pa_submission_succeeds_with_output(monkeypatch, tmp_path):
    run_id = "pa-test-success"
    orchestrator._run_states[run_id] = {
        "run_id": run_id,
        "agent_type": AgentType.PA_FORM_FILLER.value,
        "mrn": "MRN-00421",
        "portal": "covermymeds",
        "status": "started",
        "logs": [],
    }
    monkeypatch.setattr(orchestrator, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orchestrator, "ENABLE_AGENT_EXECUTION", True)
    (tmp_path / "pa_submission_MRN-00421.json").write_text("{}")

    async def fake_fill(_mrn: str):
        return {"status": "submitted"}

    persisted: dict[str, str] = {}

    async def fake_persist(mrn: str, prefix: str):
        persisted["mrn"] = mrn
        persisted["prefix"] = prefix

    monkeypatch.setattr("agents.pa_form_filler.fill_covermymeds_pa", fake_fill)
    monkeypatch.setattr(orchestrator, "_persist_output_file", fake_persist)

    await orchestrator._run_pa_submission("MRN-00421", Portal.COVERMYMEDS)
    assert persisted == {"mrn": "MRN-00421", "prefix": "pa_submission"}
