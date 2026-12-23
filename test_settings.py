"""Tests of the course dates, in a temporary folder.

Run with:  uv run pytest
"""

from datetime import date

import pytest

import settings

START, END = date(2026, 12, 1), date(2027, 3, 5)


def test_dates_round_trip(tmp_path):
    # The folder does not exist yet
    path = tmp_path / "data" / "settings.json"
    assert settings.load_dates(path) is None
    settings.save_dates(START, END, path)
    assert settings.load_dates(path) == (START, END)


@pytest.mark.parametrize(
    "start, end", [(None, END), (START, None), (END, START), (START, START)]
)
def test_unusable_dates_are_refused_and_the_old_ones_stay(
    tmp_path, start, end
):
    path = tmp_path / "settings.json"
    settings.save_dates(START, END, path)
    with pytest.raises(ValueError):
        settings.save_dates(start, end, path)
    assert settings.load_dates(path) == (START, END)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        '{"course_start": "2026-12-01"}',
        '{"course_start": "01.12.2026", "course_end": "2027-03-05"}',
        '{"course_start": "2027-03-05", "course_end": "2026-12-01"}',
    ],
)
def test_damaged_settings_count_as_none(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_text(text)
    assert settings.load_dates(path) is None


def test_locked_file_counts_as_none(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings.save_dates(START, END, path)

    def locked(self, encoding):
        raise PermissionError("locked")

    monkeypatch.setattr(settings.Path, "read_text", locked)
    assert settings.load_dates(path) is None
