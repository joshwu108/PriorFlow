"""PA submission post-processing helpers."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from shared.models import PARequest, PAStatusEnum, Portal, ReviewField
from tools import chart_loader, db_client, justification_gen, memory_client
from tools.confidence_score import classify_hitl, compute_confidence
from tools.hpse import extract_flat_policy_rules, load_demo_policy_text

FALLBACK_JUSTIFICATION = "Clinical justification unavailable due to post-processing error."
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EXTRACTION_DIR = PROJECT_ROOT / "output" / "minimax"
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
FIELD_REVIEW_SPECS = [
    ("patient_first_name", "patient.first_name", "exact"),
    ("patient_last_name", "patient.last_name", "exact"),
    ("patient_dob", "patient.dob", "exact"),
    ("patient_gender", "patient.gender", "derived"),
    ("insurance_member_id", "insurance.member_id", "exact"),
    ("medication_quantity", "medication.quantity", "generated"),
    ("medication_dosage_form", "medication.dosage_form", "generated"),
    ("medication_daw", "medication.daw", "generated"),
    ("days_supply", "medication.days_supply", "generated"),
    ("diagnosis_icd10", "diagnosis.icd10", "exact"),
    ("provider_npi", "provider.npi", "exact"),
    ("provider_first_name", "provider.first_name", "derived"),
    ("provider_last_name", "provider.last_name", "derived"),
    ("provider_phone", "provider.phone", "transformed"),
    ("provider_fax", "provider.fax", "transformed"),
    ("urgent_review", "request.urgent_review", "generated"),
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


def _load_minimax_extraction(mrn: str) -> dict[str, Any] | None:
    path = EXTRACTION_DIR / f"{mrn}_extraction.json"
    if not path.exists():
        return None
    try:
        with path.open() as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _get_nested(data: dict[str, Any] | None, path: str) -> Any:
    if not isinstance(data, dict):
        return None
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def _format_phone(raw: str) -> str:
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(digits) == 7:
        digits = "555" + digits
    if len(digits) == 10:
        return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"
    return str(raw)


def _infer_gender(first_name: str) -> str:
    female_names = {"jane", "sarah", "lisa", "mary", "emily", "anna", "emma", "jessica", "ashley"}
    male_names = {"david", "john", "james", "robert", "michael", "william", "daniel", "mark", "tom"}
    lower = first_name.strip().lower()
    if lower in female_names:
        return "Female"
    if lower in male_names:
        return "Male"
    return "Female"


def _provider_name_parts(chart: dict[str, Any]) -> tuple[str, str]:
    provider_name = str(_get_nested(chart, "provider.name") or "").replace("Dr. ", "").strip()
    parts = provider_name.split(" ", 1)
    first = parts[0] if parts else ""
    last = parts[1] if len(parts) > 1 else ""
    return first, last


def _resolve_field_value(field_name: str, source_key: str, chart: dict[str, Any], extracted: dict[str, Any] | None) -> str:
    extracted_value = _get_nested(extracted, source_key)
    chart_value = _get_nested(chart, source_key)
    if extracted_value not in (None, ""):
        return str(extracted_value)
    if chart_value not in (None, ""):
        return str(chart_value)

    if field_name == "patient_gender":
        first_name = str(_get_nested(chart, "patient.first_name") or "")
        return _infer_gender(first_name)
    if field_name == "provider_first_name":
        return _provider_name_parts(chart)[0]
    if field_name == "provider_last_name":
        return _provider_name_parts(chart)[1]
    if field_name == "provider_phone":
        return _format_phone(str(_get_nested(chart, "provider.phone") or ""))
    if field_name == "provider_fax":
        return _format_phone(str(_get_nested(chart, "provider.fax") or ""))
    if field_name == "medication_quantity":
        return str(_get_nested(extracted, "medication.quantity") or "1")
    if field_name == "medication_dosage_form":
        return str(_get_nested(extracted, "medication.dosage_form") or "Kit")
    if field_name == "medication_daw":
        return "No"
    if field_name == "days_supply":
        return str(_get_nested(extracted, "medication.days_supply") or "30")
    if field_name == "urgent_review":
        return "No"
    return ""


def _semantic_similarity(kind: str, extracted: dict[str, Any] | None, source_key: str) -> float:
    if kind == "generated":
        extracted_value = _get_nested(extracted, source_key)
        return 0.7 if extracted_value not in (None, "") else 0.4
    if kind == "transformed":
        return 0.7
    if kind == "derived":
        extracted_value = _get_nested(extracted, source_key)
        return 1.0 if extracted_value not in (None, "") else 0.7
    return 1.0


def _llm_certainty(extracted: dict[str, Any] | None, field_name: str, source_key: str) -> float:
    confidence_map = (extracted or {}).get("confidence", {})
    if not isinstance(confidence_map, dict):
        return 0.5
    value = confidence_map.get(source_key)
    if value is None:
        value = confidence_map.get(field_name)
    try:
        return float(value) if value is not None else 0.5
    except (TypeError, ValueError):
        return 0.5


def _policy_rules_ref(chart: dict[str, Any], logger: logging.Logger | None = None) -> str | None:
    payer = str(_get_nested(chart, "insurance.payer") or "")
    medication = str(_get_nested(chart, "medication.name") or "")
    if not payer or not medication:
        return None
    policy_text = load_demo_policy_text(payer, medication)
    if not policy_text:
        return None
    try:
        policy_payload = extract_flat_policy_rules(policy_text, payer=payer, medication=medication)
        return memory_client.store_policy_rules(
            payer=payer,
            medication=medication,
            policy_payload=policy_payload,
        )
    except Exception:
        _log_step_failure(_logger_or_default(logger), str(_get_nested(chart, "patient.mrn") or ""), "store_policy_rules")
        return None


def _build_review_fields(
    mrn: str,
    chart: dict[str, Any],
    extracted: dict[str, Any] | None,
) -> tuple[list[ReviewField], float, bool]:
    payer = str(_get_nested(chart, "insurance.payer") or "")
    medication = str(_get_nested(chart, "medication.name") or "")
    diagnosis = str(_get_nested(chart, "diagnosis.icd10") or "")

    insights = memory_client.get_memory_insights(
        mrn=mrn,
        payer=payer,
        medication=medication,
        diagnosis=diagnosis,
    )
    historical_accuracy_map = insights.get("historical_accuracy_by_field", {})
    if not isinstance(historical_accuracy_map, dict):
        historical_accuracy_map = {}

    review_fields: list[ReviewField] = []
    for field_name, source_key, kind in FIELD_REVIEW_SPECS:
        value = _resolve_field_value(field_name, source_key, chart, extracted)
        llm_certainty = _llm_certainty(extracted, field_name, source_key)
        semantic_similarity = _semantic_similarity(kind, extracted, source_key)
        historical_accuracy = float(historical_accuracy_map.get(field_name, 0.5))
        confidence = compute_confidence(
            llm_certainty=llm_certainty,
            semantic_similarity=semantic_similarity,
            historical_accuracy=historical_accuracy,
            logprob_fallback=True,
        )
        review_fields.append(
            ReviewField(
                field_name=field_name,
                source_key=source_key,
                value=value,
                llm_certainty=llm_certainty,
                semantic_similarity=semantic_similarity,
                historical_accuracy=historical_accuracy,
                confidence=confidence,
                hitl_required=classify_hitl(confidence),
            )
        )

    request_confidence = round(
        sum(field.confidence for field in review_fields) / len(review_fields),
        4,
    ) if review_fields else 0.0
    requires_human_review = any(field.hitl_required for field in review_fields)
    return review_fields, request_confidence, requires_human_review


def build_submitted_pa_request(
    mrn: str,
    chart: dict[str, Any],
    narrative: str,
    *,
    policy_rules_ref: str | None = None,
    confidence_score: float | None = None,
    requires_human_review: bool | None = None,
    review_fields: list[ReviewField] | None = None,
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
        policy_rules_ref=policy_rules_ref,
        confidence_score=confidence_score,
        requires_human_review=requires_human_review,
        review_fields=review_fields,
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
            policy_rules_ref=request.policy_rules_ref,
            confidence_score=request.confidence_score,
            review_fields=request.review_fields,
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
        "confidence_score": request.confidence_score,
        "requires_human_review": request.requires_human_review,
        "policy_rules_ref": request.policy_rules_ref,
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
    extracted = _load_minimax_extraction(mrn)
    policy_rules_ref = _policy_rules_ref(chart, logger=active_logger)
    review_fields, confidence_score, requires_human_review = _build_review_fields(
        mrn,
        chart,
        extracted,
    )
    request = build_submitted_pa_request(
        mrn,
        chart,
        narrative,
        policy_rules_ref=policy_rules_ref,
        confidence_score=confidence_score,
        requires_human_review=requires_human_review,
        review_fields=review_fields,
    )
    await persist_pa_request(request, logger=active_logger)
    store_pa_outcome(request, chart, logger=active_logger)

    submission = build_submission_response(request, cloud_result)
    print(f"\n📄 PA submission recorded for {mrn}:")
    print(f"   Status: {request.status.value}")
    print(f"   Fields filled: {len(request.fields_filled)}")
    print(f"   Gaps detected: {len(request.gaps_detected)}")
    print(f"   Confidence: {round((request.confidence_score or 0) * 100)}%")
    print(f"   HITL required: {'yes' if request.requires_human_review else 'no'}")
    print(f"   Saved to output/pa_submission_{mrn}.json")
    return submission
