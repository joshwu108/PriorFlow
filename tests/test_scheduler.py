import asyncio
import json
import logging
from types import SimpleNamespace

import pytest

import server.scheduler as scheduler
from server.services import orchestrator


@pytest.mark.asyncio
async def test_get_pending_mrns_uses_convex_and_deduplicates(monkeypatch):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            assert function_name == "paRequests:getByStatus"
            if args == {"status": "submitted"}:
                return [{"mrn": "MRN-001"}, {"mrn": "MRN-002"}]
            return [{"mrn": "MRN-002"}, {"mrn": "MRN-003"}]

    monkeypatch.setattr(scheduler, "convex_client", FakeConvexClient())

    result = await scheduler._get_pending_mrns()

    assert set(result) == {"MRN-001", "MRN-002", "MRN-003"}


@pytest.mark.asyncio
async def test_get_pending_mrns_falls_back_to_local_files(monkeypatch, tmp_path):
    monkeypatch.setattr(scheduler, "convex_client", SimpleNamespace(enabled=False))
    monkeypatch.setattr(scheduler, "OUTPUT_DIR", tmp_path)

    (tmp_path / "pa_submission_MRN-001.json").write_text(
        json.dumps({"mrn": "MRN-001", "status": "submitted"})
    )
    (tmp_path / "pa_submission_MRN-002.json").write_text(
        json.dumps({"mrn": "MRN-002", "status": "approved"})
    )
    (tmp_path / "pa_submission_MRN-003.json").write_text("not json")

    result = await scheduler._get_pending_mrns()

    assert result == ["MRN-001"]


@pytest.mark.asyncio
async def test_get_pending_mrns_logs_and_falls_back_when_convex_fails(monkeypatch, tmp_path, caplog):
    class FakeConvexClient:
        enabled = True

        async def query(self, function_name, args=None):
            raise RuntimeError("convex down")

    monkeypatch.setattr(scheduler, "convex_client", FakeConvexClient())
    monkeypatch.setattr(scheduler, "OUTPUT_DIR", tmp_path)
    (tmp_path / "pa_submission_MRN-001.json").write_text(
        json.dumps({"mrn": "MRN-001", "status": "pending"})
    )

    with caplog.at_level(logging.WARNING, logger="server.scheduler"):
        result = await scheduler._get_pending_mrns()

    assert result == ["MRN-001"]
    assert "falling back to local files" in caplog.text


@pytest.mark.asyncio
async def test_is_check_already_running_detects_active_task():
    async def _sleep():
        await asyncio.sleep(60)

    task = asyncio.create_task(_sleep())
    orchestrator._running_tasks["status-MRN-001-1"] = task

    try:
        assert scheduler._is_check_already_running("MRN-001") is True
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        orchestrator._running_tasks.pop("status-MRN-001-1", None)

    assert scheduler._is_check_already_running("MRN-404") is False


@pytest.mark.asyncio
async def test_run_scheduler_dispatches_once_and_skips_active_checks(monkeypatch):
    dispatched: list[str] = []

    async def fake_get_pending():
        return ["MRN-001", "MRN-002"]

    def fake_is_running(mrn: str) -> bool:
        return mrn == "MRN-002"

    async def fake_dispatch(mrn: str):
        dispatched.append(mrn)

    async def fake_sleep(_seconds: int):
        raise asyncio.CancelledError()

    monkeypatch.setattr(scheduler, "_get_pending_mrns", fake_get_pending)
    monkeypatch.setattr(scheduler, "_is_check_already_running", fake_is_running)
    monkeypatch.setattr(orchestrator, "dispatch_status_check", fake_dispatch)
    monkeypatch.setattr(scheduler.asyncio, "sleep", fake_sleep)

    with pytest.raises(asyncio.CancelledError):
        await scheduler.run_scheduler()

    assert dispatched == ["MRN-001"]


@pytest.mark.asyncio
async def test_run_scheduler_logs_dispatch_failure(monkeypatch, caplog):
    async def fake_get_pending():
        return ["MRN-001"]

    def fake_is_running(_mrn: str) -> bool:
        return False

    async def fake_dispatch(_mrn: str):
        raise RuntimeError("dispatch failed")

    async def fake_sleep(_seconds: int):
        raise asyncio.CancelledError()

    monkeypatch.setattr(scheduler, "_get_pending_mrns", fake_get_pending)
    monkeypatch.setattr(scheduler, "_is_check_already_running", fake_is_running)
    monkeypatch.setattr(orchestrator, "dispatch_status_check", fake_dispatch)
    monkeypatch.setattr(scheduler.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.WARNING, logger="server.scheduler"):
        with pytest.raises(asyncio.CancelledError):
            await scheduler.run_scheduler()

    assert "Failed to dispatch check for MRN-001" in caplog.text


@pytest.mark.asyncio
async def test_run_scheduler_handles_cycle_failure(monkeypatch, caplog):
    async def fake_get_pending():
        raise RuntimeError("cycle failed")

    async def fake_sleep(_seconds: int):
        raise asyncio.CancelledError()

    monkeypatch.setattr(scheduler, "_get_pending_mrns", fake_get_pending)
    monkeypatch.setattr(scheduler.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.ERROR, logger="server.scheduler"):
        with pytest.raises(asyncio.CancelledError):
            await scheduler.run_scheduler()

    assert "Scheduler cycle failed" in caplog.text
