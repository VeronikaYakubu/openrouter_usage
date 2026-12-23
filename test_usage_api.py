"""Run with:  uv run pytest   (tests the maths, no network needed)"""

from datetime import date, datetime, timezone

import pytest

import usage_api as api


def snap(day, hour, usage_daily):
    t = datetime(2026, 12, day, hour, tzinfo=timezone.utc)
    return {"time": t, "usage": 0.0, "usage_daily": usage_daily}


def test_daily_spend_takes_biggest_value_per_day():
    snaps = [snap(14, 9, 0.10), snap(14, 18, 0.40), snap(16, 12, 0.31)]
    per_day = api.daily_spend(snaps, days=3, today=date(2026, 12, 16))
    # snap() keeps the all-time total at 0, so nothing is missing on the
    # 15th: a known $0.
    assert per_day == [
        (date(2026, 12, 14), 0.40, False),
        (date(2026, 12, 15), 0.0, False),
        (date(2026, 12, 16), 0.31, False),
    ]


def test_average_falls_back_to_week_until_three_days_logged():
    per_day = [api.DaySpend(date(2026, 12, 16), 0.5, False)]
    wednesday = date(2026, 12, 16)  # third day of the week
    avg, source = api.average_per_day(
        {"usage_weekly": 0.6}, per_day, today=wednesday
    )
    assert round(avg, 2) == 0.20 and "week" in source


def test_average_uses_log_with_three_days():
    # The 17th is today and unfinished, so its $0 must not pull the
    # average down.
    per_day = [
        api.DaySpend(date(2026, 12, d), v, False)
        for d, v in [(14, 0.1), (15, 0.2), (16, 0.3), (17, 0.0)]
    ]
    avg, source = api.average_per_day(
        {"usage_weekly": 99}, per_day, today=date(2026, 12, 17)
    )
    assert round(avg, 2) == 0.20 and "log" in source


def test_runway():
    assert api.runway(10.0, 0.5, today=date(2026, 12, 16)) == (
        20,
        date(2027, 1, 5),
    )
    assert api.runway(None, 0.5) == (None, None)
    assert api.runway(10.0, 0) == (None, None)
    # Would pass the year 9999
    assert api.runway(10.0, 0.000003) == (api.MAX_RUNWAY_DAYS, None)


def test_status_levels():
    assert api.status_level(0.5) == "ok"
    assert api.status_level(0.8) == "amber"
    assert api.status_level(0.96) == "red"
    assert api.status_level(None) == "ok"


def test_snapshot_round_trip(tmp_path):
    path = tmp_path / "s.csv"
    api.save_snapshot(
        {"usage": 6.42, "usage_daily": 0.31, "limit": 25},
        key_id="k_aaaaaaaa",
        path=path,
    )
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert skipped == 0
    assert rows[0]["usage"] == 6.42 and rows[0]["usage_daily"] == 0.31


def test_should_save_only_when_something_changed():
    log = [
        {
            "time": datetime(2026, 12, 16, 9, tzinfo=timezone.utc),
            "usage": 1.0,
            "usage_daily": 0.2,
            "key_id": "k_aaaaaaaa",
        }
    ]
    same = {"usage": 1.0, "usage_daily": 0.2}
    later = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)
    next_day = datetime(2026, 12, 17, 0, 1, tzinfo=timezone.utc)
    assert api.should_save(same, [], later)  # empty log
    assert not api.should_save(same, log, later)  # nothing new
    assert api.should_save({"usage": 1.1, "usage_daily": 0.3}, log, later)
    assert api.should_save(same, log, next_day)  # new UTC day


def total(day, usage, usage_daily=0.0):
    return {
        "time": datetime(2026, 12, day, 9, tzinfo=timezone.utc),
        "usage": usage,
        "usage_daily": usage_daily,
    }


def test_spending_after_the_last_snapshot_belongs_to_that_day():
    per_day = api.daily_spend(
        [total(15, 1.0, 0.25), total(16, 1.5)],
        days=2,
        today=date(2026, 12, 16),
    )
    assert per_day == [
        (date(2026, 12, 15), 0.75, False),
        (date(2026, 12, 16), 0.0, False),
    ]


def test_spending_while_closed_for_days_is_spread_and_marked():
    per_day = api.daily_spend(
        [total(14, 0.0), total(16, 1.0)], days=4, today=date(2026, 12, 16)
    )
    assert [d.amount for d in per_day] == [None, 0.5, 0.5, 0.0]
    assert [d.estimated for d in per_day] == [False, True, True, False]


def test_a_new_key_never_gives_negative_spending():
    per_day = api.daily_spend(
        [total(15, 5.0), total(16, 0.0)], days=2, today=date(2026, 12, 16)
    )
    assert [d.amount for d in per_day] == [0.0, 0.0]


def test_damaged_lines_are_skipped_and_counted(tmp_path):
    path = tmp_path / "s.csv"
    # No header, cut-off line
    path.write_text("2026-12-16T09:00:00+00:00,1.0,0.5,10\n2026-12-\n")
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert len(rows) == 1 and skipped == 1


def test_empty_file_gets_a_header(tmp_path):
    path = tmp_path / "s.csv"
    path.touch()
    api.save_snapshot({"usage": 1}, key_id="k_aaaaaaaa", path=path)
    assert path.read_text().startswith("timestamp_utc")


def test_share_used_follows_the_current_limit():
    # Monthly limit
    assert (
        api.share_used({"usage": 25, "limit": 10, "limit_remaining": 9}) == 0.1
    )
    assert api.share_used({"usage": 5, "limit": 10}) == 0.5
    assert api.share_used({"usage": 5, "limit": None}) is None


def test_used_up_limit_means_zero_days_not_negative():
    today = date(2026, 12, 16)
    assert api.runway(-0.5, 0.1, today=today) == (0, today)
    assert api.runway(0, 0, today=today) == (0, today)


def test_zero_limit_counts_as_fully_used():
    assert (
        api.share_used({"usage": 0, "limit": 0, "limit_remaining": 0}) == 1.0
    )


def test_should_save_refuses_older_and_empty_answers():
    after_midnight = datetime(2026, 12, 17, 0, 0, 5, tzinfo=timezone.utc)
    log = [
        {
            "time": after_midnight,
            "usage": 2.0,
            "usage_daily": 0.0,
            "key_id": "k_aaaaaaaa",
        }
    ]
    cached = datetime(2026, 12, 16, 23, 59, 30, tzinfo=timezone.utc)
    assert not api.should_save({"usage": 1.0, "usage_daily": 1.0}, log, cached)
    assert not api.should_save({"usage": None}, [], cached)


def test_time_without_zone_is_read_as_utc(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text("2026-12-17T23:59:00,1.0,0.5,10\n")  # a row typed by hand
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert (
        rows[0]["time"] == datetime(2026, 12, 17, 23, 59, tzinfo=timezone.utc)
        and skipped == 0
    )


def test_future_row_is_skipped_so_saving_goes_on(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(
        "2026-12-16T09:00:00+00:00,1.0,0.5,10\n2062-12-16T09:00:00+00:00,1.0,0.5,10\n"
    )
    now = datetime(2026, 12, 16, 10, tzinfo=timezone.utc)
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path, now=now)
    assert len(rows) == 1 and skipped == 1
    assert api.should_save({"usage": 1.1, "usage_daily": 0.6}, rows, now)


def test_fingerprint_is_stable_and_hides_the_key():
    code = api.key_fingerprint("first-key")
    assert (
        code
        == api.key_fingerprint("first-key")
        != api.key_fingerprint("second-key")
    )
    assert len(code) == 10 and code.startswith("k_")


def test_each_key_sees_only_its_own_rows(tmp_path):
    path = tmp_path / "s.csv"
    for hour, key_id, usage in [
        (8, "k_aaaaaaaa", 1.0),
        (9, "k_bbbbbbbb", 8.0),
        (10, "k_aaaaaaaa", 1.5),
    ]:
        api.save_snapshot(
            {"usage": usage},
            key_id,
            path=path,
            now=datetime(2026, 12, 16, hour, tzinfo=timezone.utc),
        )
    assert [r["usage"] for r in api.load_snapshots("k_aaaaaaaa", path)[0]] == [
        1.0,
        1.5,
    ]
    assert [r["usage"] for r in api.load_snapshots("k_bbbbbbbb", path)[0]] == [
        8.0
    ]
    # A new key starts empty
    assert api.load_snapshots("k_cccccccc", path) == ([], 0)


def test_rows_without_fingerprint_belong_to_the_next_key(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(
        "timestamp_utc,usage,usage_daily,limit\n2026-12-16T08:00:00+00:00,1.0,0.5,10\n"
    )
    now = datetime(2026, 12, 16, 9, tzinfo=timezone.utc)
    same = {"usage": 1.0, "usage_daily": 0.5}
    old_rows, _ = api.load_snapshots("k_aaaaaaaa", path)
    assert len(old_rows) == 1
    # Nothing changed, but one row with a fingerprint is needed to claim
    # the old one.
    assert api.should_save(same, old_rows, now)
    api.save_snapshot(same, "k_aaaaaaaa", path=path, now=now)
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert len(rows) == 2 and skipped == 0
    assert not api.should_save(same, rows, now.replace(hour=10))
    # Another key can't claim it any more
    assert api.load_snapshots("k_bbbbbbbb", path) == ([], 0)


def test_new_row_after_a_missing_line_break_keeps_all_history(tmp_path):
    path = tmp_path / "s.csv"
    # No line break at the end
    path.write_text("2026-12-16T08:00:00+00:00,1.0,0.5,10")
    api.save_snapshot(
        {"usage": 1.2},
        "k_aaaaaaaa",
        path=path,
        now=datetime(2026, 12, 16, 9, tzinfo=timezone.utc),
    )
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert [r["usage"] for r in rows] == [1.0, 1.2] and skipped == 0


def test_wrong_fingerprint_is_a_damaged_line_and_hides_nothing(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(
        "2026-12-16T08:00:00+00:00,1.0,0.5,10\n"
        "2026-12-16T09:00:00+00:00,1.0,0.5,102026-12-16T10:00:00+00:00,1.2,0.2,10,k_aaaaaaaa\n"
    )
    rows, skipped = api.load_snapshots("k_aaaaaaaa", path)
    assert len(rows) == 1 and skipped == 1


def test_future_row_still_marks_the_owner_of_older_rows(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text(
        "2026-12-16T08:00:00+00:00,1.0,0.5,10\n"
        "2062-12-16T09:00:00+00:00,1.0,0.5,10,k_aaaaaaaa\n"
    )
    assert len(api.load_snapshots("k_aaaaaaaa", path)[0]) == 1
    # Not key B's history
    assert api.load_snapshots("k_bbbbbbbb", path) == ([], 1)


def test_topup_flag_starts_at_80_percent():
    def key(remaining, **more):
        return {"usage": 1, "limit": 10, "limit_remaining": remaining} | more

    assert api.topup_state(key(2.01)) is None
    assert api.topup_state(key(2)) == "soon"
    assert api.topup_state(key(0)) == api.topup_state(key(-0.5)) == "now"
    # Refills by itself
    assert api.topup_state(key(1, limit_reset="monthly")) is None
    assert api.topup_state({"usage": 50, "limit": None}) is None


def test_course_progress():
    start, end = date(2026, 12, 1), date(2027, 3, 5)
    passed, total, share = api.course_progress(
        start, end, today=date(2026, 12, 10)
    )
    assert (passed, total) == (9, 94) and round(share, 3) == 0.096
    assert api.course_progress(start, end, today=date(2026, 11, 20)) == (
        0,
        94,
        0,
    )
    assert api.course_progress(start, end, today=date(2028, 1, 1)) == (
        94,
        94,
        1,
    )
    with pytest.raises(ValueError):
        api.course_progress(end, start)


def test_budget_pace():
    assert api.budget_pace(used=0.10, time=0.50) == "slower"
    # First cents on day one
    assert api.budget_pace(used=0.003, time=0) == "on pace"
    assert api.budget_pace(used=0.80, time=0.50) == "faster"


def test_course_phase_includes_first_and_last_day():
    start, end = date(2026, 12, 1), date(2027, 3, 5)
    phases = [
        api.course_phase(start, end, today=day)
        for day in (date(2026, 11, 30), start, end, date(2027, 3, 6))
    ]
    assert phases == ["before", "during", "during", "after"]


def test_equal_money_and_time_is_on_pace():
    assert api.budget_pace(used=1.0, time=1.0) == "on pace"
