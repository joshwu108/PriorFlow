"""
EHR Integration API — v1 endpoint for external EHR systems.

Thin adapter that maps the EHR-oriented schema from the masterplan
to the existing PA submission orchestrator.
"""

import json
import logging
from pathlib import Path
from fastapi import APIRouter, HTTPException

from shared.models import (
    EHRPARequest,
    EHRPAResponse,
    Portal,
)
from server.services import orchestrator
from server.services.convex_client import convex_client

logger = logging.getLogger(__name__)

router = APIRouter()

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CHARTS_DIR = _PROJECT_ROOT / "data" / "charts"

# Webhook URL registry: workflow run_id → webhook_url
_webhook_urls: dict[str, str] = {}


def get_webhook_url(run_id: str) -> str | None:
    """Retrieve stored webhook URL for a workflow. Used by orchestrator hook."""
    return _webhook_urls.get(run_id)


async def _check_duplicate(mrn: str, portal: Portal) -> bool:
    """Return True if an active PA already exists for (mrn, portal)."""
    for pa_data in orchestrator._pa_results.values():
        if (
            pa_data.get("mrn") == mrn
            and pa_data.get("portal") == portal.value
            and pa_data.get("status") in ("pending", "submitted")
        ):
            return True

    if convex_client.enabled:
        try:
            records = await convex_client.query("paRequests:list")
            for rec in records or []:
                if (
                    rec.get("mrn") == mrn
                    and rec.get("portal") == portal.value
                    and rec.get("status") in ("pending", "submitted")
                ):
                    return True
        except Exception:
            logger.warning("Convex duplicate check failed, proceeding", exc_info=True)

    return False


def _derive_mrn(patient) -> str:
    """Derive a stable MRN from patient member_id."""
    return f"MRN-{patient.member_id[-5:].upper()}"


def _persist_chart(mrn: str, req: EHRPARequest) -> None:
    """Write a patient chart JSON from EHR data so the orchestrator can find it."""
    chart_file = CHARTS_DIR / f"{mrn}.json"
    if chart_file.exists():
        return  # Don't overwrite existing chart

    chart = {
        "patient": {
            "name": f"{req.patient.first_name} {req.patient.last_name}",
            "first_name": req.patient.first_name,
            "last_name": req.patient.last_name,
            "dob": req.patient.date_of_birth,
            "mrn": mrn,
        },
        "insurance": {
            "payer": req.payer.name,
            "member_id": req.patient.member_id,
            "bin": "000000",
            "pcn": "UNKNOWN",
            "rx_group": req.patient.group_number or "UNKNOWN",
        },
        "diagnosis": {
            "icd10": req.clinical.diagnosis_codes[0],
            "description": ", ".join(req.clinical.diagnosis_codes),
        },
        "medication": {
            "name": req.clinical.procedure_codes[0] if req.clinical.procedure_codes else "Unknown",
            "dose": "",
            "frequency": "",
        } if req.clinical.procedure_codes else None,
        "provider": {
            "name": req.provider.facility_name or "Provider",
            "npi": req.provider.npi,
            "practice": req.provider.facility_name or "Unknown Practice",
            "phone": "555-000-0000",
            "fax": "555-000-0001",
        },
        "prior_therapies": [],
        "labs": {},
        "imaging": {},
    }
    if req.clinical.clinical_notes:
        chart["clinical_notes"] = req.clinical.clinical_notes

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(chart_file, "w") as f:
        json.dump(chart, f, indent=2)
    logger.info("Created chart file for %s from EHR integration request", mrn)


@router.post(
    "/pa-requests",
    response_model=EHRPAResponse,
    status_code=201,
    responses={
        409: {"description": "Duplicate — active PA already exists for this patient/portal"},
        422: {"description": "Validation error in request body"},
    },
)
async def create_pa_request(req: EHRPARequest):
    """Accept an EHR-oriented PA request and dispatch it through the existing pipeline."""
    mrn = _derive_mrn(req.patient)
    portal = req.payer.portal

    # 409 — duplicate active submission
    if await _check_duplicate(mrn, portal):
        raise HTTPException(
            status_code=409,
            detail=f"Active PA request already exists for {mrn} on {portal.value}",
        )

    # Semantic validation beyond Pydantic structural checks
    if not req.clinical.diagnosis_codes:
        raise HTTPException(
            status_code=422,
            detail="At least one diagnosis code (ICD-10) is required",
        )

    # Persist patient chart so the orchestrator/agents can load it
    try:
        _persist_chart(mrn, req)
    except Exception:
        logger.warning("Failed to persist chart for %s from EHR request", mrn, exc_info=True)

    # Dispatch through existing orchestrator
    try:
        run_id = await orchestrator.dispatch_pa_submission(mrn, portal)
    except Exception:
        logger.exception("Failed to dispatch PA submission for %s", mrn)
        raise HTTPException(status_code=500, detail="Internal error dispatching PA workflow")

    # Store webhook URL for outbound notifications if provided
    if req.webhook_url:
        _webhook_urls[run_id] = req.webhook_url
        logger.info("Registered webhook URL for run %s", run_id)

    return EHRPAResponse(
        workflow_id=run_id,
        status="queued",
        tracking_url=f"/api/v1/pa-requests/{run_id}",
    )
