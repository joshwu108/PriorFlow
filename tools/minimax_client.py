"""
MiniMax API client for structured PDF extraction.

Wraps the MiniMax HTTP API to upload files and extract structured
PA-relevant fields via chat-based extraction.

Used by the intake pipeline (tools/minimax_extractor.py).
"""

import logging
import os
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class MiniMaxClientError(Exception):
    """Raised when a MiniMax API call fails."""
    pass


class MiniMaxClient:
    """Thin wrapper around MiniMax API for file upload and chat extraction."""

    def __init__(self):
        self.api_key = os.getenv("MINIMAX_API_KEY", "")
        self.base_url = os.getenv("MINIMAX_API_BASE_URL", "https://api.minimax.io")
        self.model = os.getenv("MINIMAX_MODEL", "MiniMax-M2")
        self.file_purpose = os.getenv("MINIMAX_FILE_PURPOSE", "pa_chart_ingestion")
        self.group_id = os.getenv("MINIMAX_GROUP_ID", "")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def upload_file(self, file_path: Path) -> str:
        """Upload a file to MiniMax and return the file_id.

        Raises MiniMaxClientError if upload fails or file_id is missing.
        """
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY not configured")

        with httpx.Client(timeout=60.0) as client:
            with open(file_path, "rb") as f:
                response = client.post(
                    f"{self.base_url}/v1/files/upload",
                    files={"file": (file_path.name, f, "application/pdf")},
                    data={"purpose": self.file_purpose},
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
            response.raise_for_status()
            payload = response.json()

        self._raise_for_base_resp_error(payload)
        return self._extract_file_id(payload)

    def chat_extract_structured(self, raw_text: str) -> dict:
        """Send raw text to MiniMax chat API for structured field extraction.

        Returns a dict of extracted PA-relevant fields.
        Raises MiniMaxClientError on failure.
        """
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY not configured")

        extraction_prompt = (
            "Extract the following fields from this medical document text into a JSON object. "
            "Return ONLY valid JSON, no markdown formatting.\n\n"
            "Fields to extract:\n"
            "- patient.first_name\n"
            "- patient.last_name\n"
            "- patient.dob (YYYY-MM-DD format)\n"
            "- patient.gender\n"
            "- insurance.payer\n"
            "- insurance.member_id\n"
            "- insurance.bin\n"
            "- insurance.pcn\n"
            "- insurance.rx_group\n"
            "- diagnosis.icd10\n"
            "- diagnosis.description\n"
            "- medication.name\n"
            "- medication.dose\n"
            "- medication.frequency\n"
            "- provider.name\n"
            "- provider.npi\n"
            "- prior_therapies (list of strings)\n"
            "- labs (dict of name: value)\n\n"
            f"Document text:\n{raw_text}"
        )

        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"{self.base_url}/v1/text/chatcompletion_v2",
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You are a medical document parser. Extract structured data from clinical documents."},
                        {"role": "user", "content": extraction_prompt},
                    ],
                },
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
            response.raise_for_status()
            result = response.json()

        self._raise_for_base_resp_error(result)

        # Extract content from chat response
        try:
            content = result["choices"][0]["message"]["content"]
            import json
            # Strip markdown code fences if present
            content = content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1]
                content = content.rsplit("```", 1)[0]
            return json.loads(content)
        except (KeyError, IndexError, ValueError) as exc:
            raise MiniMaxClientError(f"Failed to parse extraction response: {exc}") from exc

    @staticmethod
    def _extract_file_id(payload: dict) -> str:
        """Extract file_id from MiniMax upload response.

        Handles both string and numeric file_id values.
        Raises MiniMaxClientError if file_id is missing.
        """
        file_data = payload.get("file", {})
        if not file_data or not isinstance(file_data, dict):
            raise MiniMaxClientError("Upload response missing file_id")

        file_id = file_data.get("file_id")
        if file_id is None:
            raise MiniMaxClientError("Upload response missing file_id")

        return str(file_id)

    @staticmethod
    def _raise_for_base_resp_error(payload: dict) -> None:
        """Check MiniMax base_resp for errors and raise if found."""
        base_resp = payload.get("base_resp", {})
        status_code = base_resp.get("status_code", 0)
        if status_code != 0:
            status_msg = base_resp.get("status_msg", "Unknown error")
            raise MiniMaxClientError(
                f"MiniMax API error {status_code}: {status_msg}"
            )
