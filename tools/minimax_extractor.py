"""High-level helpers to extract PA fields from intake PDFs via MiniMax."""

import json
import logging
from pathlib import Path
from typing import Any

from tools.minimax_client import MiniMaxClient, MiniMaxClientError

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "minimax"


def _extract_pdf_text_local(pdf_path: Path) -> str:
    """Extract raw text from a PDF using local tooling (no API call)."""
    try:
        import subprocess

        result = subprocess.run(
            ["pdftotext", str(pdf_path), "-"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Fallback: read raw bytes and attempt basic text extraction
    raw = pdf_path.read_bytes().decode("latin-1", errors="ignore")
    return raw


def extract_pdf_to_pa_fields(pdf_path: Path) -> dict[str, Any]:
    """Run a PDF through MiniMax and return a structured extraction dict."""
    client = MiniMaxClient()

    # Always extract local text as a fallback
    raw_text = _extract_pdf_text_local(pdf_path)
    file_id = "local_pdf"

    if getattr(client, "enabled", True):
        try:
            file_id = client.upload_file(pdf_path)
        except MiniMaxClientError:
            logger.warning("MiniMax upload failed, using local PDF text", exc_info=True)

    extracted = client.chat_extract_structured(raw_text)
    extracted.setdefault("source", {})["minimax_file_id"] = file_id
    return extracted


def save_extraction(mrn: str, extracted: dict[str, Any]) -> Path:
    """Persist extraction JSON to output/minimax/{mrn}_extraction.json."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{mrn}_extraction.json"
    with open(path, "w") as f:
        json.dump(extracted, f, indent=2, default=str)
    return path
