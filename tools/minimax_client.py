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

    def extract_fields_from_pdf(self, pdf_path: Path) -> dict[str, Any]:
        """Upload PDF to MiniMax and extract PA-relevant fields."""
        if not self.enabled:
            raise MiniMaxClientError("MINIMAX_API_KEY is not configured")
        raise NotImplementedError("MiniMax extraction requires API key")


minimax_client = MiniMaxClient()
