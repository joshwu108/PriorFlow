"""Persistence layer: write agent outputs to Convex and/or local JSON files."""

import json
import logging
from datetime import datetime, UTC
from pathlib import Path

from server.services.convex_client import convex_client
from shared.models import EligibilityResult, PARequest, PAStatusEnum, PAStatusUpdate

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _iso(dt: datetime) -> str:
    return dt.isoformat() if dt.tzinfo else dt.replace(tzinfo=UTC).isoformat()


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)


# ---------------------------------------------------------------------------
# Eligibility
# ---------------------------------------------------------------------------


async def save_eligibility_result(result: EligibilityResult) -> bool:
    """Persist eligibility result to Convex and/or local JSON."""
    output_file = OUTPUT_DIR / f"eligibility_{result.mrn}.json"
    data = result.model_dump(mode="json")
    _write_json(output_file, data)

    if convex_client.enabled:
        try:
            args: dict = {
                "mrn": result.mrn,
                "portal": result.portal.value,
                "payer": result.payer,
                "coverageActive": result.coverage_active,
                "paRequired": result.pa_required,
                "checkedAt": _iso(result.checked_at),
            }
            if result.copay is not None:
                args["copay"] = result.copay
            if result.deductible is not None:
                args["deductible"] = result.deductible
            if result.out_of_pocket_max is not None:
                args["outOfPocketMax"] = result.out_of_pocket_max
            if result.pa_required_reason is not None:
                args["paRequiredReason"] = result.pa_required_reason
            if result.raw_response is not None:
                args["rawResponse"] = result.raw_response

            await convex_client.mutation("eligibilityChecks:upsert", args)
            await ensure_pa_request_entry(
                mrn=result.mrn,
                payer=result.payer,
            )
        except Exception:
            logger.warning(
                "Failed to persist eligibility result to Convex", exc_info=True
            )

    # Seed a pending PA request file so the status monitor can later update it.
    pa_file = OUTPUT_DIR / f"pa_submission_{result.mrn}.json"
    if not pa_file.exists():
        pa_seed = {
            "mrn": result.mrn,
            "portal": "covermymeds",
            "medication_or_procedure": "Humira 40mg",
            "status": PAStatusEnum.PENDING.value,
            "fields_filled": [],
            "gaps_detected": [],
            "created_at": _iso(datetime.now(UTC)),
            "updated_at": _iso(datetime.now(UTC)),
        }
        _write_json(pa_file, pa_seed)

    return True


# ---------------------------------------------------------------------------
# PA Requests
# ---------------------------------------------------------------------------


async def save_pa_request(request: PARequest) -> bool:
    """Persist PA request to Convex and/or local JSON."""
    output_file = OUTPUT_DIR / f"pa_submission_{request.mrn}.json"
    data = request.model_dump(mode="json")
    _write_json(output_file, data)

    if convex_client.enabled:
        try:
            args: dict = {
                "mrn": request.mrn,
                "portal": request.portal.value,
                "medicationOrProcedure": request.medication_or_procedure,
                "status": request.status.value,
                "fieldsFilled": request.fields_filled,
                "gapsDetected": request.gaps_detected,
                "createdAt": _iso(request.created_at),
                "updatedAt": _iso(request.updated_at),
            }
            if request.justification_summary is not None:
                args["justificationSummary"] = request.justification_summary
            if request.submission_id is not None:
                args["submissionId"] = request.submission_id
            if request.gif_path is not None:
                args["gifPath"] = request.gif_path

            try:
                await convex_client.mutation("paRequests:upsertByMrnPortal", args)
            except RuntimeError as exc:
                if "Function not found" in str(exc):
                    await convex_client.mutation("paRequests:create", args)
                else:
                    raise
        except Exception:
            logger.warning("Failed to persist PA request to Convex", exc_info=True)

    return True


# ---------------------------------------------------------------------------
# Status Updates
# ---------------------------------------------------------------------------


async def save_status_update(update: PAStatusUpdate) -> bool:
    """Persist a status update by merging into the existing PA request file."""
    output_file = OUTPUT_DIR / f"pa_submission_{update.mrn}.json"

    existing: dict = {}
    if output_file.exists():
        with open(output_file) as f:
            existing = json.load(f)

    existing.update(
        {
            "mrn": update.mrn,
            "portal": update.portal.value,
            "status": update.status.value,
            "updated_at": _iso(update.checked_at),
        }
    )
    if update.notes:
        existing["notes"] = update.notes
    if update.denial_reason:
        existing["denial_reason"] = update.denial_reason

    _write_json(output_file, existing)

    if convex_client.enabled:
        try:
            args = {
                "mrn": update.mrn,
                "portal": update.portal.value,
                "status": update.status.value,
                "checkedAt": _iso(update.checked_at),
            }
            if update.notes:
                args["notes"] = update.notes
            if update.denial_reason:
                args["denialReason"] = update.denial_reason
            await convex_client.mutation("paRequests:updateStatus", args)
        except Exception:
            logger.warning("Failed to persist status update to Convex", exc_info=True)

    return True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def ensure_pa_request_entry(mrn: str, payer: str = "") -> bool:
    """Create a skeleton PA request in Convex if none exists for this MRN."""
    if not convex_client.enabled:
        return True
    try:
        now = _iso(datetime.now(UTC))
        await convex_client.mutation(
            "paRequests:upsertByMrnPortal",
            {
                "mrn": mrn,
                "portal": "covermymeds",
                "medicationOrProcedure": "Pending",
                "status": PAStatusEnum.PENDING.value,
                "fieldsFilled": [],
                "gapsDetected": [],
                "createdAt": now,
                "updatedAt": now,
            },
        )
        return True
    except Exception:
        logger.debug("ensure_pa_request_entry: Convex upsert skipped", exc_info=True)
        return False
