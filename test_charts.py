"""Tests of the money text and the chart (no network).

Run with:  uv run pytest
"""

from datetime import date, timedelta

from charts import (
    TOP_ROOM,
    bars_svg,
    format_duration,
    format_money,
    progress_html,
)
from usage_api import DaySpend


def test_amounts_under_a_cent_stay_visible():
    assert format_money(0.0042195) == "$0.0042"
    assert format_money(0.00004) == "&lt;$0.0001"


def test_zero_missing_and_normal_amounts():
    assert format_money(0) == "$0.00"
    assert format_money(None) == "$0.00"
    assert format_money(0.01) == "$0.01"
    assert format_money(1234.5) == "$1,234.50"


def test_minus_comes_before_the_dollar_sign():
    assert format_money(-0.5) == "-$0.50"


def test_average_label_stays_inside_the_picture():
    # The average is above the only bar, so its line is at y=0 and its
    # label at y=-5.
    svg = bars_svg([DaySpend(date(2026, 12, 16), 0.1, False)], avg=0.5)
    assert 'y="-5.0"' in svg
    # Offset + font size
    assert f'viewBox="0 {-TOP_ROOM} ' in svg and TOP_ROOM >= 5 + 11


def test_duration_has_no_fractions():
    assert format_duration(timedelta(minutes=5, seconds=12.7)) == "0:05:12"


def test_progress_bar_never_leaves_its_frame():
    assert "width:50.0%" in progress_html(
        "Budget used", "$5.00 of $10.00", 0.5, "red"
    )
    over = progress_html("Budget used", "$12.00 of $10.00", 1.2, "red")
    # The bar is full, the number is honest
    assert "width:100.0%" in over and "(120.0%)" in over
