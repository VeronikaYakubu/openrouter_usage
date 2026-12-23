"""Logic: measure what one run cost, from the key's all-time total before and after.

No API calls and no Streamlit in here: the caller passes in the total and the time.
"""
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

DATA_DIR = Path(__file__).parent / "data"
OPEN_RUN_FILE = "current_run.json"   # exists only between Start and Stop
RUNS_FILE = "runs.csv"
RUN_FIELDS = ["name", "started_utc", "finished_utc", "cost"]


class Run(NamedTuple):
    """One finished run. cost is in $."""
    name: str
    started: datetime
    finished: datetime
    cost: float

    @property
    def duration(self):
        """Time between Start and Stop, as a timedelta."""
        return self.finished - self.started


def open_run(data_dir=DATA_DIR):
    """Return the run that was started but not stopped yet.

    Out: a dict with name, started (datetime) and usage ($), or None.
    A damaged file also gives None: without the starting total there is no cost.
    Does NOT delete or change the file.
    """
    path = data_dir / OPEN_RUN_FILE
    if not path.exists():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return {
            "name": saved["name"],
            "started": datetime.fromisoformat(saved["started_utc"]),
            "usage": float(saved["usage"]),
        }
    except (KeyError, TypeError, ValueError):   # broken JSON is a ValueError too
        return None


def start_run(name, usage, now, data_dir=DATA_DIR):
    """Remember the total at the start of a run.

    In: a short name, the all-time total in $, the UTC time.
    Raises ValueError if a run is already open, so its start is never lost.
    Does NOT call the API.
    """
    if open_run(data_dir):
        raise ValueError("A run is already open. Stop it first.")
    data_dir.mkdir(parents=True, exist_ok=True)
    # Saved in a file, not in memory, so a page reload or restart keeps the run.
    text = json.dumps({
        "name": name.strip() or "unnamed run",
        "started_utc": now.isoformat(timespec="seconds"),
        "usage": usage,
    })
    (data_dir / OPEN_RUN_FILE).write_text(text, encoding="utf-8")


def finish_run(usage, now, data_dir=DATA_DIR):
    """Close the open run, add it to the log and return it as a Run.

    In: the all-time total in $ and the UTC time.
    Raises ValueError if no run is open, or if the total went down (another API
    key). In the second case the run is dropped, because its cost is unknowable.
    Does NOT call the API, and can't tell apart two apps using the same key.
    """
    start = open_run(data_dir)
    if start is None:
        raise ValueError("No run is open.")
    # Subtracting decimals leaves tiny noise (0.3 - 0.1 = 0.19999999999999998).
    cost = round(usage - start["usage"], 10)
    if cost < 0:
        (data_dir / OPEN_RUN_FILE).unlink()
        raise ValueError("The total went down. Was the API key changed during the run?")

    run = Run(start["name"], start["started"], now, cost)
    path = data_dir / RUNS_FILE
    is_new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(RUN_FIELDS)
        writer.writerow([run.name, run.started.isoformat(timespec="seconds"),
                         run.finished.isoformat(timespec="seconds"), run.cost])
    # Last, so a crash while writing the row doesn't lose the run.
    (data_dir / OPEN_RUN_FILE).unlink()
    return run


def load_runs(data_dir=DATA_DIR):
    """Read the log of finished runs.

    Out: (list of Run, newest first; number of damaged lines that were skipped).
    Does NOT repair or change the file.
    """
    path = data_dir / RUNS_FILE
    if not path.exists():
        return [], 0
    runs, skipped = [], 0
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f, fieldnames=RUN_FIELDS):
            if row["started_utc"] == "started_utc":   # the header line itself
                continue
            try:
                runs.append(Run(row["name"], datetime.fromisoformat(row["started_utc"]),
                                datetime.fromisoformat(row["finished_utc"]), float(row["cost"])))
            except (TypeError, ValueError):
                skipped += 1
    return runs[::-1], skipped   # [::-1] reverses the list: the file is oldest first
