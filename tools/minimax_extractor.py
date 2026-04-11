"""High-level helpers to extract PA fields from intake PDFs via MiniMax."""

import json
from pathlib import Path
from typing import Any

from tools.minimax_client import MiniMaxClient, MiniMaxClientError

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "minimax"


def extract_pdf_to_pa_fields(pdf_path: Path) -> dict[str, Any]:
    """Run a PDF through MiniMax and return a structured extraction dict."""
    client = MiniMaxClient()
    if not client.enabled:
        raise MiniMaxClientError(
            "MiniMax extraction unavailable — MINIMAX_API_KEY not set"
        )
    return client.extract_fields_from_pdf(pdf_path)


def save_extraction(mrn: str, extracted: dict[str, Any]) -> Path:
    """Persist extraction JSON to output/minimax/{mrn}_extraction.json."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{mrn}_extraction.json"
    with open(path, "w") as f:
        json.dump(extracted, f, indent=2, default=str)
    return path
