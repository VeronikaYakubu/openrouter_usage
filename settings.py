"""Logic: the course dates picked on the page.

They are kept in data/settings.json.
No Streamlit in here. The API key is NOT a setting: it stays in .env.
"""

import json
from datetime import date
from pathlib import Path
from typing import NamedTuple

from runs import write_in_one_step

SETTINGS_FILE = Path(__file__).parent / "data" / "settings.json"


class CourseDates(NamedTuple):
    """First and last day of the course."""

    start: date
    end: date


def load_dates(path=SETTINGS_FILE):
    """Return the saved CourseDates.

    None if there are none, or if the file can't be read.
    """
    if not path.exists():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        dates = CourseDates(
            date.fromisoformat(saved["course_start"]),
            date.fromisoformat(saved["course_end"]),
        )
    except (KeyError, OSError, TypeError, ValueError):
        # Locked file; broken JSON is a ValueError
        return None
    return dates if dates.end > dates.start else None


def save_dates(start, end, path=SETTINGS_FILE):
    """Save the course dates; they replace the old ones.

    Raises ValueError if a date is missing or the end is not after the
    start.
    """
    if start is None or end is None:
        raise ValueError("Please pick both dates.")
    if end <= start:
        raise ValueError("The end must be after the start.")
    text = json.dumps(
        {"course_start": start.isoformat(), "course_end": end.isoformat()}
    )
    write_in_one_step(path, text.encode("utf-8"))
