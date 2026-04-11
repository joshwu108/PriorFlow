"""Load patient charts from the data/charts directory."""

import json
from pathlib import Path

from shared.models import PatientChart

DATA_DIR = Path(__file__).parent.parent / "data" / "charts"


def load_chart(mrn: str) -> PatientChart:
    """Load and validate a patient chart from disk."""
    chart_file = DATA_DIR / f"{mrn}.json"
    if not chart_file.exists():
        raise FileNotFoundError(f"Chart not found for MRN {mrn}: {chart_file}")
    with open(chart_file) as f:
        data = json.load(f)
    return PatientChart(**data)


def list_available_charts() -> list[str]:
    """Return all MRN identifiers that have a chart file."""
    return sorted(f.stem for f in DATA_DIR.glob("MRN-*.json"))
