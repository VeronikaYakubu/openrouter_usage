"""Logic: measure what one run cost.

Cost = the key's all-time total after the run minus the total before.
OpenRouter counts calls late, so the cost is read some minutes after
Stop: running -> stop_run -> waiting -> settle_run -> saved.
No API calls and no Streamlit in here: the caller passes in the total
and the time.
"""

import csv
import io
import json
import re
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from threading import Lock
from typing import NamedTuple

DATA_DIR = Path(__file__).parent / "data"
OPEN_RUN_FILE = "current_run.json"  # from Start until the cost is saved
RUNS_FILE = "runs.csv"
RUN_FIELDS = ["name", "started_utc", "finished_utc", "cost"]
# Written in the cost column. A word, not an empty cell: that would look
# the same as a line that was cut off.
UNKNOWN_COST = "unknown"
# How long after Stop the cost is read. Our own choice: the longest
# delay in 5 runs was 97 s, and OpenRouter promises no maximum.
# Keep MIN_WAIT < MAX_WAIT < TOO_LATE, or runs lose their cost.
MIN_WAIT = timedelta(minutes=2)  # the last call may be counted late
MAX_WAIT = timedelta(minutes=5)  # then give up if nothing was counted
# Without a usable answer, keep trying until here. Later, the total may
# include other spending.
TOO_LATE = timedelta(minutes=10)
MAX_NAME = 200  # characters; stops a whole prompt pasted by mistake


FILES_LOCK = Lock()


def one_at_a_time(function):
    """Let only one browser tab at a time change the run files.

    Used as @one_at_a_time above a function. Every open tab refreshes by
    itself; without this, two tabs could save the same run twice. The
    second tab waits a moment and then sees what the first one did.
    A locked function must NOT call another locked one: it would wait
    for itself. Does NOT protect against a second copy of the app.
    """

    @wraps(function)  # keeps the name and docstring of the function
    def locked(*args, **kwargs):
        with FILES_LOCK:
            return function(*args, **kwargs)

    return locked


class Run(NamedTuple):
    """One finished run.

    cost is in $, or None if OpenRouter never reported one. None is not
    0: an unknown cost must not look like a free run.
    """

    name: str
    started: datetime
    finished: datetime
    cost: float | None

    @property
    def duration(self):
        """Time between Start and Stop, as a timedelta."""
        return self.finished - self.started


# What must never appear on the page, even if someone pastes it as a run
# name.
SECRET = re.compile(
    r"""
    # OpenRouter or Anthropic key, even glued to a word
      sk-(?:or-v|ant-[a-z]+)\d[\w.…*-]*
    # other forms; not inside words like "task-or-"
    | (?<![a-z0-9])sk-(?:or|ant|proj)-[\w.…*-]+
    # any shortened sk- key
    | (?<![a-z0-9])sk-[\w-]*(?:\.{3}|…)[\w-]*
    # Google, Groq, GitHub, Hugging Face
    | (?:AIza|gsk_|ghp_|github_pat_|hf_)[\w-]{16,}
    # 20+ letters and digits without a break
    | [\w-]*(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{20,}[\w-]*
    # a shortened key without its start
    | [0-9a-f]{3,}(?:\.{3}|…)[0-9a-f]{3,}
    # a long code: a key without its start
    | [0-9a-f]{24,}
    # our own key fingerprint
    | (?<![a-z0-9])k_[0-9a-f]{8}
""",
    re.VERBOSE | re.IGNORECASE,
)


def hide_secrets(text):
    """Replace everything that looks like an API key, or a part of one.

    In: any text. Out: the same text with "[hidden key]" in those
    places. Words such as "task-scheduler" stay as they are, but a very
    long word with a digit in it is hidden too: better one name too
    many. Does NOT recognise very short pieces of a key.
    """
    return SECRET.sub("[hidden key]", text)


def clean_name(text):
    """Make typed text safe to save as a run name.

    Out: without secrets, at most MAX_NAME characters, "unnamed run" if
    empty. The limit matters: Python's csv reader refuses fields over
    131,072 characters.
    """
    return hide_secrets(text.strip())[:MAX_NAME] or "unnamed run"


def write_in_one_step(path, content):
    """Replace a file's content so that it is never half-written.

    In: the path and the full new content as bytes.
    How: write a temporary file, then rename it over the old one. A
    crash leaves either the old file or the new one. Does NOT keep a
    copy of the old content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)


def append_run(run, path):
    """Add one Run to the log, with a header if the log is new.

    Copies the old rows as raw bytes, so it never changes them.
    """
    old = path.read_bytes() if path.exists() else b""
    if old and not old.endswith(b"\n"):
        # Last line cut off: don't glue the new row onto it
        old += b"\n"
    text = io.StringIO(newline="")
    writer = csv.writer(text)
    if not old:
        writer.writerow(RUN_FIELDS)
    writer.writerow(
        [
            run.name,
            run.started.isoformat(timespec="seconds"),
            run.finished.isoformat(timespec="seconds"),
            UNKNOWN_COST if run.cost is None else run.cost,
        ]
    )
    write_in_one_step(path, old + text.getvalue().encode("utf-8"))


def open_run(data_dir=DATA_DIR):
    """Return the run that is running or waiting for its cost.

    Out: a dict with name, started (datetime), usage ($), key_id,
    stopped (datetime, or None while it is running) and cost ($, only if
    it is known but not in the log yet), or None. A damaged file also
    gives None: without the starting total there is no cost.
    Does NOT delete or change the file.
    """
    path = data_dir / OPEN_RUN_FILE
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        stopped, cost = saved.get("stopped_utc"), saved.get("cost")
        return {
            # May be older than hide_secrets
            "name": hide_secrets(saved["name"]),
            "started": datetime.fromisoformat(saved["started_utc"]),
            "usage": float(saved["usage"]),
            # None if started before fingerprints existed
            "key_id": saved.get("key_id"),
            "stopped": datetime.fromisoformat(stopped) if stopped else None,
            "cost": None if cost is None else float(cost),
        }
    except FileNotFoundError:
        # No "exists" check first: another tab could delete the file
        # between the check and the reading.
        return None
    except (AttributeError, KeyError, TypeError, ValueError):
        # Broken JSON is a ValueError too
        return None


def update_open_run(data_dir, **new):
    """Add or replace values in the open-run file.

    In: the values by name. Does NOT check them or that a run is open.
    """
    path = data_dir / OPEN_RUN_FILE
    saved = json.loads(path.read_text(encoding="utf-8")) | new
    write_in_one_step(path, json.dumps(saved).encode("utf-8"))


@one_at_a_time
def start_run(name, usage, key_id, now, data_dir=DATA_DIR):
    """Remember the total at the start of a run.

    In: a short name, the all-time total in $, the key fingerprint, the
    UTC time.
    Raises ValueError if a run is already open, so its start is never
    lost.
    Does NOT call the API.
    """
    if open_run(data_dir):
        raise ValueError("A run is already open or waiting for its cost.")
    # Saved in a file, not in memory, so a page reload or restart keeps
    # the run.
    text = json.dumps(
        {
            "name": clean_name(name),
            "started_utc": now.isoformat(timespec="seconds"),
            "usage": usage,
            "key_id": key_id,
        }
    )
    write_in_one_step(data_dir / OPEN_RUN_FILE, text.encode("utf-8"))


@one_at_a_time
def stop_run(now, data_dir=DATA_DIR):
    """Remember when the open run was stopped.

    In: the UTC time. The time is saved in the file, so waiting for the
    cost goes on after a page reload or restart.
    A second Stop, for example in another tab, keeps the first time.
    Raises ValueError if no run is open.
    Does NOT calculate the cost (see settle_run) or call the API.
    """
    run = open_run(data_dir)
    if run is None:
        raise ValueError("No run is open.")
    if run["stopped"]:
        return
    update_open_run(data_dir, stopped_utc=now.isoformat(timespec="seconds"))


@one_at_a_time
def settle_run(usage, key_id, now, data_dir=DATA_DIR):
    """Decide whether the cost of a stopped run can be saved now.

    In: the all-time total in $, or None if OpenRouter gave none; the
    key fingerprint; the UTC time at which the total was asked for.
    Out: the Run, also added to the log, or None if there is nothing to
    save yet. Its cost is None if no cost arrived in time.
    Does NOT wait or call the API: the page asks again at each refresh.
    Can't tell apart two apps using the same key.
    """
    start = open_run(data_dir)
    if start is None or start["stopped"] is None:
        return None
    # If the program stopped between saving the row and deleting the
    # open run, the run is already in the log: return that row instead
    # of adding it again.
    past, _ = load_runs(data_dir)
    for run in past:
        if run.started == start["started"]:  # not the name: it can be changed
            (data_dir / OPEN_RUN_FILE).unlink()
            return run

    cost = start["cost"]
    if cost is None:
        waited = now - start["stopped"]
        # Two keys have two unrelated totals: another key tells us
        # nothing.
        answered = usage is not None and start["key_id"] in (None, key_id)
        if answered:
            # Subtracting decimals leaves tiny noise (0.3 - 0.1 =
            # 0.19999999999999998).
            cost = round(usage - start["usage"], 10)
            if cost < 0:
                # The all-time total can't really shrink: an outdated or
                # corrected number. The next answer may be right.
                answered, cost = False, None
        # abs: if the computer's clock was set back, waited is negative
        # and the run would wait until the clock catches up.
        if abs(waited) > TOO_LATE:
            cost = None
        elif cost:
            if waited < MIN_WAIT:
                return None
            # If the log can't be written now (open in Excel?), the next
            # try still knows the cost, however late it is.
            update_open_run(data_dir, cost=cost)
        elif waited < (MAX_WAIT if answered else TOO_LATE):
            return None
        else:
            cost = None  # not 0: nothing was counted in time

    run = Run(start["name"], start["started"], start["stopped"], cost)
    append_run(run, data_dir / RUNS_FILE)
    # Last, so a crash while writing the row doesn't lose the run.
    (data_dir / OPEN_RUN_FILE).unlink()
    return run


@one_at_a_time
def discard_run(run, data_dir=DATA_DIR):
    """Delete the open run without logging it, if it is still `run`.

    In: the run as open_run returned it. Out: True if it was deleted.
    Another browser tab may have started a new run since; that one is
    NOT touched.
    """
    if run is None or open_run(data_dir) != run:
        return False
    (data_dir / OPEN_RUN_FILE).unlink()
    return True


def parse_run(row):
    """Turn one line of the log into a Run, or None if damaged.

    In: the line as a list of texts. The cost UNKNOWN_COST becomes None;
    an empty cost is damage.
    """
    try:
        name, started, finished, cost = row[:4]
        return Run(
            hide_secrets(name),
            datetime.fromisoformat(started),
            datetime.fromisoformat(finished),
            None if cost == UNKNOWN_COST else float(cost),
        )
    except ValueError:  # too few columns, or text that isn't a date/number
        return None


def load_runs(data_dir=DATA_DIR):
    """Read the log of finished runs.

    Out: (list of Run, newest first; number of damaged lines that were
    skipped).
    Does NOT repair or change the file.
    """
    path = data_dir / RUNS_FILE
    if not path.exists():
        return [], 0
    runs, skipped = [], 0
    # errors="replace": a file saved by Excel in another encoding shows
    # a wrong letter, not a crash.
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.reader(f):
            if not row or row[1:2] == ["started_utc"]:
                # An empty line or the header
                continue
            run = parse_run(row)
            if run:
                runs.append(run)
            else:
                skipped += 1
    # [::-1] reverses the list: the file is oldest first
    return runs[::-1], skipped


@one_at_a_time
def rewrite_log(selected, change, data_dir):
    """Write the log again, with the selected runs changed.

    Used by delete and rename.
    In: the runs, as load_runs returned them; change, a function that
    gets the line of a selected run (a list of texts) and returns the
    new line, or None to drop it.
    Out: how many lines were selected.
    Keeps every other line exactly, damaged ones too. If a run is in the
    file twice, both lines are changed.
    """
    path = data_dir / RUNS_FILE
    if not path.exists():
        return 0
    # Only one run can be open at a time, so its start and end identify
    # it.
    wanted = {(run.started, run.finished) for run in selected}
    # surrogateescape keeps bytes that are not valid UTF-8, so they are
    # written back unchanged.
    old = path.read_bytes().decode("utf-8", errors="surrogateescape")
    lines, count = [], 0
    for row in csv.reader(io.StringIO(old, newline="")):
        run = parse_run(row)
        if run and (run.started, run.finished) in wanted:
            count += 1
            row = change(row)
        if row is not None:
            lines.append(row)
    if count:
        text = io.StringIO(newline="")
        csv.writer(text).writerows(lines)
        write_in_one_step(
            path, text.getvalue().encode("utf-8", errors="surrogateescape")
        )
    return count


def delete_runs(selected, data_dir=DATA_DIR):
    """Remove finished runs from the log. This cannot be undone.

    In: the runs to remove. Out: how many lines were removed.
    Does NOT touch the open run or the spending data in snapshots.csv.
    """
    return rewrite_log(selected, lambda row: None, data_dir)


def rename_run(run, new_name, data_dir=DATA_DIR):
    """Give a finished run another name.

    In: the run and the new name; an empty one becomes "unnamed run", as
    in start_run.
    Out: True if renamed, False if the run is no longer in the log.
    Does NOT change its times or cost.
    """
    name = clean_name(new_name)
    # *row[1:]: all other columns
    return rewrite_log([run], lambda row: [name, *row[1:]], data_dir) > 0
