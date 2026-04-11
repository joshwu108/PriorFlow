"""
Test configuration and shared fixtures.
Owned by Dev 1.
"""

import json
import sys
import types
from unittest.mock import AsyncMock, MagicMock

import pytest
from pathlib import Path

# ---------------------------------------------------------------------------
# Stub external packages that are not installed in the test environment so
# that agent modules can be imported without RuntimeError.
# ---------------------------------------------------------------------------

def _make_browser_use_stub() -> types.ModuleType:
    mod = types.ModuleType("browser_use_sdk")

    class _AsyncBrowserUse:  # noqa: D101
        def __init__(self, api_key: str | None = None):
            self.api_key = api_key
            self.sessions = MagicMock()
            self.tasks = MagicMock()

        async def close(self) -> None:  # noqa: D102
            pass

    mod.AsyncBrowserUse = _AsyncBrowserUse  # type: ignore[attr-defined]
    return mod


sys.modules.setdefault("browser_use_sdk", _make_browser_use_stub())

DATA_DIR = Path(__file__).parent.parent / "data"


@pytest.fixture
def sample_chart():
    """Load the Humira PA sample chart."""
    with open(DATA_DIR / "charts" / "MRN-00421.json") as f:
        return json.load(f)


@pytest.fixture
def sample_eligibility():
    """Load the sample eligibility result fixture."""
    with open(DATA_DIR / "fixtures" / "eligibility_sample.json") as f:
        return json.load(f)


@pytest.fixture
def sample_pa_submission():
    """Load the sample PA submission fixture."""
    with open(DATA_DIR / "fixtures" / "pa_submission_sample.json") as f:
        return json.load(f)
