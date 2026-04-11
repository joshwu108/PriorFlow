"""
Agent orchestration service.

Dispatches Browser Use agents as async background tasks,
tracks their runs, and chains eligibility -> PA -> status flows.

Owned by Dev 1. Skeleton for Phase 1-2 implementation.
"""

import asyncio
import json
import logging
import os
from datetime import datetime, UTC
from pathlib import Path
from typing import Optional, Callable, Awaitable

try:
    from lmnr import Laminar, observe
except Exception:  # noqa: BLE001
    Laminar = None  # type: ignore[assignment]

    def observe(**_kwargs):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn

        return _decorator

from shared.models import AgentType, Portal, AgentRun, EligibilityResult, PAStatusUpdate, WebhookEvent
from server.observability import initialize_laminar, set_trace_metadata, set_trace_session_id
from server.services.convex_client import convex_client
from tools import db_client
from tools.alert_sender import send_pa_alert, build_approval_alert, build_denial_alert, build_delay_alert, create_pa_inbox
from shared.constants import (
    MAX_AGENT_RETRIES,
    RETRY_BACKOFF_BASE,
    AGENT_RUN_TIMEOUT,
)

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
OUTPUT_DIR = _PROJECT_ROOT / "output"
FIXTURES_DIR = _PROJECT_ROOT / "data" / "fixtures"
CHARTS_DIR = _PROJECT_ROOT / "data" / "charts"
# Default off for local/test stability. Real agent execution can be enabled explicitly.
ENABLE_AGENT_EXECUTION = os.getenv("ENABLE_AGENT_EXECUTION", "false").lower() == "true"
RUN_MAX_STEPS = {
    AgentType.ELIGIBILITY: 25,
    AgentType.PA_FORM_FILLER: 40,
    AgentType.STATUS_MONITOR: 15,
}


@observe(
    name="orchestrator.dispatch_eligibility",
    tags=["component:orchestrator", "flow:eligibility"],
    ignore_input=True,
    ignore_output=True,
)
async def dispatch_eligibility(mrn: str, portal: Portal = Portal.STEDI) -> str:
    run_id = f"elig-{mrn}-{int(datetime.now(UTC).timestamp())}"
    await _start_run(run_id, AgentType.ELIGIBILITY, mrn, portal)
    task = asyncio.create_task(_run_with_retry(run_id, AgentType.ELIGIBILITY, mrn, portal, _run_eligibility))
    _running_tasks[run_id] = task
    return run_id


@observe(
    name="orchestrator.dispatch_pa_submission",
    tags=["component:orchestrator", "flow:pa_submission"],
    ignore_input=True,
    ignore_output=True,
)
async def dispatch_pa_submission(mrn: str, portal: Portal = Portal.COVERMYMEDS) -> str:
    run_id = f"pa-{mrn}-{int(datetime.now(UTC).timestamp())}"
    await _start_run(run_id, AgentType.PA_FORM_FILLER, mrn, portal)
    task = asyncio.create_task(_run_with_retry(run_id, AgentType.PA_FORM_FILLER, mrn, portal, _run_pa_submission))
    _running_tasks[run_id] = task
    return run_id


@observe(
    name="orchestrator.dispatch_status_check",
    tags=["component:orchestrator", "flow:status_check"],
    ignore_input=True,
    ignore_output=True,
)
async def dispatch_status_check(mrn: str, portal: Optional[Portal] = None) -> str:
    run_id = f"status-{mrn}-{int(datetime.now(UTC).timestamp())}"
    await _start_run(run_id, AgentType.STATUS_MONITOR, mrn, portal or Portal.COVERMYMEDS)
    task = asyncio.create_task(_run_with_retry(run_id, AgentType.STATUS_MONITOR, mrn, portal or Portal.COVERMYMEDS, _run_status_check))
    _running_tasks[run_id] = task
    return run_id


@observe(
    name="orchestrator.dispatch_full_flow",
    tags=["component:orchestrator", "flow:full_flow"],
    ignore_input=True,
    ignore_output=True,
)
async def dispatch_full_flow(mrn: str) -> dict:
    """Run full chain: eligibility + PA submission in parallel, then optional status monitor."""
    elig_run_id = await dispatch_eligibility(mrn)
    pa_run_id = await dispatch_pa_submission(mrn)

    elig_status, _ = await asyncio.gather(
        wait_for_run(elig_run_id),
        wait_for_run(pa_run_id),
    )
    if isinstance(elig_status, tuple):
        elig_status = elig_status[0]

    status_run_id: Optional[str] = None
    pa_required = True
    if elig_status and elig_status.get("success"):
        pa_required = _read_pa_required(mrn)
        if pa_required:
            status_run_id = await dispatch_status_check(mrn)

    return {
        "eligibility_run_id": elig_run_id,
        "pa_run_id": pa_run_id,
        "status_run_id": status_run_id,
        "pa_required": pa_required,
    }


# ──────────────────────────────────────────────────────────────
# Internal helpers
# ──────────────────────────────────────────────────────────────

_running_tasks: dict[str, asyncio.Task] = {}
_run_states: dict[str, dict] = {}
_convex_run_doc_ids: dict[str, str] = {}
_pa_results: dict[str, dict] = {}  # mrn -> PA submission output


def _is_live_execution(agent_type: AgentType) -> bool:
    # Eligibility is always a real live agent run.
    if agent_type == AgentType.ELIGIBILITY:
        return True
    return ENABLE_AGENT_EXECUTION


async def _ensure_chart_file(mrn: str) -> bool:
    """Ensure a local chart JSON file exists for the given MRN.

    If the file already exists, returns True immediately.
    If Convex is enabled, attempts to pull patient data and write the file.
    Returns True if the chart file is available, False otherwise.
    """
    chart_file = CHARTS_DIR / f"{mrn}.json"
    if chart_file.exists():
        return True

    if not convex_client.enabled:
        logger.warning("Chart file missing for %s and Convex is not enabled", mrn)
        return False

    try:
        patient = await convex_client.query("patients:getByMrn", {"mrn": mrn})
        if not patient:
            logger.warning("Patient %s not found in Convex", mrn)
            return False

        # If Convex stores the full chart JSON, use it directly
        chart_json = patient.get("chartJson")
        if chart_json:
            import json as _json
            chart_data = _json.loads(chart_json) if isinstance(chart_json, str) else chart_json
        else:
            # Build chart structure from Convex patient fields
            ins = patient.get("insurance", {})
            diag = patient.get("diagnosis", {})
            med = patient.get("medication")
            proc = patient.get("procedure")
            prov = patient.get("provider", {})
            chart_data = {
                "patient": {
                    "name": f"{patient.get('firstName', '')} {patient.get('lastName', '')}".strip(),
                    "first_name": patient.get("firstName", ""),
                    "last_name": patient.get("lastName", ""),
                    "dob": patient.get("dob", "1970-01-01"),
                    "mrn": mrn,
                },
                "insurance": {
                    "payer": ins.get("payer", "Unknown"),
                    "member_id": ins.get("memberId", mrn),
                    "bin": ins.get("bin", "000000"),
                    "pcn": ins.get("pcn", "UNKNOWN"),
                    "rx_group": ins.get("rxGroup", "UNKNOWN"),
                    "plan_name": ins.get("planName"),
                },
                "diagnosis": {
                    "icd10": diag.get("icd10", "R69"),
                    "description": diag.get("description", "Condition not specified"),
                },
                "medication": {
                    "name": med.get("name", "Unknown"),
                    "dose": med.get("dose", ""),
                    "frequency": med.get("frequency", ""),
                    "ndc": med.get("ndc"),
                } if med else None,
                "procedure": {
                    "cpt": proc.get("cpt", ""),
                    "description": proc.get("description", ""),
                } if proc else None,
                "prior_therapies": patient.get("priorTherapies", []),
                "labs": patient.get("labs", {}),
                "imaging": patient.get("imaging", {}),
                "provider": {
                    "name": prov.get("name", "Unknown Provider"),
                    "npi": prov.get("npi", "0000000000"),
                    "practice": prov.get("practice", "Unknown Practice"),
                    "phone": prov.get("phone", "555-000-0000"),
                    "fax": prov.get("fax", "555-000-0001"),
                },
            }

        CHARTS_DIR.mkdir(parents=True, exist_ok=True)
        with open(chart_file, "w") as f:
            json.dump(chart_data, f, indent=2, default=str)
        logger.info("Created chart file for %s from Convex data", mrn)
        return True
    except Exception:
        logger.warning("Failed to create chart file for %s from Convex", mrn, exc_info=True)
        return False


def _artifact_path_for(agent_type: AgentType, mrn: str) -> Optional[Path]:
    mapping = {
        AgentType.ELIGIBILITY: OUTPUT_DIR / f"eligibility_{mrn}.json",
        AgentType.PA_FORM_FILLER: OUTPUT_DIR / f"pa_submission_{mrn}.json",
        AgentType.STATUS_MONITOR: OUTPUT_DIR / f"status_{mrn}.json",
    }
    return mapping.get(agent_type)


def _artifact_written_after_start(run_state: dict) -> bool:
    try:
        agent_type = AgentType(run_state["agent_type"])
        mrn = str(run_state["mrn"])
        started_at = datetime.fromisoformat(str(run_state["started_at"]))
    except Exception:
        return False

    artifact = _artifact_path_for(agent_type, mrn)
    if artifact is None or not artifact.exists():
        return False
    try:
        written_at = datetime.fromtimestamp(artifact.stat().st_mtime, tz=UTC)
    except Exception:
        return False
    return written_at >= started_at


def _log_step(run_id: str, message: str):
    """Append a timestamped log entry to a run's activity log."""
    state = _run_states.get(run_id)
    if state is not None:
        ts = datetime.now(UTC).strftime("%H:%M:%S")
        state.setdefault("logs", []).append(f"[{ts}] {message}")


@observe(
    name="orchestrator.start_run",
    tags=["component:orchestrator"],
    ignore_input=True,
    ignore_output=True,
)
async def _start_run(run_id: str, agent_type: AgentType, mrn: str, portal: Portal):
    run = AgentRun(
        id=run_id,
        agent_type=agent_type,
        mrn=mrn,
        portal=portal,
        started_at=datetime.now(UTC),
        steps_taken=0,
        max_steps=RUN_MAX_STEPS[agent_type],
    )
    _run_states[run_id] = {
        "run_id": run_id,
        "agent_type": agent_type.value,
        "mrn": mrn,
        "portal": portal.value,
        "status": "started",
        "execution_mode": "live" if _is_live_execution(agent_type) else "fixture",
        "started_at": run.started_at.isoformat(),
        "completed_at": None,
        "success": None,
        "error_message": None,
        "gif_path": None,
        "logs": [],
    }
    _log_step(run_id, f"Agent run created — {agent_type.value} for {mrn} on {portal.value}")
    await _persist_run(run)


@observe(
    name="orchestrator.run_with_retry",
    tags=["component:orchestrator"],
    ignore_input=True,
    ignore_output=True,
)
async def _run_with_retry(run_id: str, agent_type: AgentType, mrn: str, portal: Portal, fn: Callable[[str, Portal], Awaitable[None]]):
    initialize_laminar()
    set_trace_session_id(run_id)
    set_trace_metadata(
        {
            "component": "orchestrator",
            "agent_type": agent_type.value,
            "portal": portal.value,
            "execution_mode": "live" if _is_live_execution(agent_type) else "fixture",
        }
    )
    attempt = 0
    while attempt < MAX_AGENT_RETRIES:
        try:
            _log_step(run_id, f"Attempt {attempt + 1}/{MAX_AGENT_RETRIES} — starting {agent_type.value} agent")
            await asyncio.wait_for(fn(mrn, portal), timeout=AGENT_RUN_TIMEOUT)
            _log_step(run_id, "Agent execution completed successfully")
            await _complete_run(run_id, success=True)
            return
        except Exception as exc:  # noqa: BLE001
            attempt += 1
            _log_step(run_id, f"Attempt {attempt} failed: {str(exc)[:200]}")
            _run_states[run_id]["status"] = "retrying"
            if attempt >= MAX_AGENT_RETRIES:
                _log_step(run_id, f"All {MAX_AGENT_RETRIES} attempts exhausted — marking as failed")
                await _complete_run(run_id, success=False, error=str(exc))
                return
            _log_step(run_id, f"Retrying in {RETRY_BACKOFF_BASE * attempt}s…")
            await asyncio.sleep(RETRY_BACKOFF_BASE * attempt)


@observe(
    name="orchestrator.run_eligibility",
    span_type="TOOL",
    tags=["component:orchestrator", "agent:eligibility"],
    ignore_input=True,
    ignore_output=True,
)
async def _run_eligibility(mrn: str, portal: Portal):
    run_id = next((rid for rid, s in _run_states.items() if s["mrn"] == mrn and s["agent_type"] == "eligibility" and s["status"] in ("started", "retrying")), None)
    if run_id:
        _log_step(run_id, "Loading patient chart data")
    # Ensure chart file exists locally (pull from Convex if needed)
    await _ensure_chart_file(mrn)
    if _is_live_execution(AgentType.ELIGIBILITY):
        from agents.eligibility_checker import check_eligibility_stedi
        if run_id:
            _log_step(run_id, "Connecting to Stedi eligibility API")
        result = await check_eligibility_stedi(mrn)
        if not result:
            raise RuntimeError(f"Eligibility agent returned empty result for {mrn}")
        if run_id:
            _log_step(run_id, "Eligibility response received — parsing results")
        output_file = OUTPUT_DIR / f"eligibility_{mrn}.json"
        if not output_file.exists():
            raise RuntimeError(f"Eligibility output file was not created for {mrn}")
    else:
        if run_id:
            _log_step(run_id, "Using fixture data (ENABLE_AGENT_EXECUTION=false)")
        await _write_fixture_output(mrn, "eligibility")
    if run_id:
        _log_step(run_id, "Persisting eligibility output to storage")
    await _persist_output_file(mrn, "eligibility")


@observe(
    name="orchestrator.run_pa_submission",
    span_type="TOOL",
    tags=["component:orchestrator", "agent:pa_form_filler"],
    ignore_input=True,
    ignore_output=True,
)
async def _run_pa_submission(mrn: str, portal: Portal):
    run_id = next((rid for rid, s in _run_states.items() if s["mrn"] == mrn and s["agent_type"] == "pa_form_filler" and s["status"] in ("started", "retrying")), None)
    if run_id:
        _log_step(run_id, "Loading patient chart and clinical data")
    await _ensure_chart_file(mrn)
    if ENABLE_AGENT_EXECUTION:
        from agents.pa_form_filler import fill_covermymeds_pa
        if run_id:
            _log_step(run_id, "Launching Browser Use agent for CoverMyMeds")
            _log_step(run_id, "Navigating to CoverMyMeds portal")
            _log_step(run_id, "Authenticating with portal credentials")
        result = await fill_covermymeds_pa(mrn)
        if not result:
            raise RuntimeError(f"PA submission agent returned empty result for {mrn}")
        output_file = OUTPUT_DIR / f"pa_submission_{mrn}.json"
        if not output_file.exists():
            raise RuntimeError(f"PA submission output file was not created for {mrn}")
        if run_id:
            _log_step(run_id, "PA form filled and submitted via browser automation")
            # Check for GIF recording
            gif_file = OUTPUT_DIR / f"pa_submission_{mrn}.gif"
            if gif_file.exists():
                _run_states[run_id]["gif_path"] = str(gif_file)
                _log_step(run_id, f"Agent recording saved: {gif_file.name}")
    else:
        if run_id:
            _log_step(run_id, "Using fixture data (ENABLE_AGENT_EXECUTION=false)")
        await _write_fixture_output(mrn, "pa_submission")
    if run_id:
        _log_step(run_id, "Persisting PA submission output to storage")
    await _persist_output_file(mrn, "pa_submission")


@observe(
    name="orchestrator.run_status_check",
    span_type="TOOL",
    tags=["component:orchestrator", "agent:status_monitor"],
    ignore_input=True,
    ignore_output=True,
)
async def _run_status_check(mrn: str, portal: Portal):
    run_id = next((rid for rid, s in _run_states.items() if s["mrn"] == mrn and s["agent_type"] == "status_monitor" and s["status"] in ("started", "retrying")), None)
    if run_id:
        _log_step(run_id, "Looking up patient information")
    await _ensure_chart_file(mrn)
    if ENABLE_AGENT_EXECUTION:
        from agents.status_monitor import monitor_covermymeds
        patient_name = _lookup_patient_name(mrn)
        if run_id:
            _log_step(run_id, f"Connecting to CoverMyMeds to check status for {patient_name}")
        result = await monitor_covermymeds(mrn, patient_name)
        if not result:
            raise RuntimeError(f"Status monitor returned empty result for {mrn}")
        if run_id:
            _log_step(run_id, "Status check response received from portal")
        output_file = OUTPUT_DIR / f"status_{mrn}.json"
        if not output_file.exists():
            raise RuntimeError(f"Status output file was not created for {mrn}")
    else:
        if run_id:
            _log_step(run_id, "Using fixture data (ENABLE_AGENT_EXECUTION=false)")
        await _write_fixture_output(mrn, "status")
    if run_id:
        _log_step(run_id, "Persisting status update to storage")
    await _persist_output_file(mrn, "status")


def _lookup_patient_name(mrn: str) -> str:
    """Load patient name from chart file. Falls back to MRN if not found."""
    chart_file = CHARTS_DIR / f"{mrn}.json"
    if chart_file.exists():
        try:
            with open(chart_file) as f:
                data = json.load(f)
            patient = data.get("patient", {})
            first = patient.get("first_name", "")
            last = patient.get("last_name", "")
            if first and last:
                return f"{first} {last}"
        except Exception:
            logger.warning("Failed to load patient name from chart %s", mrn, exc_info=True)
    return mrn


async def _persist_run(run: AgentRun):
    if convex_client.enabled:
        try:
            payload = {
                "runId": run.id,
                "agentType": run.agent_type.value,
                "mrn": run.mrn,
                "portal": run.portal.value,
                "startedAt": int(run.started_at.timestamp() * 1000),
                "stepsTaken": run.steps_taken,
                "maxSteps": run.max_steps,
            }
            if run.completed_at is not None:
                payload["completedAt"] = int(run.completed_at.timestamp() * 1000)
            if run.success is not None:
                payload["success"] = run.success
            if run.error_message:
                payload["errorMessage"] = run.error_message
            if run.gif_path:
                payload["gifPath"] = run.gif_path

            doc_id = await convex_client.mutation("agentRuns:create", payload)
            if doc_id:
                _convex_run_doc_ids[run.id] = str(doc_id)
            return
        except Exception:
            logger.warning("Failed to persist agent run to Convex", exc_info=True)


async def _complete_run(run_id: str, success: bool, error: Optional[str] = None):
    completed_at = datetime.now(UTC)
    state = _run_states.get(run_id)
    old_status = state.get("status", "started") if state else "started"
    if state:
        state["status"] = "completed" if success else "failed"
        state["completed_at"] = completed_at.isoformat()
        state["success"] = success
        state["error_message"] = error
        if success:
            _log_step(run_id, "Run completed successfully")
        else:
            _log_step(run_id, f"Run failed: {error or 'unknown error'}")

    # Fire outbound webhook on status transition
    new_status = "completed" if success else "failed"
    try:
        await _fire_webhook(run_id, old_status, new_status)
    except Exception:
        logger.warning("Webhook fire failed for %s", run_id, exc_info=True)

    if convex_client.enabled:
        try:
            convex_doc_id = _convex_run_doc_ids.get(run_id)
            if convex_doc_id:
                await convex_client.mutation(
                    "agentRuns:complete",
                    {
                        "id": convex_doc_id,
                        "completedAt": int(completed_at.timestamp() * 1000),
                        "stepsTaken": 0,
                        **({"success": success} if success is not None else {}),
                        **({"errorMessage": error} if error else {}),
                    },
                )
        except Exception:
            pass

async def _persist_output_file(mrn: str, prefix: str):
    # Read output file and push into Convex via db_client helpers
    if prefix == "eligibility":
        path = OUTPUT_DIR / f"eligibility_{mrn}.json"
        try:
            with open(path) as f:
                data = json.load(f)
            result = EligibilityResult(
                mrn=data.get("mrn", mrn),
                portal=Portal(data.get("portal", Portal.STEDI.value)),
                payer=data.get("payer", ""),
                coverage_active=data.get("coverage_active", True),
                copay=data.get("copay"),
                deductible=data.get("deductible"),
                out_of_pocket_max=data.get("out_of_pocket_max"),
                pa_required=data.get("pa_required", True),
                pa_required_reason=data.get("pa_required_reason"),
                raw_response=data.get("raw_response"),
                checked_at=datetime.now(UTC),
            )
            await db_client.save_eligibility_result(result)
        except Exception:
            logger.warning("Failed to persist eligibility output for %s", mrn, exc_info=True)
    elif prefix == "pa_submission":
        path = OUTPUT_DIR / f"pa_submission_{mrn}.json"
        try:
            with open(path) as f:
                data = json.load(f)
            normalized = db_client.normalize_pa_request_payload(data, mrn=mrn)
            # Store in memory so the PA list endpoint can find it immediately
            _pa_results[mrn] = normalized
            pa = db_client.parse_pa_request_payload(data, mrn=mrn)
            await db_client.save_pa_request(pa)
            # Send Agentmail alert for PA submission
            await _send_pa_submission_alert(mrn, normalized)
        except Exception:
            logger.warning("Failed to persist PA submission output for %s", mrn, exc_info=True)
    elif prefix == "status":
        path = OUTPUT_DIR / f"status_{mrn}.json"
        try:
            with open(path) as f:
                data = json.load(f)
            update = PAStatusUpdate(
                request_id=data.get("request_id", ""),
                mrn=mrn,
                portal=Portal.COVERMYMEDS,
                status=data.get("status"),
                determination_date=data.get("determination_date"),
                denial_reason=data.get("denial_reason"),
                notes=data.get("notes"),
                checked_at=datetime.now(UTC),
            )
            await db_client.save_status_update(update)
            # Send Agentmail alert for status changes
            await _send_status_alert(mrn, data)
        except Exception:
            logger.warning(
                "Failed to persist status output for %s",
                mrn, exc_info=True,
            )

async def _send_pa_submission_alert(mrn: str, data: dict):
    """Send an Agentmail alert when a PA submission completes."""
    logger.info(
        "Preparing PA submission alert for %s",
        mrn,
        extra={"mrn": mrn, "component": "orchestrator", "action": "send_pa_submission_alert"},
    )
    try:
        patient_name = _lookup_patient_name(mrn)
        inbox_ready = create_pa_inbox(mrn)
        if not inbox_ready:
            logger.warning(
                "Agentmail inbox verification failed for %s before PA submission alert",
                mrn,
                extra={"mrn": mrn, "component": "orchestrator", "action": "send_pa_submission_alert"},
            )
        med_or_proc = data.get("medication_or_procedure", "")
        submission_id = data.get("submission_id", "")
        from shared.models import AlertPayload
        payload = AlertPayload(
            patient_name=patient_name,
            mrn=mrn,
            event_type="submitted",
            portal=Portal.COVERMYMEDS,
            details=f"PA submitted for {med_or_proc}. Submission ID: {submission_id}".strip(),
            timestamp=datetime.now(UTC),
        )
        sent = await send_pa_alert(payload)
        if not sent:
            logger.warning(
                "PA submission alert send returned false for %s",
                mrn,
                extra={"mrn": mrn, "component": "orchestrator", "action": "send_pa_submission_alert"},
            )
    except Exception:
        logger.warning("Failed to send PA submission alert for %s", mrn, exc_info=True)


async def _send_status_alert(mrn: str, data: dict):
    """Send an Agentmail alert when a status update is detected."""
    status = str(data.get("status", "")).lower()
    logger.info(
        "Preparing status alert for %s with status %s",
        mrn,
        status,
        extra={"mrn": mrn, "component": "orchestrator", "action": "send_status_alert"},
    )
    try:
        patient_name = _lookup_patient_name(mrn)
        notes = data.get("notes", "")
        denial_reason = data.get("denial_reason", "")
        if status == "approved":
            payload = build_approval_alert(patient_name, mrn, Portal.COVERMYMEDS, notes)
        elif status == "denied":
            payload = build_denial_alert(patient_name, mrn, Portal.COVERMYMEDS, denial_reason or notes)
        else:
            logger.info(
                "Skipping status alert for %s because status %s does not require notification",
                mrn,
                status,
                extra={"mrn": mrn, "component": "orchestrator", "action": "send_status_alert"},
            )
            return
        sent = await send_pa_alert(payload)
        if not sent:
            logger.warning(
                "Status alert send returned false for %s",
                mrn,
                extra={"mrn": mrn, "component": "orchestrator", "action": "send_status_alert"},
            )
    except Exception:
        logger.warning("Failed to send status alert for %s", mrn, exc_info=True)


async def _fire_webhook(run_id: str, old_status: str, new_status: str) -> None:
    """Fire outbound webhook if a URL is registered for this workflow.

    Looks up webhook URLs registered via the EHR integration endpoint.
    Currently delivers a single best-effort POST. Retry infrastructure
    is planned for post-hackathon (see specs/03-api-contract.md).
    """
    try:
        from server.routes.ehr_integration import get_webhook_url
    except ImportError:
        return
    url = get_webhook_url(run_id)
    if not url:
        return

    state = _run_states.get(run_id, {})
    event = WebhookEvent(
        workflow_id=run_id,
        timestamp=datetime.now(UTC),
        old_status=old_status,
        new_status=new_status,
        action_required=new_status in ("denied", "more_info_needed"),
        data={"mrn": state.get("mrn", ""), "portal": state.get("portal", "")},
    )
    try:
        import httpx
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, json=event.model_dump(mode="json"))
            logger.info(
                "Webhook delivered for %s → %s (status %s)",
                run_id, url, resp.status_code,
            )
    except Exception:
        logger.warning("Webhook delivery failed for %s → %s", run_id, url, exc_info=True)


async def _write_fixture_output(mrn: str, prefix: str):
    OUTPUT_DIR.mkdir(exist_ok=True)
    mapping = {
        "eligibility": ("eligibility_sample.json", f"eligibility_{mrn}.json"),
        "pa_submission": ("pa_submission_sample.json", f"pa_submission_{mrn}.json"),
        "status": ("status_update_sample.json", f"status_{mrn}.json"),
    }
    fixture_name, output_name = mapping[prefix]
    fixture_path = FIXTURES_DIR / fixture_name
    if not fixture_path.exists():
        logger.info(
            "Fixture output source missing for %s (%s)",
            mrn,
            prefix,
            extra={"mrn": mrn, "component": "orchestrator", "action": "write_fixture_output", "prefix": prefix},
        )
        return
    try:
        with open(fixture_path) as f:
            data = json.load(f)
        data["mrn"] = mrn
        with open(OUTPUT_DIR / output_name, "w") as f:
            json.dump(data, f, indent=2, default=str)
    except Exception:
        logger.warning(
            "Failed to copy fixture output for %s (%s)",
            mrn,
            prefix,
            extra={"mrn": mrn, "component": "orchestrator", "action": "write_fixture_output", "prefix": prefix},
            exc_info=True,
        )


async def get_run_status(run_id: str) -> Optional[dict]:
    # In-memory state for current server process (immediate polling path).
    if run_id in _run_states:
        task = _running_tasks.get(run_id)
        state = dict(_run_states[run_id])
        if task is not None:
            if task.done() and state["status"] in ("started", "retrying"):
                exc = task.exception() if not task.cancelled() else None
                state["status"] = "failed" if exc else "completed"
                if exc:
                    state["error_message"] = str(exc)
            state["task_done"] = task.done()
        return state

    # Fallback for process restarts: query Convex by run_id if available.
    if convex_client.enabled:
        try:
            item = await convex_client.query("agentRuns:getByRunId", {"runId": run_id})
            if item:
                return {
                    "run_id": run_id,
                    "agent_type": item.get("agentType"),
                    "mrn": item.get("mrn"),
                    "portal": item.get("portal"),
                    "status": "completed" if item.get("completedAt") else "started",
                    "started_at": item.get("startedAt"),
                    "completed_at": item.get("completedAt"),
                    "success": item.get("success"),
                    "error_message": item.get("errorMessage"),
                }
        except Exception:
            logger.warning("Failed to query Convex run status for %s", run_id, exc_info=True)
    return None


async def wait_for_run(run_id: str) -> Optional[dict]:
    task = _running_tasks.get(run_id)
    if task:
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout=AGENT_RUN_TIMEOUT + 30)
        except TimeoutError:
            state = _run_states.get(run_id)
            if state and _artifact_written_after_start(state):
                _log_step(
                    run_id,
                    "Timed out waiting for task callback, but fresh output artifact exists; marking completed",
                )
                await _complete_run(run_id, success=True)
            else:
                _log_step(
                    run_id,
                    "Timed out waiting for task completion and no fresh output artifact was found",
                )
                await _complete_run(
                    run_id,
                    success=False,
                    error="Timed out waiting for task completion",
                )
    return await get_run_status(run_id)


def _read_pa_required(mrn: str) -> bool:
    output_file = OUTPUT_DIR / f"eligibility_{mrn}.json"
    if not output_file.exists():
        return True
    try:
        with open(output_file) as f:
            data = json.load(f)
        return bool(data.get("pa_required", True))
    except Exception:
        logger.warning("Failed to read PA requirement flag for %s", mrn, exc_info=True)
        return True
