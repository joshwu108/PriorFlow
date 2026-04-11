"""
PDF extraction pipeline for PA intake.

Extracts structured patient/insurance/clinical fields from uploaded
PDF documents. Uses local text extraction (pypdf) and MiniMax
for structured field parsing.

Used by the intake route (server/routes/intake.py).
"""

import json
import logging
from pathlib import Path
from typing import Optional

from tools.minimax_client import MiniMaxClient, MiniMaxClientError

logger = logging.getLogger(__name__)

_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "minimax"


def extract_pdf_to_pa_fields(file_path: Path) -> dict:
    """Extract structured PA fields from a PDF file.

    Pipeline:
    1. Extract raw text locally with pypdf
    2. Optionally upload to MiniMax for file_id
    3. Send raw text to MiniMax chat extraction
    4. Return structured fields with source metadata

    Returns a dict with extracted fields and source info.
    """
    client = MiniMaxClient()

    # Step 1: Extract raw text locally
    raw_text = _extract_pdf_text_local(file_path)

    # Step 2: Try to upload file for MiniMax file_id (best-effort)
    minimax_file_id = "local_pdf"
    try:
        minimax_file_id = client.upload_file(file_path)
    except (MiniMaxClientError, Exception):
        logger.warning("MiniMax upload failed, using local text only", exc_info=True)
        minimax_file_id = "local_pdf"

    # Step 3: Extract structured fields via MiniMax chat
    extracted = {}
    try:
        extracted = client.chat_extract_structured(raw_text)
    except (MiniMaxClientError, Exception):
        logger.warning("MiniMax chat extraction failed", exc_info=True)
        # Fallback: attempt regex-based extraction from raw text
        extracted = _regex_fallback_extract(raw_text)

    # Step 4: Add source metadata
    extracted["source"] = {
        "minimax_file_id": minimax_file_id,
        "raw_text_length": len(raw_text),
        "extraction_method": "minimax" if extracted else "regex_fallback",
    }

    return extracted


def save_extraction(mrn: str, extraction: dict) -> str:
    """Save extraction results to output/minimax/{mrn}_extraction.json.

    Returns the path to the saved file.
    """
    _OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = _OUTPUT_DIR / f"{mrn}_extraction.json"
    with open(output_path, "w") as f:
        json.dump(extraction, f, indent=2, default=str)
    return str(output_path)


def _extract_pdf_text_local(file_path: Path) -> str:
    """Extract raw text from a PDF file using pypdf.

    Falls back to empty string if pypdf is not available or extraction fails.
    """
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(file_path))
        pages_text = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                pages_text.append(text)
        return "\n".join(pages_text)
    except ImportError:
        logger.warning("pypdf not installed, cannot extract PDF text locally")
        return ""
    except Exception:
        logger.warning("Failed to extract text from PDF", exc_info=True)
        return ""


def _regex_fallback_extract(raw_text: str) -> dict:
    """Best-effort regex extraction from raw text when MiniMax is unavailable."""
    import re

    extracted: dict = {"patient": {}, "insurance": {}, "diagnosis": {}, "medication": {}, "provider": {}}

    # Patient name patterns
    name_match = re.search(r"(?:patient|name)[:\s]+([A-Z][a-z]+)\s+([A-Z][a-z]+)", raw_text, re.IGNORECASE)
    if name_match:
        extracted["patient"]["first_name"] = name_match.group(1)
        extracted["patient"]["last_name"] = name_match.group(2)

    # DOB
    dob_match = re.search(r"(?:DOB|date of birth|birth date)[:\s]+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", raw_text, re.IGNORECASE)
    if dob_match:
        extracted["patient"]["dob"] = dob_match.group(1)

    # Member ID
    member_match = re.search(r"(?:member|subscriber)\s*(?:id|#)[:\s]+([A-Z0-9]+)", raw_text, re.IGNORECASE)
    if member_match:
        extracted["insurance"]["member_id"] = member_match.group(1)

    # ICD-10
    icd_match = re.search(r"([A-Z]\d{2}(?:\.\d{1,2})?)", raw_text)
    if icd_match:
        extracted["diagnosis"]["icd10"] = icd_match.group(1)

    # NPI
    npi_match = re.search(r"(?:NPI)[:\s]+(\d{10})", raw_text, re.IGNORECASE)
    if npi_match:
        extracted["provider"]["npi"] = npi_match.group(1)

    return extracted
