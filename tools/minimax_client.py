"""MiniMax API client for PDF ingestion and field extraction."""

import os
from pathlib import Path
from typing import Any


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
        """Extract and stringify file_id from a MiniMax upload response."""
        file_obj = payload.get("file") or {}
        file_id = file_obj.get("file_id")
        if file_id is None:
            raise MiniMaxClientError("MiniMax response missing file_id")
        return str(file_id)

    @staticmethod
    def _raise_for_base_resp_error(payload: dict[str, Any]) -> None:
        """Raise if the MiniMax base_resp indicates an error."""
        base_resp = payload.get("base_resp", {})
        status_code = base_resp.get("status_code", 0)
        if status_code != 0:
            msg = base_resp.get("status_msg", "unknown error")
            raise MiniMaxClientError(
                f"MiniMax API error {status_code}: {msg}"
            )

    def extract_fields_from_pdf(self, pdf_path: Path) -> dict[str, Any]:
        """Upload PDF to MiniMax and extract PA-relevant fields."""
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")
        raise NotImplementedError("MiniMax extraction requires API key")


minimax_client = MiniMaxClient()
