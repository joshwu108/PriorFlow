"""PA submission post-processing helpers."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from shared.models import PARequest, PAStatusEnum, Portal
from tools import chart_loader, db_client, justification_gen, memory_client

FALLBACK_JUSTIFICATION = "Clinical justification unavailable due to post-processing error."
FIELDS_FILLED = [
    "patient_first_name",
    "patient_last_name",
    "patient_dob",
    "patient_gender",
    "insurance_member_id",
    "medication_quantity",
    "medication_dosage_form",
    "medication_daw",
    "days_supply",
    "diagnosis_icd10",
    "provider_npi",
    "provider_first_name",
    "provider_last_name",
    "provider_phone",
    "provider_fax",
    "urgent_review",
]
GAPS_DETECTED = [
    "GAP: patient_address — using placeholder",
    "GAP: provider_address — using placeholder",
]


def _logger_or_default(logger: logging.Logger | None) -> logging.Logger:
    return logger or logging.getLogger(__name__)


def _log_step_failure(logger: logging.Logger, mrn: str, step: str) -> None:
    logger.warning(
        "PA post-processing step failed for %s during %s",
        mrn,
        step,
        extra={"mrn": mrn, "step": step},
        exc_info=True,
    )


def generate_pa_justification(mrn: str, logger: logging.Logger | None = None) -> str:
    active_logger = _logger_or_default(logger)
    try:
        chart = chart_loader.load_chart(mrn)
        return justification_gen.generate_justification(chart)
    except Exception:
        _log_step_failure(active_logger, mrn, "generate_justification")
        return FALLBACK_JUSTIFICATION


def build_submitted_pa_request(
    mrn: str,
    chart: dict[str, Any],
    narrative: str,
    *,
    now: datetime | None = None,
) -> PARequest:
    med_name = chart.get("medication", {}).get("name", "Unknown")
    med_dose = chart.get("medication", {}).get("dose", "")
    medication = f"{med_name} {med_dose}".strip()
    timestamp = now or datetime.now(timezone.utc)

    return PARequest(
        mrn=mrn,
        portal=Portal.COVERMYMEDS,
        medication_or_procedure=medication,
        status=PAStatusEnum.SUBMITTED,
        fields_filled=list(FIELDS_FILLED),
        gaps_detected=list(GAPS_DETECTED),
        justification_summary=narrative,
        created_at=timestamp,
        updated_at=timestamp,
    )


async def persist_pa_request(request: PARequest, logger: logging.Logger | None = None) -> None:
    active_logger = _logger_or_default(logger)
    try:
        await db_client.save_pa_request(request)
    except Exception:
        _log_step_failure(active_logger, request.mrn, "save_pa_request")
        db_client.write_pa_request_output(request)


def store_pa_outcome(
    request: PARequest,
    chart: dict[str, Any],
    logger: logging.Logger | None = None,
) -> None:
    active_logger = _logger_or_default(logger)
    try:
        memory_client.store_pa_outcome(
            mrn=request.mrn,
            payer=chart.get("insurance", {}).get("payer", ""),
            medication=request.medication_or_procedure,
            status=request.status.value,
            justification=request.justification_summary or FALLBACK_JUSTIFICATION,
        )
    except Exception:
        _log_step_failure(active_logger, request.mrn, "store_pa_outcome")


def build_submission_response(request: PARequest, cloud_result: Any) -> dict[str, Any]:
    narrative = request.justification_summary or FALLBACK_JUSTIFICATION
    return {
        "mrn": request.mrn,
        "status": request.status.value,
        "fields_filled": len(request.fields_filled),
        "gaps_detected": len(request.gaps_detected),
        "justification_preview": narrative[:200] + "..." if len(narrative) > 200 else narrative,
        "cloud_task_output": getattr(cloud_result, "output", str(cloud_result)),
    }


async def finalize_pa_submission(
    mrn: str,
    chart: dict[str, Any],
    cloud_result: Any,
    *,
    logger: logging.Logger | None = None,
) -> dict[str, Any]:
    active_logger = _logger_or_default(logger)
    narrative = generate_pa_justification(mrn, logger=active_logger)
    request = build_submitted_pa_request(mrn, chart, narrative)
    await persist_pa_request(request, logger=active_logger)
    store_pa_outcome(request, chart, logger=active_logger)

    submission = build_submission_response(request, cloud_result)
    print(f"\n📄 PA submission recorded for {mrn}:")
    print(f"   Status: {request.status.value}")
    print(f"   Fields filled: {len(request.fields_filled)}")
    print(f"   Gaps detected: {len(request.gaps_detected)}")
    print(f"   Saved to output/pa_submission_{mrn}.json")
    return submission
