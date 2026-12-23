"""Logic: talk to OpenRouter, keep a snapshot log, do the maths.

No Streamlit in here, so this file can also be used from a terminal script
or from another project.
"""
import csv
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import requests

KEY_URL = "https://openrouter.ai/api/v1/key"
SNAPSHOT_FILE = Path(__file__).parent / "data" / "snapshots.csv"
SNAPSHOT_FIELDS = ["timestamp_utc", "usage", "usage_daily", "limit"]

AMBER_AT = 0.80   # share of the limit used
RED_AT = 0.95
MAX_RUNWAY_DAYS = 3650   # about 10 years; beyond this an exact date means nothing


class DaySpend(NamedTuple):
    """One bar of the chart. amount is None when unknown."""
    day: date
    amount: float | None
    estimated: bool


def get_key_info(api_key, timeout=10):
    """Ask OpenRouter about the key. Returns the "data" dict.

    Raises requests.HTTPError on a bad key (401) or other HTTP errors,
    and requests.RequestException if the network fails.
    """
    response = requests.get(
        KEY_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()["data"]


def save_snapshot(info, path=SNAPSHOT_FILE, now=None):
    """Append one row (time, usage, usage_daily, limit) to the CSV log."""
    now = now or datetime.now(timezone.utc)
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists() or path.stat().st_size == 0   # an empty file needs a header too
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SNAPSHOT_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow({
            "timestamp_utc": now.isoformat(timespec="seconds"),
            "usage": info.get("usage", 0) or 0,
            "usage_daily": info.get("usage_daily", 0) or 0,
            "limit": "" if info.get("limit") is None else info["limit"],
        })


def should_save(info, snapshots, now):
    """Decide whether this API answer adds anything to the log.

    In: the API answer, the rows from load_snapshots, the time of the answer (UTC).
    Out: True for the first row, a new UTC day, or a changed usage number.
    False for an answer without a total, or one older than the last row.
    Does NOT save anything, and does not look at the limit.
    """
    if info.get("usage") is None:   # logging it as $0 would look like a huge jump next time
        return False
    if not snapshots:
        return True
    last = snapshots[-1]
    # The page may hold an older (cached) answer than the one snapshot.py just logged.
    if now <= last["time"]:
        return False
    # A new day is saved even at $0, so the chart shows "nothing spent", not "unknown".
    if last["time"].date() != now.date():
        return True
    return any((info.get(field, 0) or 0) != last[field] for field in ("usage", "usage_daily"))


def load_snapshots(path=SNAPSHOT_FILE, now=None):
    """Read the CSV log.

    In: the path of the log; now (UTC) is only passed in by tests.
    Out: (rows with real types, number of damaged or future-dated lines skipped).
    Does NOT repair or change the file.
    """
    if not path.exists():
        return [], 0
    now = now or datetime.now(timezone.utc)
    rows, skipped = [], 0
    with path.open(newline="") as f:
        # Naming the columns here means a missing or repeated header can't break reading.
        for row in csv.DictReader(f, fieldnames=SNAPSHOT_FIELDS):
            if row["timestamp_utc"] == "timestamp_utc":   # the header line itself
                continue
            try:
                time = datetime.fromisoformat(row["timestamp_utc"])
                if time.tzinfo is None:   # typed by hand without +00:00; the column is UTC
                    time = time.replace(tzinfo=timezone.utc)
                # should_save refuses answers older than the last row, so one row from the
                # future (wrong clock, typing mistake) would silently stop all saving.
                if time > now:
                    skipped += 1
                    continue
                rows.append({
                    "time": time,
                    "usage": float(row["usage"]),
                    "usage_daily": float(row["usage_daily"]),
                })
            except (TypeError, ValueError):   # a missing column, or text that isn't a date/number
                skipped += 1
    return rows, skipped


def daily_spend(snapshots, days=14, today=None):
    """Spend per UTC day for the last `days` days, oldest first.

    In: rows from load_snapshots, in time order.
    Out: a list of DaySpend. amount is None for days before the log began.
    Does NOT know the exact day of spending made while the app was closed for
    several days: it spreads that amount evenly and sets estimated=True.
    """
    today = today or datetime.now(timezone.utc).date()
    amounts, estimated = {}, set()

    # Part 1: usage_daily counts from UTC midnight, so a day's biggest value is
    # what was spent up to the last snapshot of that day.
    for s in snapshots:
        day = s["time"].date()
        amounts[day] = max(amounts.get(day, 0.0), s["usage_daily"])

    # Part 2: the all-time total also grows while the app is closed. Compare each
    # snapshot with the next one to find spending that part 1 missed.
    for before, after in zip(snapshots, snapshots[1:]):
        first_day = before["time"].date()
        gap = (after["time"].date() - first_day).days
        if gap < 1:
            continue
        missing = after["usage"] - before["usage"] - after["usage_daily"]
        if missing < 1e-9:   # rounding noise, or a new key whose total starts again at 0
            missing = 0.0
        for offset in range(gap):
            day = first_day + timedelta(days=offset)
            amounts[day] = amounts.get(day, 0.0) + missing / gap
            # With a gap of one day, the money can only belong to first_day: exact.
            if missing and gap > 1:
                estimated.add(day)

    window = [today - timedelta(days=offset) for offset in range(days - 1, -1, -1)]
    return [DaySpend(day, amounts.get(day), day in estimated) for day in window]


def average_per_day(info, per_day, today=None):
    """Average $ per day, and where the number came from.

    In: the API answer and the list from daily_spend.
    Out: (average, source text). Uses the log once it covers 3 full days;
    before that, OpenRouter's usage_weekly / days so far this week.
    Does NOT count today in the log average: an unfinished day would pull it down.
    """
    today = today or datetime.now(timezone.utc).date()
    known = [d.amount for d in per_day if d.amount is not None and d.day < today]
    if len(known) >= 3:
        return sum(known) / len(known), f"your log, {len(known)} full days"
    # usage_weekly starts again every Monday (UTC); weekday() is 0 on Monday.
    days_so_far = today.weekday() + 1
    return (info.get("usage_weekly", 0) or 0) / days_so_far, f"this week / {days_so_far}"


def runway(remaining, avg_per_day, today=None):
    """Days left at the current pace and the date the money runs out.

    Out: (days, date); (0, today) when nothing is left;
    (None, None) when there is no limit or no spending;
    (MAX_RUNWAY_DAYS, None) when it lasts longer than that.
    Does NOT build far-away dates: Python's calendar stops at the year 9999.
    """
    today = today or datetime.now(timezone.utc).date()
    if remaining is not None and remaining <= 0:   # can be negative: a call may overshoot
        return 0, today
    if remaining is None or avg_per_day <= 0:
        return None, None
    days_left = remaining / avg_per_day
    if days_left > MAX_RUNWAY_DAYS:
        return MAX_RUNWAY_DAYS, None
    return int(days_left), today + timedelta(days=int(days_left))


def share_used(info):
    """Share of the current limit used (0..1), or None when there is no limit.

    Prefers limit_remaining, because the all-time usage is not comparable with
    a limit that resets (for example every month).
    """
    limit, remaining = info.get("limit"), info.get("limit_remaining")
    if limit is None:
        return None
    if limit <= 0:   # nothing may be spent; also avoids dividing by zero
        return 1.0
    if remaining is None:
        return (info.get("usage", 0) or 0) / limit
    return (limit - remaining) / limit


def status_level(used_share):
    """'ok', 'amber' or 'red' for the share of the limit used (0..1)."""
    if used_share is None:
        return "ok"
    if used_share >= RED_AT:
        return "red"
    if used_share >= AMBER_AT:
        return "amber"
    return "ok"


def batch_end_from_env():
    """Optional BATCH_END=YYYY-MM-DD in .env, to compare with the runway.

    Raises ValueError when the date has another format.
    """
    value = os.getenv("BATCH_END")
    return date.fromisoformat(value) if value else None
