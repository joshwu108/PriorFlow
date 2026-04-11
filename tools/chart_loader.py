"""
Load patient chart data from local JSON files.

Used by all three agents and the orchestrator to access patient data.
"""

import json
from pathlib import Path

from shared.models import PatientChart

_CHARTS_DIR = Path(__file__).resolve().parent.parent / "data" / "charts"


def load_chart(mrn: str) -> PatientChart:
    """Load and validate a patient chart by MRN.

    Reads from data/charts/{mrn}.json and returns a validated PatientChart.
    Raises FileNotFoundError if the chart file does not exist.
    """
    chart_file = _CHARTS_DIR / f"{mrn}.json"
    if not chart_file.exists():
        raise FileNotFoundError(f"No chart file found for MRN {mrn} at {chart_file}")

    with open(chart_file) as f:
        data = json.load(f)

    return PatientChart(**data)


def list_available_charts() -> list[str]:
    """Return a list of MRNs that have chart files available.

    Scans data/charts/ for MRN-*.json files and returns the stems.
    """
    if not _CHARTS_DIR.exists():
        return []

    return sorted(p.stem for p in _CHARTS_DIR.glob("MRN-*.json"))
