"""API key authentication for multi-tenant access control."""

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader

from server.config import settings

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_api_key(
    api_key: str | None = Security(_api_key_header),
) -> str | None:
    """Validate the X-API-Key header when PRIORFLOW_API_KEY is configured.

    If no API key is configured on the server (local dev), authentication is
    skipped and all requests are allowed through.
    """
    if not settings.PRIORFLOW_API_KEY:
        return None

    if not api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")

    if api_key != settings.PRIORFLOW_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")

    return api_key
