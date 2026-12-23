"""Run with:  uv run pytest   (runs are written to a temporary folder, no network)"""
from datetime import datetime, timedelta, timezone

import pytest

import runs

START = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
STOP = START + timedelta(minutes=5)


def test_cost_and_duration_of_a_run(tmp_path):
    runs.start_run("interview app", 0.1, START, tmp_path)
    run = runs.finish_run(0.3, STOP, tmp_path)
    assert run == runs.Run("interview app", START, STOP, 0.2)   # 0.2 exactly, no decimal noise
    assert run.duration == timedelta(minutes=5)
    assert runs.open_run(tmp_path) is None


def test_second_start_is_refused_and_keeps_the_first(tmp_path):
    runs.start_run("first", 1.0, START, tmp_path)
    with pytest.raises(ValueError, match="already open"):
        runs.start_run("second", 2.0, STOP, tmp_path)
    assert runs.open_run(tmp_path) == {"name": "first", "started": START, "usage": 1.0}


def test_stop_without_start_is_refused(tmp_path):
    with pytest.raises(ValueError, match="No run is open"):
        runs.finish_run(1.0, STOP, tmp_path)


def test_changed_key_drops_the_run_instead_of_saving_a_negative_cost(tmp_path):
    runs.start_run("old key", 5.0, START, tmp_path)
    with pytest.raises(ValueError, match="went down"):
        runs.finish_run(0.0, STOP, tmp_path)
    assert runs.open_run(tmp_path) is None
    assert runs.load_runs(tmp_path) == ([], 0)


def test_free_run_and_empty_name(tmp_path):
    runs.start_run("  ", 1.0, START, tmp_path)
    run = runs.finish_run(1.0, STOP, tmp_path)
    assert run.cost == 0 and run.name == "unnamed run"


def test_log_is_newest_first_and_keeps_special_characters(tmp_path):
    names = ["first, with comma", 'second "Übung"']
    for name in names:
        runs.start_run(name, 1.0, START, tmp_path)
        runs.finish_run(1.5, STOP, tmp_path)
    loaded, skipped = runs.load_runs(tmp_path)
    assert [r.name for r in loaded] == names[::-1] and skipped == 0
    assert loaded[0] == runs.Run(names[1], START, STOP, 0.5)


def test_damaged_files_do_not_crash(tmp_path):
    (tmp_path / runs.OPEN_RUN_FILE).write_text('{"name": "cut o')
    (tmp_path / runs.RUNS_FILE).write_text("cut off,2026-12-\n")
    assert runs.open_run(tmp_path) is None
    assert runs.load_runs(tmp_path) == ([], 1)


def test_stop_after_a_crash_does_not_log_the_run_twice(tmp_path):
    runs.start_run("quiz", 1.0, START, tmp_path)
    open_file = tmp_path / runs.OPEN_RUN_FILE
    saved = open_file.read_bytes()
    first = runs.finish_run(1.5, STOP, tmp_path)
    open_file.write_bytes(saved)   # as if the program stopped before deleting it
    again = runs.finish_run(9.0, STOP + timedelta(hours=1), tmp_path)
    assert again == first
    assert runs.load_runs(tmp_path) == ([first], 0)
    assert runs.open_run(tmp_path) is None


def test_new_row_is_not_glued_onto_a_cut_off_line(tmp_path):
    (tmp_path / runs.RUNS_FILE).write_text("quiz,2026-12-2")   # no line break at the end
    runs.start_run("next", 1.0, START, tmp_path)
    run = runs.finish_run(1.5, STOP, tmp_path)
    assert runs.load_runs(tmp_path) == ([run], 1)


def test_failed_write_keeps_the_log_and_the_open_run(tmp_path, monkeypatch):
    runs.start_run("first, with comma", 1.0, START, tmp_path)
    runs.finish_run(1.5, STOP, tmp_path)
    before = (tmp_path / runs.RUNS_FILE).read_bytes()
    runs.start_run("second, with comma", 1.5, STOP, tmp_path)

    def disk_full(self, content):
        raise OSError("disk full")
    monkeypatch.setattr(runs.Path, "write_bytes", disk_full)
    with pytest.raises(OSError):
        runs.finish_run(2.0, STOP, tmp_path)
    assert (tmp_path / runs.RUNS_FILE).read_bytes() == before
    assert runs.open_run(tmp_path)["name"] == "second, with comma"


def test_log_saved_in_a_windows_encoding_still_loads(tmp_path):
    row = "Übung,2026-12-23T12:00:00+00:00,2026-12-23T12:05:00+00:00,0.5\n"
    (tmp_path / runs.RUNS_FILE).write_bytes(row.encode("cp1252"))
    loaded, skipped = runs.load_runs(tmp_path)
    assert loaded[0].name.endswith("bung") and loaded[0].cost == 0.5 and skipped == 0
