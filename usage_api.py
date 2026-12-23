"""Logic: talk to OpenRouter, keep a snapshot log, do the maths.

No Streamlit in here, so this file can also be used from a terminal
script or from another project.
"""

import csv
import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import requests

KEY_URL = "https://openrouter.ai/api/v1/key"
SNAPSHOT_FILE = Path(__file__).parent / "data" / "snapshots.csv"
# key_id: see key_fingerprint
SNAPSHOT_FIELDS = ["timestamp_utc", "usage", "usage_daily", "limit", "key_id"]

AMBER_AT = 0.80  # share of the limit used
RED_AT = 0.95
# About 10 years; beyond this an exact date means nothing
MAX_RUNWAY_DAYS = 3650
PACE_TOLERANCE = 0.05  # 5 percentage points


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


def key_fingerprint(api_key):
    """Return a short code that tells keys apart without revealing them.

    In: the API key. Out: "k_" and 8 characters, always the same for the
    same key.
    The "k_" (for "key") keeps Excel from reading a code like 01234567
    as a number. A hash can't be turned back into the key, so this is
    safe to write to the log.
    Does NOT check whether the key is valid.
    """
    return "k_" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:8]


def save_snapshot(info, key_id, path=SNAPSHOT_FILE, now=None):
    """Append one row (see SNAPSHOT_FIELDS) to the CSV log."""
    now = now or datetime.now(timezone.utc)
    path.parent.mkdir(parents=True, exist_ok=True)
    # An empty file needs a header too
    is_new = not path.exists() or path.stat().st_size == 0
    cut_off = not is_new and not path.read_bytes().endswith(b"\n")
    with path.open("a", newline="") as f:
        if cut_off:
            # Last line has no line break: do not glue the new row onto
            # it
            f.write("\n")
        writer = csv.DictWriter(f, fieldnames=SNAPSHOT_FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(
            {
                "timestamp_utc": now.isoformat(timespec="seconds"),
                "usage": info.get("usage", 0) or 0,
                "usage_daily": info.get("usage_daily", 0) or 0,
                "limit": "" if info.get("limit") is None else info["limit"],
                "key_id": key_id,
            }
        )


def should_save(info, snapshots, now):
    """Decide whether this API answer adds anything to the log.

    In: the API answer, the rows from load_snapshots, the time of the
    answer (UTC).
    Out: True for the first row, a new UTC day, a changed usage number,
    or if the last row has no key fingerprint yet.
    False for an answer without a total, or one older than the last row.
    Does NOT save anything, and does not look at the limit.
    """
    if info.get("usage") is None:
        # Logging it as $0 would look like a huge jump next time
        return False
    if not snapshots:
        return True
    last = snapshots[-1]
    # The page may hold an older (cached) answer than the one
    # snapshot.py just logged.
    if now <= last["time"]:
        return False
    # A row from before fingerprints: save one with a fingerprint, so
    # old rows get an owner.
    if not last["key_id"]:
        return True
    # A new day is saved even at $0, so the chart shows "nothing spent",
    # not "unknown".
    if last["time"].date() != now.date():
        return True
    return any(
        (info.get(field, 0) or 0) != last[field]
        for field in ("usage", "usage_daily")
    )


def load_snapshots(key_id, path=SNAPSHOT_FILE, now=None):
    """Read the rows of one API key from the CSV log.

    In: the fingerprint of the key, the path of the log; now (UTC) is
    only passed in by tests.
    Out: (the rows of this key with real types, number of damaged or
    future-dated lines skipped, counted over all keys).
    Does NOT repair or change the file.
    """
    if not path.exists():
        return [], 0
    now = now or datetime.now(timezone.utc)
    # Lines: (fingerprint or None, row or None if skipped)
    lines, skipped = [], 0
    with path.open(newline="") as f:
        # Naming the columns here means a missing or repeated header
        # can't break reading.
        for raw in csv.DictReader(f, fieldnames=SNAPSHOT_FIELDS):
            if raw["timestamp_utc"] == "timestamp_utc":
                # The header line itself
                continue
            row_key, row = raw["key_id"], None
            # A wrong fingerprint means a broken line; trusting it would
            # hide older rows.
            broken = bool(row_key) and not re.fullmatch(
                r"k_[0-9a-f]{8}", row_key
            )
            try:
                time = datetime.fromisoformat(raw["timestamp_utc"])
                if time.tzinfo is None:
                    # Typed by hand without +00:00; the column is UTC
                    time = time.replace(tzinfo=timezone.utc)
                # should_save refuses answers older than the last row,
                # so one row from the future (wrong clock, typing
                # mistake) would silently stop all saving.
                if time <= now and not broken:
                    row = {
                        "time": time,
                        "usage": float(raw["usage"]),
                        "usage_daily": float(raw["usage_daily"]),
                        # None in rows from before fingerprints
                        "key_id": row_key,
                    }
            except (TypeError, ValueError):
                # A missing column, or text that isn't a date/number
                pass
            if row is None:
                skipped += 1
            lines.append((None if broken else row_key, row))

    # Older rows have no fingerprint. They belong to the next key that
    # appears after them, so walk backwards and remember whose rows we
    # are in. A skipped line with a readable fingerprint still counts
    # here.
    owner, own_rows = key_id, []
    for row_key, row in reversed(lines):
        owner = row_key or owner
        if row and owner == key_id:
            own_rows.append(row)
    return own_rows[::-1], skipped  # [::-1] puts them back in time order


def daily_spend(snapshots, days=14, today=None):
    """Spend per UTC day for the last `days` days, oldest first.

    In: rows from load_snapshots, in time order.
    Out: a list of DaySpend. amount is None for days before the log
    began.
    Does NOT know the exact day of spending made while the app was
    closed for several days: it spreads that amount evenly and sets
    estimated=True.
    """
    today = today or datetime.now(timezone.utc).date()
    amounts, estimated = {}, set()

    # Part 1: usage_daily counts from UTC midnight, so a day's biggest
    # value is what was spent up to the last snapshot of that day.
    for s in snapshots:
        day = s["time"].date()
        amounts[day] = max(amounts.get(day, 0.0), s["usage_daily"])

    # Part 2: the all-time total also grows while the app is closed.
    # Compare each snapshot with the next one to find spending that part
    # 1 missed.
    for before, after in zip(snapshots, snapshots[1:]):
        first_day = before["time"].date()
        gap = (after["time"].date() - first_day).days
        if gap < 1:
            continue
        missing = after["usage"] - before["usage"] - after["usage_daily"]
        if missing < 1e-9:
            # Rounding noise, or a new key whose total starts again at 0
            missing = 0.0
        for offset in range(gap):
            day = first_day + timedelta(days=offset)
            amounts[day] = amounts.get(day, 0.0) + missing / gap
            # With a gap of one day, the money can only belong to
            # first_day: exact.
            if missing and gap > 1:
                estimated.add(day)

    window = [
        today - timedelta(days=offset) for offset in range(days - 1, -1, -1)
    ]
    return [
        DaySpend(day, amounts.get(day), day in estimated) for day in window
    ]


def average_per_day(info, per_day, today=None):
    """Average $ per day, and where the number came from.

    In: the API answer and the list from daily_spend.
    Out: (average, source text). Uses the log once it covers 3 full
    days; before that, OpenRouter's usage_weekly / days so far this
    week.
    Does NOT count today in the log average: an unfinished day would
    pull it down.
    """
    today = today or datetime.now(timezone.utc).date()
    known = [
        d.amount for d in per_day if d.amount is not None and d.day < today
    ]
    if len(known) >= 3:
        return sum(known) / len(known), f"your log, {len(known)} full days"
    # usage_weekly starts again every Monday (UTC); weekday() is 0 on
    # Monday.
    days_so_far = today.weekday() + 1
    this_week = info.get("usage_weekly", 0) or 0
    return this_week / days_so_far, f"this week / {days_so_far}"


def runway(remaining, avg_per_day, today=None):
    """Days left at the current pace and the date the money runs out.

    Out: (days, date); (0, today) when nothing is left;
    (None, None) when there is no limit or no spending;
    (MAX_RUNWAY_DAYS, None) when it lasts longer than that.
    Does NOT build far-away dates: Python's calendar stops at the year
    9999.
    """
    today = today or datetime.now(timezone.utc).date()
    if remaining is not None and remaining <= 0:
        # Can be negative: a call may overshoot
        return 0, today
    if remaining is None or avg_per_day <= 0:
        return None, None
    days_left = remaining / avg_per_day
    if days_left > MAX_RUNWAY_DAYS:
        return MAX_RUNWAY_DAYS, None
    return int(days_left), today + timedelta(days=int(days_left))


def share_used(info):
    """Share of the current limit used (0..1), None without a limit.

    Prefers limit_remaining, because the all-time usage is not
    comparable with a limit that resets (for example every month).
    """
    limit, remaining = info.get("limit"), info.get("limit_remaining")
    if limit is None:
        return None
    if limit <= 0:  # nothing may be spent; also avoids dividing by zero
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


def topup_state(info):
    """Say whether the key needs more credit.

    Out: None, "soon" (from AMBER_AT used) or "now".
    None also for a key without a limit, or with one that refills by
    itself.
    """
    share = share_used(info)
    if share is None or info.get("limit_reset"):
        return None
    if share >= 1:
        return "now"
    return "soon" if share >= AMBER_AT else None


def course_progress(start, end, today=None):
    """How much of the course is over.

    In: first and last day. Out: (days passed, total days, share 0..1).
    Stays at 0 before the start and at the total after the end.
    Raises ValueError if the end is not after the start.
    """
    total = (end - start).days
    if total <= 0:
        raise ValueError("The course must end after it starts.")
    # The local calendar day, not UTC: courses follow the calendar
    today = today or date.today()
    passed = min(max((today - start).days, 0), total)
    return passed, total, passed / total


def course_phase(start, end, today=None):
    """Return "before", "during" or "after" the course.

    The first and the last day count as "during".
    """
    today = today or date.today()
    if today < start:
        return "before"
    return "after" if today > end else "during"


def budget_pace(used, time):
    """Compare the share of the budget used with the course time.

    Out: "slower", "on pace" or "faster". Up to PACE_TOLERANCE more
    money than time is still "on pace"; otherwise the first cents on day
    one would raise an alarm.
    """
    if used > time + PACE_TOLERANCE:
        return "faster"
    return "on pace" if used >= time else "slower"
