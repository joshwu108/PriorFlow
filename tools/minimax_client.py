"""MiniMax API client for PDF ingestion and field extraction."""

import os
from pathlib import Path
from typing import Any

import httpx


class MiniMaxClientError(Exception):
    """Raised when the MiniMax API returns an error or is misconfigured."""


class MiniMaxClient:
    """Thin wrapper around the MiniMax multimodal API."""

    def __init__(self) -> None:
        self.api_key = os.getenv("MINIMAX_API_KEY", "")
        self.base_url = os.getenv("MINIMAX_API_BASE_URL", "https://api.minimax.io")
        self.model = os.getenv("MINIMAX_MODEL", "MiniMax-M2")
        self.group_id = os.getenv("MINIMAX_GROUP_ID", "")
        self.file_purpose = os.getenv("MINIMAX_FILE_PURPOSE", "pa_chart_ingestion")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def _extract_file_id(payload: dict[str, Any]) -> str:
        file_payload = payload.get("file")
        if not isinstance(file_payload, dict) or file_payload.get("file_id") in (None, ""):
            raise MiniMaxClientError("MiniMax response missing file_id")
        return str(file_payload["file_id"])

    @staticmethod
    def _raise_for_base_resp_error(payload: dict[str, Any]) -> None:
        base_resp = payload.get("base_resp")
        if not isinstance(base_resp, dict):
            return
        status_code = base_resp.get("status_code")
        status_msg = base_resp.get("status_msg", "")
        if status_code not in (0, "0", None):
            raise MiniMaxClientError(f"MiniMax API error {status_code}: {status_msg}")

    def _headers(self) -> dict[str, str]:
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.group_id:
            headers["MM-Group-ID"] = self.group_id
        return headers

    def upload_file(self, file_path: Path) -> str:
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")

        with file_path.open("rb") as f:
            response = httpx.post(
                f"{self.base_url.rstrip('/')}/v1/files/upload",
                headers=self._headers(),
                files={"file": (file_path.name, f, "application/pdf")},
                data={"purpose": self.file_purpose},
                timeout=30.0,
            )
        response.raise_for_status()
        payload = response.json()
        self._raise_for_base_resp_error(payload)
        return self._extract_file_id(payload)

    def chat_extract_structured(self, raw_text: str) -> dict[str, Any]:
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")

        prompt = (
            "Extract prior-authorization intake data from this chart text and return JSON with keys "
            "patient, insurance, diagnosis, medication, provider, clinical_support, confidence, missing_fields, source. "
            "Use empty strings or empty collections when unknown.\n\n"
            f"{raw_text[:12000]}"
        )
        response = httpx.post(
            f"{self.base_url.rstrip('/')}/v1/text/chatcompletion_v2",
            headers={**self._headers(), "Content-Type": "application/json"},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
            },
            timeout=60.0,
        )
        response.raise_for_status()
        payload = response.json()
        self._raise_for_base_resp_error(payload)

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise MiniMaxClientError("MiniMax response missing choices")
        message = choices[0].get("message", {})
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise MiniMaxClientError("MiniMax response missing structured content")
        import json

        return json.loads(content)

    def extract_fields_from_pdf(self, pdf_path: Path) -> dict[str, Any]:
        """Upload PDF to MiniMax and extract PA-relevant fields."""
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")
        file_id = self.upload_file(pdf_path)
        extracted = self.chat_extract_structured(f"Uploaded PDF file id: {file_id}")
        source = extracted.setdefault("source", {})
        if isinstance(source, dict):
            source.setdefault("minimax_file_id", file_id)
        return extracted


minimax_client = MiniMaxClient()
