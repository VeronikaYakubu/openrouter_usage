"""Tests of the run cost, in a temporary folder (no network).

Run with:  uv run pytest
"""

from datetime import datetime, timedelta, timezone
from threading import Barrier, BrokenBarrierError, Thread

import pytest

import conftest
import runs

START = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
STOP = START + timedelta(minutes=5)
# A run saved by Excel in an old Windows encoding, and a damaged line
ODD_LINES = (
    "Übung,2026-12-20T12:00:00+00:00,2026-12-20T12:05:00+00:00,0.5\r\n"
    "cut off,2026-12-\r\n"
).encode("cp1252")


def finish(usage, key_id, stopped, tmp_path):
    """Stop the open run and read its cost after the shortest wait."""
    runs.stop_run(stopped, tmp_path)
    return runs.settle_run(usage, key_id, stopped + runs.MIN_WAIT, tmp_path)


def test_cost_and_duration_of_a_run(tmp_path):
    runs.start_run("interview app", 0.1, "k_aaaaaaaa", START, tmp_path)
    run = finish(0.3, "k_aaaaaaaa", STOP, tmp_path)
    # 0.2 exactly, no decimal noise
    assert run == runs.Run("interview app", START, STOP, 0.2)
    assert run.duration == timedelta(minutes=5)
    assert runs.open_run(tmp_path) is None


def test_second_start_is_refused_and_keeps_the_first(tmp_path):
    runs.start_run("first", 1.0, "k_aaaaaaaa", START, tmp_path)
    with pytest.raises(ValueError, match="already open"):
        runs.start_run("second", 2.0, "k_aaaaaaaa", STOP, tmp_path)
    assert runs.open_run(tmp_path) == {
        "name": "first",
        "started": START,
        "usage": 1.0,
        "key_id": "k_aaaaaaaa",
        "stopped": None,
        "cost": None,
    }


def test_stop_without_start_is_refused(tmp_path):
    with pytest.raises(ValueError, match="No run is open"):
        runs.stop_run(STOP, tmp_path)


@pytest.mark.parametrize(
    ("minutes", "usage", "saved", "cost"),
    [
        # Minutes since Stop; the run started at $1.00
        (1, 1.5, False, None),  # the last call may still be missing
        (2.9, 1.5, False, None),
        (3, 1.5, True, 0.5),
        (4.9, 1.0, False, None),  # nothing counted yet
        (4.9, None, False, None),  # OpenRouter unreachable
        (5, 1.5, True, 0.5),
        (5, 1.0, True, None),  # give up
        (5, None, False, None),  # no answer: keep trying
        (9.9, None, False, None),
        (10, None, True, None),
        (10, 1.5, True, 0.5),
        (10.1, 1.5, True, None),  # may include other spending
        (-0.5, 1.5, False, None),  # answer from just before Stop
        (-60, 1.5, True, None),  # the clock was set back
    ],
)
def test_when_the_cost_is_saved(tmp_path, minutes, usage, saved, cost):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    runs.stop_run(STOP, tmp_path)
    now = STOP + timedelta(minutes=minutes)
    run = runs.settle_run(usage, "k_aaaaaaaa", now, tmp_path)
    # The run ends at Stop: waiting doesn't make it longer
    expected = runs.Run("quiz", START, STOP, cost) if saved else None
    assert run == expected
    assert runs.load_runs(tmp_path) == ([run] if saved else [], 0)
    assert (runs.open_run(tmp_path) is None) == saved


def test_running_run_is_never_settled(tmp_path):
    later = STOP + timedelta(hours=5)
    assert runs.settle_run(9.0, "k_aaaaaaaa", later, tmp_path) is None
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    assert runs.settle_run(9.0, "k_aaaaaaaa", later, tmp_path) is None
    assert runs.open_run(tmp_path)["stopped"] is None


def test_second_stop_keeps_the_first_time(tmp_path):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    runs.stop_run(STOP, tmp_path)
    runs.stop_run(STOP + timedelta(minutes=2), tmp_path)
    assert runs.open_run(tmp_path)["stopped"] == STOP


def test_no_new_run_while_one_is_waiting(tmp_path):
    runs.start_run("first", 1.0, "k_aaaaaaaa", START, tmp_path)
    runs.stop_run(STOP, tmp_path)
    with pytest.raises(ValueError, match="waiting"):
        runs.start_run("second", 1.0, "k_aaaaaaaa", STOP, tmp_path)
    assert runs.open_run(tmp_path)["name"] == "first"


def test_lower_total_is_not_used_and_keeps_the_run(tmp_path):
    runs.start_run("quiz", 5.0, "k_aaaaaaaa", START, tmp_path)
    assert finish(4.9, "k_aaaaaaaa", STOP, tmp_path) is None
    # The next answer is right again
    assert finish(5.5, "k_aaaaaaaa", STOP, tmp_path).cost == 0.5


def test_total_that_stays_lower_ends_without_a_cost(tmp_path):
    runs.start_run("quiz", 5.0, "k_aaaaaaaa", START, tmp_path)
    runs.stop_run(STOP, tmp_path)
    five, ten = STOP + runs.MAX_WAIT, STOP + runs.TOO_LATE
    assert runs.settle_run(0.0, "k_aaaaaaaa", five, tmp_path) is None
    run = runs.settle_run(0.0, "k_aaaaaaaa", ten, tmp_path)
    assert run == runs.Run("quiz", START, STOP, None)
    assert runs.load_runs(tmp_path) == ([run], 0)


def test_file_deleted_by_another_tab_means_no_open_run(tmp_path, monkeypatch):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)

    def just_deleted(self, encoding):
        raise FileNotFoundError(self.name)

    monkeypatch.setattr(runs.Path, "read_text", just_deleted)
    assert runs.open_run(tmp_path) is None


def test_empty_name(tmp_path):
    runs.start_run("  ", 1.0, "k_aaaaaaaa", START, tmp_path)
    assert finish(1.5, "k_aaaaaaaa", STOP, tmp_path).name == "unnamed run"


def test_unknown_cost_is_kept_apart_from_a_free_run(tmp_path):
    path = tmp_path / runs.RUNS_FILE
    unknown = runs.Run("late log", START, STOP, None)
    free = runs.Run("free model", STOP, STOP, 0.0)
    runs.append_run(unknown, path)
    runs.append_run(free, path)
    line = path.read_text(encoding="utf-8").splitlines()[1]
    assert line.endswith(",unknown")
    assert runs.load_runs(tmp_path) == ([free, unknown], 0)


def test_empty_cost_counts_as_damage(tmp_path):
    times = f"{START.isoformat()},{STOP.isoformat()}"
    # Cut off just before the cost
    (tmp_path / runs.RUNS_FILE).write_text(f"quiz,{times},")
    assert runs.load_runs(tmp_path) == ([], 1)


def test_run_without_a_cost_can_be_renamed(tmp_path):
    run = runs.Run("late log", START, STOP, None)
    runs.append_run(run, tmp_path / runs.RUNS_FILE)
    assert runs.rename_run(run, "quiz", tmp_path)
    assert runs.load_runs(tmp_path) == ([run._replace(name="quiz")], 0)


def test_log_is_newest_first_and_keeps_special_characters(tmp_path):
    names = ["first, with comma", 'second "Übung"']
    for begin, name in zip([START - timedelta(hours=1), START], names):
        runs.start_run(name, 1.0, "k_aaaaaaaa", begin, tmp_path)
        finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    loaded, skipped = runs.load_runs(tmp_path)
    assert [r.name for r in loaded] == names[::-1] and skipped == 0
    assert loaded[0] == runs.Run(names[1], START, STOP, 0.5)


def test_damaged_files_do_not_crash(tmp_path):
    (tmp_path / runs.OPEN_RUN_FILE).write_text('{"name": "cut o')
    (tmp_path / runs.RUNS_FILE).write_text("cut off,2026-12-\n")
    assert runs.open_run(tmp_path) is None
    assert runs.load_runs(tmp_path) == ([], 1)


def test_stop_after_a_crash_does_not_log_the_run_twice(tmp_path):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    open_file = tmp_path / runs.OPEN_RUN_FILE
    saved = open_file.read_bytes()
    first = finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    # As if the program stopped before deleting it
    open_file.write_bytes(saved)
    again = finish(9.0, "k_aaaaaaaa", STOP + timedelta(hours=1), tmp_path)
    assert again == first
    assert runs.load_runs(tmp_path) == ([first], 0)
    assert runs.open_run(tmp_path) is None


def test_new_row_is_not_glued_onto_a_cut_off_line(tmp_path):
    # No line break at the end
    (tmp_path / runs.RUNS_FILE).write_text("quiz,2026-12-2")
    runs.start_run("next", 1.0, "k_aaaaaaaa", START, tmp_path)
    run = finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    assert runs.load_runs(tmp_path) == ([run], 1)


def test_failed_write_keeps_the_log_and_the_open_run(tmp_path, monkeypatch):
    runs.start_run("first, with comma", 1.0, "k_aaaaaaaa", START, tmp_path)
    finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    before = (tmp_path / runs.RUNS_FILE).read_bytes()
    runs.start_run("second, with comma", 1.5, "k_aaaaaaaa", STOP, tmp_path)
    runs.stop_run(STOP, tmp_path)

    def disk_full(self, content):
        raise OSError("disk full")

    monkeypatch.setattr(runs.Path, "write_bytes", disk_full)
    with pytest.raises(OSError):
        runs.settle_run(2.0, "k_aaaaaaaa", STOP + runs.MIN_WAIT, tmp_path)
    assert (tmp_path / runs.RUNS_FILE).read_bytes() == before
    assert runs.open_run(tmp_path)["name"] == "second, with comma"


def test_known_cost_survives_a_locked_log(tmp_path, monkeypatch):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)

    def locked(run, path):
        raise PermissionError("open in Excel")

    with monkeypatch.context() as patch:
        patch.setattr(runs, "append_run", locked)
        with pytest.raises(PermissionError):
            finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    # Much later, with other spending in the total
    later = STOP + timedelta(hours=1)
    run = runs.settle_run(9.0, "k_aaaaaaaa", later, tmp_path)
    assert run.cost == 0.5


def test_two_tabs_save_a_run_only_once(tmp_path, monkeypatch):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    runs.stop_run(STOP, tmp_path)
    load, both_loaded = runs.load_runs, Barrier(2)

    def slow_load(data_dir):
        # Without the lock, both tabs meet here and save the run twice.
        # With it, the first waits in vain, then goes on alone.
        past = load(data_dir)
        try:
            both_loaded.wait(timeout=0.3)
        except BrokenBarrierError:
            pass
        return past

    monkeypatch.setattr(runs, "load_runs", slow_load)
    results = []

    def tab():
        now = STOP + runs.MIN_WAIT
        results.append(runs.settle_run(1.5, "k_aaaaaaaa", now, tmp_path))

    tabs = [Thread(target=tab) for _ in range(2)]
    for thread in tabs:
        thread.start()
    for thread in tabs:
        thread.join()
    assert len(results) == 2 and results.count(None) == 1
    assert len(load(tmp_path)[0]) == 1


def test_log_saved_in_a_windows_encoding_still_loads(tmp_path):
    row = "Übung,2026-12-23T12:00:00+00:00,2026-12-23T12:05:00+00:00,0.5\n"
    (tmp_path / runs.RUNS_FILE).write_bytes(row.encode("cp1252"))
    loaded, skipped = runs.load_runs(tmp_path)
    assert (
        loaded[0].name.endswith("bung")
        and loaded[0].cost == 0.5
        and skipped == 0
    )


def test_total_of_another_key_is_never_used(tmp_path):
    runs.start_run("quiz", 1.0, "k_aaaaaaaa", START, tmp_path)
    assert finish(8.0, "k_bbbbbbbb", STOP, tmp_path) is None
    # Lower than at the start, but unrelated: the run is not dropped
    assert finish(0.1, "k_bbbbbbbb", STOP, tmp_path) is None
    assert finish(1.5, "k_aaaaaaaa", STOP, tmp_path).cost == 0.5
    # Not waiting forever for the first key either
    runs.start_run("next", 1.0, "k_aaaaaaaa", STOP, tmp_path)
    runs.stop_run(STOP, tmp_path)
    five, ten = STOP + runs.MAX_WAIT, STOP + runs.TOO_LATE
    # There is still time to put the first key back
    assert runs.settle_run(8.0, "k_bbbbbbbb", five, tmp_path) is None
    assert runs.settle_run(8.0, "k_bbbbbbbb", ten, tmp_path).cost is None


def test_discard_deletes_only_the_run_that_was_shown(tmp_path):
    runs.start_run("old", 1.0, "k_aaaaaaaa", START, tmp_path)
    shown = runs.open_run(tmp_path)
    assert runs.discard_run(shown, tmp_path)
    # A second click must not crash
    assert not runs.discard_run(shown, tmp_path)
    runs.start_run("new", 2.0, "k_bbbbbbbb", STOP, tmp_path)
    assert not runs.discard_run(shown, tmp_path)  # click in an outdated tab
    assert runs.open_run(tmp_path)["name"] == "new"
    assert runs.load_runs(tmp_path) == ([], 0)


HEX = "a1" * 32  # as long as the random part of an OpenRouter key


@pytest.mark.parametrize(
    "secret",
    [
        f"sk-or-v1-{HEX}",
        "sk-" + "or-v1-aaa...bbb",
        "sk-" + "or-v1-aaa…bbb",
        "aaa...bbb",
        HEX,
        HEX.upper(),
        "sk-" + "x1" * 10,
        "k_aaaaaaaa",
        "sk-" + "xxx...yyy",
        # invented keys in the style of other providers
        "gsk_" + "x1xx1" * 10,
        "AIza" + "x1-x1_x" * 5,
        "ghp_" + "x1xx1" * 7,
        "hf_" + "xxxxxxxx" * 4,
    ],
)
def test_secrets_are_hidden_completely(secret):
    assert runs.hide_secrets(f"quiz {secret} test") == "quiz [hidden key] test"


@pytest.mark.parametrize(
    "name",
    [
        "task-scheduler test",
        "risk-assessment 2",
        "task-proj-2",
        "interview-app-5-questions-gpt-4",
        "sk-learn-comparison",
        "wait...what",
        "interview app, 5 questions",
    ],
)
def test_normal_names_are_not_changed(name):
    assert runs.hide_secrets(name) == name


def test_names_saved_before_hiding_existed_are_hidden_too(tmp_path):
    runs.start_run("x", 1.0, "k_aaaaaaaa", START, tmp_path)
    open_file = tmp_path / runs.OPEN_RUN_FILE
    open_file.write_text(
        open_file.read_text().replace('"x"', f'"sk-or-v1-{HEX}"')
    )
    assert runs.open_run(tmp_path)["name"] == "[hidden key]"
    (tmp_path / runs.RUNS_FILE).write_text(
        f"sk-or-v1-{HEX},{START.isoformat()},{STOP.isoformat()},0.5\n"
    )
    assert runs.load_runs(tmp_path)[0][0].name == "[hidden key]"


def test_guard_stops_changes_in_the_data_folder(tmp_path, monkeypatch):
    # A temporary folder plays the real one, so a broken guard would
    # cost nothing.
    file = tmp_path / "current_run.json"
    file.write_text("{}")
    monkeypatch.setattr(conftest, "REAL_DATA", tmp_path)
    with pytest.raises(AssertionError, match="real file"):
        file.unlink()
    assert file.exists()


@pytest.mark.parametrize(
    "secret",
    [
        f"sk-or-v1-{HEX}",
        "sk-" + "ant-api03-" + "x" * 10,
        "sk-proj-" + "x1xx1" * 10,
    ],
)
def test_key_glued_to_a_word_is_hidden(secret):
    assert secret[-6:] not in runs.hide_secrets(f"test{secret}")


def log_of(tmp_path, *names):
    """Write one finished run per name and return them.

    They are a minute apart, oldest first.
    """
    for n, name in enumerate(names):
        begin = START + timedelta(minutes=n)
        runs.start_run(name, 1.0, "k_aaaaaaaa", begin, tmp_path)
        finish(1.5, "k_aaaaaaaa", begin + timedelta(seconds=30), tmp_path)
    return runs.load_runs(tmp_path)[0][::-1]


def test_delete_removes_only_the_selected_runs(tmp_path):
    first, second, third = log_of(
        tmp_path, "same name", "same name", "third, with comma"
    )
    runs.start_run("open", 2.0, "k_aaaaaaaa", STOP, tmp_path)
    assert runs.delete_runs([second], tmp_path) == 1
    assert runs.load_runs(tmp_path) == ([third, first], 0)
    assert runs.open_run(tmp_path)["name"] == "open"


def test_delete_all_then_log_a_new_run(tmp_path):
    past = log_of(tmp_path, "a", "b")
    assert runs.delete_runs(past, tmp_path) == 2
    assert runs.load_runs(tmp_path) == ([], 0)
    runs.start_run("c", 1.0, "k_aaaaaaaa", STOP, tmp_path)
    finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    assert [r.name for r in runs.load_runs(tmp_path)[0]] == ["c"]


def test_delete_keeps_damaged_lines_and_foreign_letters(tmp_path):
    # The comma unpacks a list with exactly one item
    (run,) = log_of(tmp_path, "a")
    log = tmp_path / runs.RUNS_FILE
    log.write_bytes(log.read_bytes() + ODD_LINES)
    assert runs.delete_runs([run], tmp_path) == 1
    assert log.read_bytes().endswith(ODD_LINES)


def test_deleting_twice_or_without_a_log_changes_nothing(tmp_path):
    run, _ = log_of(tmp_path, "a", "b")
    runs.delete_runs([run], tmp_path)
    # Already gone, for example an old tab
    assert runs.delete_runs([run], tmp_path) == 0
    assert len(runs.load_runs(tmp_path)[0]) == 1
    assert runs.delete_runs([run], tmp_path / "missing") == 0


def test_rename_changes_only_the_name_of_one_run(tmp_path):
    first, second = log_of(tmp_path, "unnamed run", "unnamed run")
    assert runs.rename_run(first, "  gpt test, 5 questions ", tmp_path)
    assert runs.load_runs(tmp_path) == (
        [second, first._replace(name="gpt test, 5 questions")],
        0,
    )


def test_rename_hides_keys_and_handles_empty_and_missing(tmp_path):
    (run,) = log_of(tmp_path, "typo")
    runs.rename_run(run, f"sk-or-v1-{HEX}", tmp_path)
    # Not in the file either
    assert HEX not in (tmp_path / runs.RUNS_FILE).read_text()
    runs.rename_run(run, "  ", tmp_path)
    assert runs.load_runs(tmp_path)[0][0].name == "unnamed run"
    runs.delete_runs([run], tmp_path)
    assert not runs.rename_run(run, "too late", tmp_path)


def test_rename_keeps_damaged_lines_and_foreign_letters(tmp_path):
    (run,) = log_of(tmp_path, "a")
    log = tmp_path / runs.RUNS_FILE
    log.write_bytes(log.read_bytes() + ODD_LINES)
    assert runs.rename_run(run, "b", tmp_path)
    assert log.read_bytes().endswith(ODD_LINES)


def test_run_renamed_after_a_crash_is_not_logged_twice(tmp_path):
    runs.start_run("tpyo", 1.0, "k_aaaaaaaa", START, tmp_path)
    open_file = tmp_path / runs.OPEN_RUN_FILE
    saved = open_file.read_bytes()
    run = finish(1.5, "k_aaaaaaaa", STOP, tmp_path)
    # As if the program stopped before deleting it
    open_file.write_bytes(saved)
    runs.rename_run(run, "typo", tmp_path)
    finish(9.0, "k_aaaaaaaa", STOP + timedelta(hours=1), tmp_path)
    assert runs.load_runs(tmp_path) == ([run._replace(name="typo")], 0)


def test_very_long_name_is_cut_and_the_log_stays_readable(tmp_path):
    # 200,000 characters, more than the csv reader accepts
    long_text = "word " * 40_000
    (run,) = log_of(tmp_path, long_text)
    assert len(run.name) == runs.MAX_NAME
    assert runs.rename_run(run, long_text, tmp_path)
    assert len(runs.load_runs(tmp_path)[0][0].name) == runs.MAX_NAME
