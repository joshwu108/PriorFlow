"""High-level helpers to extract PA fields from intake PDFs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from tools.minimax_client import MiniMaxClient, MiniMaxClientError

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "minimax"


def _extract_pdf_text_local(pdf_path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        reader = PdfReader(str(pdf_path))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except Exception:
        return pdf_path.read_bytes().decode("utf-8", errors="ignore")


def _match(pattern: str, raw_text: str) -> str:
    match = re.search(pattern, raw_text, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _regex_extract(raw_text: str) -> dict[str, Any]:
    first_name = _match(r"First Name:\s*(.+)", raw_text)
    last_name = _match(r"Last Name:\s*(.+)", raw_text)
    payer = _match(r"Payer:\s*(.+)", raw_text)
    member_id = _match(r"Member ID:\s*(.+)", raw_text)
    diagnosis_code = _match(r"(?:Diagnosis|ICD-10):\s*([A-Z0-9.\-]+)", raw_text)
    medication = _match(r"(?:Medication|Drug):\s*(.+)", raw_text)
    provider_name = _match(r"(?:Provider|Prescriber):\s*(.+)", raw_text)
    npi = _match(r"NPI:\s*([0-9]{10})", raw_text)

    extracted = {
        "patient": {
            "first_name": first_name,
            "last_name": last_name,
            "dob": _match(r"(?:DOB|Date of Birth):\s*([0-9/\-]+)", raw_text),
            "gender": _match(r"Gender:\s*(.+)", raw_text),
        },
        "insurance": {
            "payer": payer,
            "member_id": member_id,
            "bin": _match(r"BIN:\s*([A-Z0-9\-]+)", raw_text),
            "pcn": _match(r"PCN:\s*([A-Z0-9\-]+)", raw_text),
            "rx_group": _match(r"(?:Group|Rx Group):\s*([A-Z0-9\-]+)", raw_text),
        },
        "diagnosis": {
            "icd10": diagnosis_code,
            "description": _match(r"Diagnosis Description:\s*(.+)", raw_text),
        },
        "medication": {
            "name": medication,
            "dose": _match(r"Dose:\s*(.+)", raw_text),
            "frequency": _match(r"Frequency:\s*(.+)", raw_text),
            "quantity": _match(r"Quantity:\s*(.+)", raw_text),
            "days_supply": _match(r"(?:Days Supply|Day Supply):\s*(.+)", raw_text),
            "dosage_form": _match(r"(?:Dosage Form|Form):\s*(.+)", raw_text),
        },
        "provider": {
            "name": provider_name,
            "npi": npi,
            "phone": _match(r"Phone:\s*([0-9()\-\s]+)", raw_text),
            "fax": _match(r"Fax:\s*([0-9()\-\s]+)", raw_text),
        },
        "clinical_support": {
            "prior_therapies": [],
            "labs": {},
            "imaging": {},
        },
        "confidence": {},
        "missing_fields": [],
        "source": {
            "minimax_file_id": "local_pdf",
            "extracted_at": "",
        },
    }
    return extracted


def _normalize_extracted(extracted: dict[str, Any]) -> dict[str, Any]:
    normalized = _regex_extract("")
    for section in ("patient", "insurance", "diagnosis", "medication", "provider", "clinical_support", "confidence", "source"):
        value = extracted.get(section)
        if isinstance(value, dict):
            normalized[section].update(value)
    if isinstance(extracted.get("missing_fields"), list):
        normalized["missing_fields"] = extracted["missing_fields"]
    normalized["source"]["minimax_file_id"] = "local_pdf"
    return normalized


def extract_pdf_to_pa_fields(pdf_path: Path) -> dict[str, Any]:
    """Extract PA-relevant fields from a PDF using local text with optional MiniMax enrichment."""
    raw_text = _extract_pdf_text_local(pdf_path)
    client = MiniMaxClient()
    extracted = _regex_extract(raw_text)
    file_id = "local_pdf"

    if getattr(client, "enabled", True):
        try:
            file_id = client.upload_file(pdf_path)
        except MiniMaxClientError:
            pass

        try:
            remote_payload = client.chat_extract_structured(raw_text)
            if isinstance(remote_payload, dict):
                extracted = _normalize_extracted(remote_payload)
        except MiniMaxClientError:
            extracted = _normalize_extracted(extracted)
    else:
        extracted = _normalize_extracted(extracted)

    extracted["source"]["minimax_file_id"] = file_id
    extracted["source"]["extracted_at"] = extracted["source"].get("extracted_at") or ""
    return extracted


def save_extraction(mrn: str, extracted: dict[str, Any]) -> Path:
    """Persist extraction JSON to output/minimax/{mrn}_extraction.json."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{mrn}_extraction.json"
    with open(path, "w") as f:
        json.dump(extracted, f, indent=2, default=str)
    return path
