"""
Browser Use Cloud client compatibility helpers.

Uses the documented v3 SDK when available and falls back to the legacy import
shape used by older tests and local environments.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

_missing_error: Exception | None = None
_legacy_client_cls = None
_v3_client_cls = None
_sdk_flavor = "missing"

try:
    from browser_use_sdk.v3 import AsyncBrowserUse as _BrowserUseV3

    _v3_client_cls = _BrowserUseV3
    _sdk_flavor = "v3"
except Exception as exc_v3:  # noqa: BLE001
    try:
        from browser_use_sdk import AsyncBrowserUse as _BrowserUseLegacy

        _legacy_client_cls = _BrowserUseLegacy
        _sdk_flavor = "legacy"
    except Exception as exc_legacy:  # noqa: BLE001
        _missing_error = exc_legacy
    else:
        _missing_error = exc_v3


BROWSER_USE_SDK_FLAVOR = _sdk_flavor


def _extract_message_url(message: Any) -> str:
    direct_url = getattr(message, "url", None)
    if direct_url:
        return str(direct_url)

    data = getattr(message, "data", None)
    if isinstance(data, dict):
        value = data.get("url") or data.get("page_url")
        if value:
            return str(value)

    return ""


class _V3TaskHandle:
    def __init__(self, run: Any, task_id: str):
        self._run = run
        self.id = task_id
        self._message_count = 0

    async def stream(self, interval: int = 2):
        del interval  # v3 run() already owns the polling loop
        async for message in self._run:
            self._message_count += 1
            yield SimpleNamespace(
                number=self._message_count,
                next_goal=getattr(message, "summary", "") or getattr(message, "type", ""),
                status=getattr(message, "type", ""),
                url=_extract_message_url(message),
                raw=message,
            )

    @property
    def result(self) -> Any | None:
        return getattr(self._run, "result", None)


class _V3SessionsAdapter:
    def __init__(self, client: "_V3ClientAdapter"):
        self._client = client

    async def create_session(self, **kwargs: Any) -> Any:
        return await self._client._client.sessions.create(**kwargs)

    async def update_session(self, session_id: str, action: str = "stop", **kwargs: Any) -> Any:
        if action != "stop":
            raise ValueError(f"Unsupported Browser Use session action: {action}")
        return await self._client._client.sessions.stop(session_id, **kwargs)


class _V3TasksAdapter:
    def __init__(self, client: "_V3ClientAdapter"):
        self._client = client

    async def create_task(self, **kwargs: Any) -> _V3TaskHandle:
        task_prompt = kwargs.pop("task")
        session_id = kwargs.get("session_id")
        model = kwargs.pop("model", None) or kwargs.pop("llm", None)
        if "sensitive_data" not in kwargs and "secrets" in kwargs:
            kwargs["sensitive_data"] = kwargs.pop("secrets")
        run = self._client._client.run(task_prompt, model=model, **kwargs)
        task_id = str(getattr(run, "session_id", None) or session_id or f"session-{id(run)}")
        handle = _V3TaskHandle(run, task_id)
        self._client._tasks[task_id] = handle
        return handle

    async def get_task(self, task_id: str) -> Any:
        handle = self._client._tasks.get(task_id)
        if handle and handle.result is not None:
            return handle.result
        return await self._client._client.sessions.get(task_id)


class _V3ClientAdapter:
    def __init__(self, api_key: str | None = None):
        if _v3_client_cls is None:
            raise RuntimeError("Browser Use v3 SDK is unavailable")
        self._client = _v3_client_cls(api_key=api_key)
        self._tasks: dict[str, _V3TaskHandle] = {}
        self.sessions = _V3SessionsAdapter(self)
        self.tasks = _V3TasksAdapter(self)

    async def close(self) -> None:
        close = getattr(self._client, "close", None)
        if close is not None:
            await close()


class AsyncBrowserUse:
    def __init__(self, api_key: str | None = None):
        if _sdk_flavor == "v3":
            self._adapter = _V3ClientAdapter(api_key=api_key)
        elif _sdk_flavor == "legacy":
            if _legacy_client_cls is None:
                raise RuntimeError("Browser Use legacy SDK is unavailable")
            self._adapter = _legacy_client_cls(api_key=api_key)
        else:
            raise RuntimeError(
                "browser-use-sdk is not installed. Install `browser-use-sdk` "
                "and use the Cloud SDK documented at https://docs.browser-use.com/cloud/llms.txt."
            ) from _missing_error

    def __getattr__(self, item: str) -> Any:
        return getattr(self._adapter, item)

    async def close(self) -> None:
        close = getattr(self._adapter, "close", None)
        if close is not None:
            await close()
