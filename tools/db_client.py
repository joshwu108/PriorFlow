"""Persistence layer: write agent outputs to Convex and/or local JSON files."""

import json
import logging
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

from server.services.convex_client import convex_client
from shared.models import EligibilityResult, PARequest, PAStatusEnum, PAStatusUpdate, Portal, ReviewField

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _iso(dt: datetime) -> str:
    return dt.isoformat() if dt.tzinfo else dt.replace(tzinfo=UTC).isoformat()


def _convex_ms(dt: datetime) -> int:
    aware = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return int(aware.timestamp() * 1000)


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)


def _parse_datetime(value: Any, *, default: datetime | None = None) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)

    if isinstance(value, (int, float)):
        timestamp = float(value)
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        return datetime.fromtimestamp(timestamp, tz=UTC)

    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            pass

    return default or datetime.now(UTC)


def _coerce_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _coerce_review_fields(value: Any) -> list[ReviewField] | None:
    if not isinstance(value, list):
        return None

    review_fields: list[ReviewField] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        normalized = {
            "field_name": item.get("field_name") or item.get("fieldName") or "",
            "source_key": item.get("source_key") or item.get("sourceKey") or "",
            "value": str(item.get("value") or ""),
            "llm_certainty": float(item.get("llm_certainty") or item.get("llmCertainty") or 0.0),
            "semantic_similarity": float(item.get("semantic_similarity") or item.get("semanticSimilarity") or 0.0),
            "historical_accuracy": float(item.get("historical_accuracy") or item.get("historicalAccuracy") or 0.0),
            "confidence": float(item.get("confidence") or 0.0),
            "hitl_required": bool(item.get("hitl_required") if item.get("hitl_required") is not None else item.get("hitlRequired")),
        }
        review_fields.append(ReviewField(**normalized))

    return review_fields or None


def _coerce_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _coerce_status(value: Any) -> PAStatusEnum:
    try:
        return value if isinstance(value, PAStatusEnum) else PAStatusEnum(str(value or PAStatusEnum.PENDING.value))
    except ValueError:
        return PAStatusEnum.PENDING


def _coerce_portal(value: Any) -> Portal:
    try:
        return value if isinstance(value, Portal) else Portal(str(value or Portal.COVERMYMEDS.value))
    except ValueError:
        return Portal.COVERMYMEDS


def pa_request_artifact_path(mrn: str) -> Path:
    return OUTPUT_DIR / f"pa_submission_{mrn}.json"


def write_pa_request_output(request: PARequest) -> Path:
    output_file = pa_request_artifact_path(request.mrn)
    _write_json(output_file, request.model_dump(mode="json"))
    return output_file


def parse_pa_request_payload(
    data: dict[str, Any],
    *,
    mrn: str | None = None,
) -> PARequest:
    request_mrn = str(data.get("mrn") or mrn or "")
    request_id = data.get("id") or data.get("_id")
    created_at = _parse_datetime(
        data.get("created_at") or data.get("createdAt") or data.get("_creationTime")
    )
    updated_at = _parse_datetime(
        data.get("updated_at") or data.get("updatedAt"),
        default=created_at,
    )

    return PARequest(
        id=str(request_id) if request_id is not None else None,
        mrn=request_mrn,
        portal=_coerce_portal(data.get("portal")),
        medication_or_procedure=str(
            data.get("medication_or_procedure") or data.get("medicationOrProcedure") or ""
        ),
        status=_coerce_status(data.get("status")),
        fields_filled=_coerce_str_list(data.get("fields_filled") or data.get("fieldsFilled")),
        gaps_detected=_coerce_str_list(data.get("gaps_detected") or data.get("gapsDetected")),
        justification_summary=data.get("justification_summary") or data.get("justificationSummary"),
        submission_id=data.get("submission_id") or data.get("submissionId"),
        gif_path=data.get("gif_path") or data.get("gifPath"),
        policy_rules_ref=data.get("policy_rules_ref") or data.get("policyRulesRef"),
        confidence_score=_coerce_optional_float(
            data.get("confidence_score")
            if data.get("confidence_score") is not None
            else data.get("confidenceScore")
        ),
        requires_human_review=data.get("requires_human_review")
        if data.get("requires_human_review") is not None
        else data.get("requiresHumanReview"),
        review_fields=_coerce_review_fields(data.get("review_fields") or data.get("reviewFields")),
        denial_reason=data.get("denial_reason") or data.get("denialReason"),
        notes=data.get("notes"),
        created_at=created_at,
        updated_at=updated_at,
    )


def normalize_pa_request_payload(
    data: dict[str, Any],
    *,
    mrn: str | None = None,
) -> dict[str, Any]:
    return parse_pa_request_payload(data, mrn=mrn).model_dump(mode="json")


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
                "checkedAt": _convex_ms(result.checked_at),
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
    write_pa_request_output(request)

    if convex_client.enabled:
        try:
            args: dict = {
                "mrn": request.mrn,
                "portal": request.portal.value,
                "medicationOrProcedure": request.medication_or_procedure,
                "status": request.status.value,
                "fieldsFilled": request.fields_filled,
                "gapsDetected": request.gaps_detected,
                "createdAt": _convex_ms(request.created_at),
                "updatedAt": _convex_ms(request.updated_at),
            }
            if request.justification_summary is not None:
                args["justificationSummary"] = request.justification_summary
            if request.submission_id is not None:
                args["submissionId"] = request.submission_id
            if request.gif_path is not None:
                args["gifPath"] = request.gif_path
            if request.policy_rules_ref is not None:
                args["policyRulesRef"] = request.policy_rules_ref
            if request.confidence_score is not None:
                args["confidenceScore"] = request.confidence_score
            if request.requires_human_review is not None:
                args["requiresHumanReview"] = request.requires_human_review
            if request.review_fields:
                args["reviewFields"] = [
                    {
                        "fieldName": item.field_name,
                        "sourceKey": item.source_key,
                        "value": item.value,
                        "llmCertainty": item.llm_certainty,
                        "semanticSimilarity": item.semantic_similarity,
                        "historicalAccuracy": item.historical_accuracy,
                        "confidence": item.confidence,
                        "hitlRequired": item.hitl_required,
                    }
                    for item in request.review_fields
                ]
            if request.denial_reason is not None:
                args["denialReason"] = request.denial_reason
            if request.notes is not None:
                args["notes"] = request.notes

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
    output_file = pa_request_artifact_path(update.mrn)

    existing: dict = {}
    if output_file.exists():
        with open(output_file) as f:
            existing = normalize_pa_request_payload(json.load(f), mrn=update.mrn)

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
                "updatedAt": _convex_ms(update.checked_at),
            }
            if update.notes:
                args["notes"] = update.notes
            if update.denial_reason:
                args["denialReason"] = update.denial_reason
            await convex_client.mutation("paRequests:updateStatusByMrnPortal", args)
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
        now = _convex_ms(datetime.now(UTC))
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
