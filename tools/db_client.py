"""
Persistence layer for agent outputs.

Writes results to local JSON files and (when configured) to Convex.
Handles snake_case -> camelCase mapping for Convex payloads and
omits None optional fields to satisfy Convex schema validation.

Owned by Dev 1. Used by agents and orchestrator.
"""

import json
import logging
from datetime import datetime, UTC
from pathlib import Path
from shared.models import (
    EligibilityResult,
    PARequest,
    PAStatusEnum,
    PAStatusUpdate,
    Portal,
)
from server.services.convex_client import convex_client

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"


async def save_eligibility_result(result: EligibilityResult) -> bool:
    """Persist an eligibility check result to local file and Convex.

    Also creates a pending PA request entry for the patient so the UI
    can display it immediately.

    Returns True on success (file write is authoritative).
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Write local file (authoritative)
    data = result.model_dump(mode="json")
    output_file = OUTPUT_DIR / f"eligibility_{result.mrn}.json"
    with open(output_file, "w") as f:
        json.dump(data, f, indent=2, default=str)

    # Create a pending PA request entry so the UI shows it right away
    await ensure_pa_request_entry(
        mrn=result.mrn,
        portal=Portal.COVERMYMEDS,
        medication_or_procedure=_lookup_medication(result.mrn),
    )

    # Push to Convex if configured
    if convex_client.enabled:
        try:
            payload = {
                "mrn": result.mrn,
                "portal": result.portal.value,
                "payer": result.payer,
                "coverageActive": result.coverage_active,
                "paRequired": result.pa_required,
                "checkedAt": int(result.checked_at.timestamp() * 1000),
            }
            # Only include optional fields that have values
            if result.copay is not None:
                payload["copay"] = result.copay
            if result.deductible is not None:
                payload["deductible"] = result.deductible
            if result.out_of_pocket_max is not None:
                payload["outOfPocketMax"] = result.out_of_pocket_max
            if result.pa_required_reason is not None:
                payload["paRequiredReason"] = result.pa_required_reason
            if result.raw_response is not None:
                payload["rawResponse"] = result.raw_response

            await convex_client.mutation("eligibilityChecks:upsert", payload)
        except Exception:
            logger.warning("Failed to persist eligibility to Convex", exc_info=True)

    return True


async def save_pa_request(request: PARequest) -> bool:
    """Persist a PA request to local file and Convex.

    Returns True on success (file write is authoritative).
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Write local file (authoritative)
    data = request.model_dump(mode="json")
    output_file = OUTPUT_DIR / f"pa_submission_{request.mrn}.json"
    with open(output_file, "w") as f:
        json.dump(data, f, indent=2, default=str)

    # Push to Convex if configured
    if convex_client.enabled:
        payload = {
            "mrn": request.mrn,
            "portal": request.portal.value,
            "medicationOrProcedure": request.medication_or_procedure,
            "status": request.status.value if isinstance(request.status, PAStatusEnum) else str(request.status),
            "fieldsFilled": request.fields_filled,
            "gapsDetected": request.gaps_detected,
            "createdAt": int(request.created_at.timestamp() * 1000),
            "updatedAt": int(request.updated_at.timestamp() * 1000),
        }
        # Only include optional fields that have values
        if request.justification_summary is not None:
            payload["justificationSummary"] = request.justification_summary
        if request.submission_id is not None:
            payload["submissionId"] = request.submission_id
        if request.gif_path is not None:
            payload["gifPath"] = request.gif_path

        try:
            await convex_client.mutation("paRequests:upsertByMrnPortal", payload)
        except Exception:
            logger.warning("upsertByMrnPortal failed, falling back to create", exc_info=True)
            try:
                await convex_client.mutation("paRequests:create", payload)
            except Exception:
                logger.warning("Failed to persist PA request to Convex", exc_info=True)

    return True


async def save_status_update(update: PAStatusUpdate) -> bool:
    """Persist a status update by advancing the existing PA request.

    Reads the current PA submission file, updates the status, and writes back.
    Also pushes to Convex if configured.

    Returns True on success.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Read existing PA submission file and update status
    pa_file = OUTPUT_DIR / f"pa_submission_{update.mrn}.json"
    if pa_file.exists():
        with open(pa_file) as f:
            pa_data = json.load(f)
        pa_data["status"] = update.status.value if isinstance(update.status, PAStatusEnum) else str(update.status)
        pa_data["updated_at"] = update.checked_at.isoformat() if isinstance(update.checked_at, datetime) else str(update.checked_at)
        if update.determination_date:
            pa_data["determination_date"] = update.determination_date
        if update.denial_reason:
            pa_data["denial_reason"] = update.denial_reason
        if update.notes:
            pa_data["notes"] = update.notes
        with open(pa_file, "w") as f:
            json.dump(pa_data, f, indent=2, default=str)

    # Also write a dedicated status file
    status_data = update.model_dump(mode="json")
    status_file = OUTPUT_DIR / f"status_{update.mrn}.json"
    with open(status_file, "w") as f:
        json.dump(status_data, f, indent=2, default=str)

    # Push to Convex if configured
    if convex_client.enabled:
        try:
            # Find and update the PA request in Convex
            existing = await convex_client.query("paRequests:getByMrn", {"mrn": update.mrn})
            if existing:
                # Get the most recent PA request for this MRN
                target = existing[0] if isinstance(existing, list) else existing
                doc_id = target.get("_id")
                if doc_id:
                    status_val = update.status.value if isinstance(update.status, PAStatusEnum) else str(update.status)
                    await convex_client.mutation(
                        "paRequests:updateStatus",
                        {
                            "id": doc_id,
                            "status": status_val,
                            "updatedAt": int(update.checked_at.timestamp() * 1000),
                        },
                    )
        except Exception:
            logger.warning("Failed to update PA status in Convex", exc_info=True)

    return True


async def ensure_pa_request_entry(
    mrn: str,
    portal: Portal = Portal.COVERMYMEDS,
    medication_or_procedure: str = "",
) -> bool:
    """Ensure a PA request entry exists for the given MRN.

    Creates a pending entry if none exists. This allows the UI to show
    the request immediately after eligibility is checked.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    pa_file = OUTPUT_DIR / f"pa_submission_{mrn}.json"
    if pa_file.exists():
        return True

    now = datetime.now(UTC)
    pa = PARequest(
        mrn=mrn,
        portal=portal,
        medication_or_procedure=medication_or_procedure,
        status=PAStatusEnum.PENDING,
        fields_filled=[],
        gaps_detected=[],
        created_at=now,
        updated_at=now,
    )
    data = pa.model_dump(mode="json")
    with open(pa_file, "w") as f:
        json.dump(data, f, indent=2, default=str)

    return True


def _lookup_medication(mrn: str) -> str:
    """Look up medication name from the patient chart file."""
    charts_dir = Path(__file__).resolve().parent.parent / "data" / "charts"
    chart_file = charts_dir / f"{mrn}.json"
    if chart_file.exists():
        try:
            with open(chart_file) as f:
                data = json.load(f)
            med = data.get("medication")
            if med and med.get("name"):
                dose = med.get("dose", "")
                name = med["name"]
                return f"{name} {dose}".strip() if dose else name
        except Exception:
            pass
    return ""
