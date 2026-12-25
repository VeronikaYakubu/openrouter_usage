"""Tests of the page with a fake OpenRouter (no network).

Run with:  uv run pytest
"""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

import runs
import settings
import usage_api as api

# Put together here: no text that looks like a key
FAKE_KEY = "sk-" + "or-v1-fake-key-" + "x" * 10
# OpenRouter's label is a shortened key, so it must not appear on the
# page either.
INFO = {
    "label": "sk-" + "or-v1-fak...xxx",
    "usage": 0.0042195,
    "usage_daily": 0,
    "usage_weekly": 0.0003,
    "usage_monthly": 0.0042195,
    "limit": 10,
    "limit_remaining": 9.9957805,
}


@pytest.fixture
def page(monkeypatch, tmp_path):
    """Return the page with a fake key, API answer and logs."""
    st.cache_data.clear()
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO)
    monkeypatch.setattr(api, "load_snapshots", lambda key_id: ([], 0))
    monkeypatch.setattr(api, "save_snapshot", lambda info, key_id, now: None)
    # Same functions, but writing to a temporary folder instead of data/
    open_, start, stop, settle, load = (
        runs.open_run,
        runs.start_run,
        runs.stop_run,
        runs.settle_run,
        runs.load_runs,
    )
    monkeypatch.setattr(
        runs, "open_run", lambda folder=tmp_path: open_(folder)
    )
    monkeypatch.setattr(
        runs,
        "start_run",
        lambda name, usage, key_id, now: start(
            name, usage, key_id, now, tmp_path
        ),
    )
    monkeypatch.setattr(
        runs,
        "settle_run",
        lambda usage, key_id, now: settle(usage, key_id, now, tmp_path),
    )
    monkeypatch.setattr(
        runs, "load_runs", lambda folder=tmp_path: load(folder)
    )
    monkeypatch.setattr(runs, "stop_run", lambda now: stop(now, tmp_path))
    discard = runs.discard_run
    monkeypatch.setattr(
        runs, "discard_run", lambda run: discard(run, tmp_path)
    )
    delete = runs.delete_runs
    monkeypatch.setattr(
        runs, "delete_runs", lambda selected: delete(selected, tmp_path)
    )
    rename = runs.rename_run
    monkeypatch.setattr(
        runs, "rename_run", lambda run, name: rename(run, name, tmp_path)
    )
    load_dates, save_dates, file = (
        settings.load_dates,
        settings.save_dates,
        tmp_path / "settings.json",
    )
    monkeypatch.setattr(settings, "load_dates", lambda: load_dates(file))
    monkeypatch.setattr(
        settings, "save_dates", lambda start, end: save_dates(start, end, file)
    )
    settings.save_dates(date(2026, 12, 1), date(2027, 3, 5))
    return AppTest.from_file("app.py", default_timeout=20)


def use_total(monkeypatch, usage):
    """Let the fake OpenRouter report another total from now on."""
    monkeypatch.setattr(
        api, "get_key_info", lambda key: INFO | {"usage": usage}
    )


def refresh_after(page, tmp_path, minutes):
    """Refresh the page as if Stop was pressed some minutes ago."""
    file = tmp_path / runs.OPEN_RUN_FILE
    saved = json.loads(file.read_text())
    stopped = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    file.write_text(json.dumps(saved | {"stopped_utc": stopped.isoformat()}))
    st.cache_data.clear()
    page.run()


def page_text(page):
    return " ".join(m.value for m in page.markdown)


def test_page_shows_the_small_total(page):
    page.run()
    assert not page.exception
    assert "$0.0042 / $10.00" in page_text(page)


def test_error_message_never_shows_the_key(page, monkeypatch):
    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")

    monkeypatch.setattr(api, "get_key_info", fail)
    page.run()
    assert "InvalidHeader" in page.error[0].value
    assert "fake-key" not in page.error[0].value


def test_key_over_its_limit(page, monkeypatch):
    monkeypatch.setattr(
        api,
        "get_key_info",
        lambda key: INFO | {"usage": 10.5, "limit_remaining": -0.5},
    )
    page.run()
    assert not page.exception
    assert "the limit is used up" in page_text(page)
    assert "-$0.50" in page_text(page)


def test_zero_limit_is_shown_as_a_limit(page, monkeypatch):
    monkeypatch.setattr(
        api,
        "get_key_info",
        lambda key: INFO | {"usage": 0, "limit": 0, "limit_remaining": 0},
    )
    page.run()
    assert not page.exception
    assert "none set" not in page_text(page)


def test_cost_appears_after_waiting(page, monkeypatch, tmp_path):
    page.run()
    page.text_input(key="run_name").input("<b>quiz</b>")
    page.button(key="start_run").click().run()
    assert not page.exception
    # Typed HTML is shown as text
    assert "&lt;b&gt;quiz&lt;/b&gt;" in page_text(page)
    page.button(key="stop_run").click().run()
    assert not page.exception and not page.success
    assert "waiting for OpenRouter" in page_text(page)
    assert "&lt;b&gt;quiz&lt;/b&gt;" in page_text(page)
    assert "Don't use this key" in page.warning[0].value
    # A second run would mix up the costs
    assert "start_run" not in [b.key for b in page.button]
    use_total(monkeypatch, INFO["usage"] + 0.0031)
    refresh_after(page, tmp_path, 1)
    assert "waiting for OpenRouter" in page_text(page)
    refresh_after(page, tmp_path, 4)
    assert not page.exception
    assert "$0.0031" in page.success[0].value
    assert "<td>&lt;b&gt;quiz&lt;/b&gt;</td>" in page_text(page)
    assert page.button(key="start_run")  # ready for the next run


def test_no_cost_in_time_is_not_shown_as_free(page, tmp_path):
    page.run()
    assert "Past runs" not in page_text(page)  # no empty table
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    refresh_after(page, tmp_path, 6)
    assert not page.exception and not page.success
    assert "No response from log" in page.error[0].value
    assert '<td class="num">no response from log</td>' in page_text(page)
    assert page.button(key="start_run")


def test_waiting_ends_without_a_network(page, monkeypatch, tmp_path):
    page.run()
    page.button(key="start_run").click().run()
    working = api.get_key_info

    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")

    monkeypatch.setattr(api, "get_key_info", fail)
    page.button(key="stop_run").click().run()
    refresh_after(page, tmp_path, 6)
    assert "waiting for OpenRouter" in page_text(page)
    refresh_after(page, tmp_path, 11)
    assert any("No response from log" in e.value for e in page.error)
    assert all("fake-key" not in e.value for e in page.error)
    assert runs.open_run() is None
    assert runs.load_runs()[0][0].cost is None
    monkeypatch.setattr(api, "get_key_info", working)
    page.run()  # back online: the message is still there
    assert "No response from log" in page.error[0].value


def test_list_shows_only_the_newest_runs(page, monkeypatch):
    start = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
    # 12 is newest
    past = [
        runs.Run(f"run {n}", start, start, 0.001) for n in range(12, 0, -1)
    ]
    monkeypatch.setattr(runs, "load_runs", lambda: (past, 1))
    page.run()
    text = page_text(page)
    assert "<td>run 12</td>" in text and "<td>run 3</td>" in text
    assert "<td>run 2</td>" not in text
    assert not page.exception  # all 12 have the same times here
    assert "runs.csv" in page.warning[0].value  # the damaged line is reported


def test_run_without_a_cost_is_not_shown_as_free(page, monkeypatch):
    start = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
    past = [runs.Run("late log", start, start, None)]
    monkeypatch.setattr(runs, "load_runs", lambda: (past, 0))
    page.run()
    assert not page.exception
    assert '<td class="num">no response from log</td>' in page_text(page)
    assert "no response from log" in page.checkbox[0].label


def test_run_can_be_stopped_without_a_network(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()

    def fail(key):
        raise requests.ConnectionError("no network")

    monkeypatch.setattr(api, "get_key_info", fail)
    st.cache_data.clear()
    page.run()
    assert "cost so far unknown" in page_text(page)
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "waiting for OpenRouter" in page_text(page)
    assert runs.open_run()["stopped"] is not None


def test_stop_asks_openrouter_again(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()
    asked = []

    def counted(key):
        asked.append(key)
        return INFO

    monkeypatch.setattr(api, "get_key_info", counted)
    page.run()
    assert not asked  # still the cached answer
    page.button(key="stop_run").click().run()
    assert len(asked) == 1


def test_unreadable_open_run_gives_a_message_not_a_crash(page, monkeypatch):
    def locked():
        raise PermissionError("current_run.json")

    monkeypatch.setattr(runs, "open_run", locked)
    page.run()
    assert not page.exception
    assert "PermissionError" in page.error[0].value


def test_waiting_run_of_another_key_names_the_reason(
    page, monkeypatch, tmp_path
):
    page.run()
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    monkeypatch.setenv("OPENROUTER_API_KEY", "other-key")
    refresh_after(page, tmp_path, 6)
    assert "another API key" in page.warning[0].value
    refresh_after(page, tmp_path, 11)
    assert not page.exception
    assert "key was changed" in page.error[0].value


def test_write_error_disappears_once_the_run_is_saved(
    page, monkeypatch, tmp_path
):
    page.run()
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()

    def locked(*args):
        raise PermissionError("runs.csv")

    with monkeypatch.context() as patch:
        patch.setattr(runs, "settle_run", locked)
        page.run()
        assert "PermissionError" in page.error[0].value
    # Another tab saves the run
    (tmp_path / runs.OPEN_RUN_FILE).unlink()
    page.run()
    assert not page.exception and not page.error


def test_page_opened_too_late_lists_possible_reasons(
    page, monkeypatch, tmp_path
):
    page.run()
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    use_total(monkeypatch, INFO["usage"] + 0.05)
    refresh_after(page, tmp_path, 15)
    assert "a closed page" in page.error[0].value


def test_running_run_without_a_total_does_not_show_zero(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()
    use_total(monkeypatch, None)
    st.cache_data.clear()
    page.run()
    assert not page.exception
    assert "cost so far unknown" in page_text(page)
    assert "$0.00 so far" not in page_text(page)


def test_answer_without_a_total_is_not_a_cost(page, monkeypatch, tmp_path):
    page.run()
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    use_total(monkeypatch, None)
    refresh_after(page, tmp_path, 4)
    assert not page.exception
    assert "waiting for OpenRouter" in page_text(page)
    assert runs.open_run()["usage"] == INFO["usage"]


def test_start_without_a_total_is_refused(page, monkeypatch):
    page.run()
    page.text_input(key="run_name").input("interview app")
    use_total(monkeypatch, None)
    page.button(key="start_run").click().run()
    assert not page.exception
    assert "no total" in page.error[0].value
    assert runs.open_run() is None
    # Ready to try again
    assert page.text_input(key="run_name").value == "interview app"
    assert page.button(key="start_run")


@pytest.mark.parametrize("step", ["stop_run", "settle_run"])
def test_unwritable_file_gives_a_message_not_a_crash(page, monkeypatch, step):
    page.run()
    page.button(key="start_run").click().run()

    def locked(*args):
        raise PermissionError("runs.csv")

    monkeypatch.setattr(runs, step, locked)
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "PermissionError" in page.error[0].value


def test_open_run_of_another_key_can_only_be_discarded(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()
    monkeypatch.setenv("OPENROUTER_API_KEY", "other-key")
    page.run()
    assert "another API key" in page_text(page) and "so far" not in page_text(
        page
    )
    assert "stop_run" not in [b.key for b in page.button]
    page.button(key="discard_run").click().run()
    assert not page.exception
    assert runs.open_run() is None


def assert_no_secret(page):
    """Check every text, message, field and button on the page."""
    kinds = [
        page.markdown,
        page.caption,
        page.success,
        page.warning,
        page.error,
        page.text_input,
    ]
    shown = " ".join(str(e.value) for kind in kinds for e in kind)
    shown += " ".join(b.label for b in page.button) + " ".join(
        str(e.message) for e in page.exception
    )
    for secret in ["sk-or", "fake-key", "xxx", api.key_fingerprint(FAKE_KEY)]:
        assert secret not in shown


def test_screenshots_never_show_a_secret(page, monkeypatch, tmp_path):
    page.run()
    assert_no_secret(page)  # normal page
    page.text_input(key="run_name").input(f"oops {FAKE_KEY}")
    page.button(key="start_run").click().run()
    # Open run, key pasted as its name
    assert_no_secret(page)
    page.button(key="stop_run").click().run()
    assert_no_secret(page)  # waiting for the cost
    refresh_after(page, tmp_path, 6)
    assert "[hidden key]" in page_text(page)
    assert_no_secret(page)  # list of past runs

    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")

    monkeypatch.setattr(api, "get_key_info", fail)
    st.cache_data.clear()
    page.run()
    assert page.error
    assert_no_secret(page)  # error message


def test_pasted_key_is_hidden_even_if_start_fails(page, monkeypatch):
    page.run()

    def fail(key):
        raise requests.ConnectionError("no network")

    page.text_input(key="run_name").input(f"oops {FAKE_KEY}").run()
    # As soon as the text changes
    assert page.text_input(key="run_name").value == "oops [hidden key]"
    page.text_input(key="run_name").input(f"again {FAKE_KEY}")
    working = api.get_key_info
    monkeypatch.setattr(api, "get_key_info", fail)
    page.button(key="start_run").click().run()
    assert_no_secret(page)
    monkeypatch.setattr(api, "get_key_info", working)
    page.run()
    assert page.text_input(key="run_name").value == "again [hidden key]"
    assert_no_secret(page)


def test_name_field_is_empty_after_a_run(page, tmp_path):
    page.run()
    page.text_input(key="run_name").input("interview app")
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    refresh_after(page, tmp_path, 6)
    assert not page.exception
    assert page.text_input(key="run_name").value == ""


def fill_log(tmp_path, *names):
    """Put finished runs into the temporary log, a minute apart."""
    lines = [
        f"{name},2026-12-16T12:{n:02}:00+00:00,2026-12-16T12:{n:02}:30+00:00,0.001\n"
        for n, name in enumerate(names)
    ]
    (tmp_path / runs.RUNS_FILE).write_text("".join(lines))


def names_left():
    return [run.name for run in runs.load_runs()[0]]


def test_delete_needs_a_tick_and_a_confirmation(page, tmp_path):
    fill_log(tmp_path, "a", "b", "c")
    page.run()
    assert page.button(key="delete_selected").disabled
    page.checkbox[1].check().run()  # newest first, so this is "b"
    page.button(key="delete_selected").click().run()
    assert "Delete 1 run(s)" in page.warning[0].value
    assert names_left() == ["c", "b", "a"]  # nothing happens before "yes"
    page.button(key="cancel_delete").click().run()
    assert not page.warning and len(names_left()) == 3
    page.button(key="delete_selected").click().run()
    page.button(key="confirm_delete").click().run()
    assert not page.exception
    assert names_left() == ["c", "a"]
    assert "Deleted 1 run(s)" in page.success[0].value
    assert not any(box.value for box in page.checkbox)


def test_select_all_and_delete_everything(page, tmp_path):
    fill_log(tmp_path, "a", "*b* $x$")
    page.run()
    page.button(key="select_all").click().run()
    assert all(box.value for box in page.checkbox)
    assert page.button(key="select_all").label == "select none"
    page.button(key="delete_selected").click().run()
    page.button(key="confirm_delete").click().run()
    assert not page.exception
    assert names_left() == [] and "Past runs" not in page_text(page)


def test_same_run_twice_in_the_file_gets_one_tick_box(page, tmp_path):
    fill_log(tmp_path, "a", "b")
    log = tmp_path / runs.RUNS_FILE
    log.write_text(log.read_text() * 2)
    page.run()
    assert not page.exception
    assert len(page.checkbox) == 2
    page.checkbox[0].check().run()
    page.button(key="delete_selected").click().run()
    page.button(key="confirm_delete").click().run()
    assert names_left() == ["a", "a"]  # both copies of "b" are gone


def rename_field(page):
    """The "New name" field, or None while it is not drawn."""
    return next(
        (field for field in page.text_input if field.label == "New name"), None
    )


def test_rename_a_run(page, tmp_path):
    fill_log(tmp_path, "a", "tpyo")
    page.run()
    assert rename_field(page) is None
    page.checkbox[0].check().run()
    assert rename_field(page).value == "tpyo"  # starts with the current name
    rename_field(page).input("typo")
    page.button(key="rename_run").click().run()
    assert not page.exception and not page.warning
    assert names_left() == ["typo", "a"]
    assert "renamed" in page.success[0].value
    assert rename_field(page) is None  # unticked, so the field is closed


def test_rename_field_needs_one_tick_and_forgets_unsaved_text(page, tmp_path):
    fill_log(tmp_path, "a", "b")
    page.run()
    page.checkbox[0].check().run()
    rename_field(page).input("not saved").run()
    page.checkbox[1].check().run()
    # Two ticks: which one would be renamed?
    assert rename_field(page) is None
    page.checkbox[1].uncheck().run()
    assert rename_field(page).value == "b"
    rename_field(page).input(FAKE_KEY).run()
    assert rename_field(page).value == "[hidden key]"
    assert_no_secret(page)
    assert names_left() == ["b", "a"]


def with_used(monkeypatch, used):
    """Let the fake key have used this many of its $10."""
    monkeypatch.setattr(
        api,
        "get_key_info",
        lambda key: INFO | {"usage": used, "limit_remaining": 10 - used},
    )


def test_budget_pace_shows_both_bars_and_no_flag(page):
    page.run()
    text = page_text(page)
    assert "of 94 days" in text and "Budget used" in text
    assert "Top-up" not in text


@pytest.mark.parametrize(
    "used, flag",
    [
        (8.5, "Top-up needed soon</b>: $1.50 of $10.00 left"),
        (10.2, "Top-up needed now</b>: $0.00 of $10.00 left"),
    ],
)
def test_topup_flag(page, monkeypatch, used, flag):
    with_used(monkeypatch, used)
    page.run()
    assert not page.exception
    assert flag in page_text(page)


def test_key_without_a_limit_shows_only_the_time(page, monkeypatch):
    monkeypatch.setattr(
        api,
        "get_key_info",
        lambda key: INFO | {"limit": None, "limit_remaining": None},
    )
    page.run()
    assert not page.exception
    assert "Course time" in page_text(page) and "Budget used" not in page_text(
        page
    )


def test_first_start_asks_for_the_dates(page, monkeypatch, tmp_path):
    (tmp_path / "settings.json").unlink()
    with_used(monkeypatch, 9)
    page.run()
    assert not page.exception
    assert "Set your course dates" in page_text(page)
    assert "Course ends" not in page_text(page)
    # The flag doesn't need dates
    assert "Top-up needed soon" in page_text(page)


def test_dates_can_be_changed_on_the_page(page):
    page.run()
    page.date_input(key="course_start").set_value(date(2026, 1, 1))
    page.date_input(key="course_end").set_value(date(2027, 1, 1))
    page.button(key="save_dates").click().run()
    assert not page.exception
    assert "of 365 days" in page_text(
        page
    ) and "Course ends 01 Jan 2027" in page_text(page)
    assert settings.load_dates() == (date(2026, 1, 1), date(2027, 1, 1))


def test_wrong_order_is_refused_and_keeps_the_old_dates(page):
    page.run()
    page.date_input(key="course_end").set_value(date(2026, 1, 1))
    page.button(key="save_dates").click().run()
    assert not page.exception
    assert "after the start" in page.error[0].value
    assert "of 94 days" in page_text(page)


@pytest.mark.parametrize(
    "start, end, used, sentence",
    [
        (date(2020, 1, 1), date(2020, 3, 1), 10, "The course is over."),
        (date(2120, 1, 1), date(2120, 3, 1), 1, "started yet."),
        (date(2020, 1, 1), date(2120, 1, 1), 10, "The budget is used up."),
        (date(2020, 1, 1), date(2120, 1, 1), 9, "faster than the course"),
    ],
)
def test_sentence_fits_the_situation(
    page, monkeypatch, start, end, used, sentence
):
    settings.save_dates(start, end)
    with_used(monkeypatch, used)
    page.run()
    assert not page.exception
    assert sentence in page_text(page)
    assert (
        "✓"
        not in page_text(page)
        .split("Budget pace")[1]
        .split("Turns amber")[0]
        .split("Runway")[0]
    )


def test_no_promise_for_a_course_that_is_over(page):
    settings.save_dates(date(2020, 1, 1), date(2020, 3, 1))
    page.run()
    assert not page.exception
    assert "The course is over." in page_text(
        page
    ) and "Runway: at" in page_text(page)
    assert "enough for the course" not in page_text(page)


def test_dates_saved_in_another_tab_are_not_undone(page):
    page.run()
    # As if saved in another tab
    settings.save_dates(date(2027, 1, 4), date(2027, 3, 5))
    page.run()
    assert page.date_input(key="course_start").value == date(2027, 1, 4)
    page.date_input(key="course_end").set_value(date(2027, 4, 1))
    page.button(key="save_dates").click().run()
    assert not page.exception and not page.warning
    assert settings.load_dates() == (date(2027, 1, 4), date(2027, 4, 1))
