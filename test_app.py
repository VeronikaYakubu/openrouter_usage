"""Run with:  uv run pytest   (draws the page with a fake OpenRouter, no network)"""
from datetime import datetime, timezone

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

import runs
import usage_api as api

INFO = {"label": "test", "usage": 0.0042195, "usage_daily": 0, "usage_weekly": 0.0003,
        "usage_monthly": 0.0042195, "limit": 10, "limit_remaining": 9.9957805}


@pytest.fixture
def page(monkeypatch, tmp_path):
    """The page with a fake key, a fake API answer and no access to the real logs."""
    st.cache_data.clear()
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key")
    monkeypatch.setenv("BATCH_END", "2027-03-05")
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO)
    monkeypatch.setattr(api, "load_snapshots", lambda: ([], 0))
    monkeypatch.setattr(api, "save_snapshot", lambda info, now: None)
    # Same functions, but writing to a temporary folder instead of data/
    open_, start, finish, load = runs.open_run, runs.start_run, runs.finish_run, runs.load_runs
    monkeypatch.setattr(runs, "open_run", lambda folder=tmp_path: open_(folder))
    monkeypatch.setattr(runs, "start_run", lambda name, usage, now: start(name, usage, now, tmp_path))
    monkeypatch.setattr(runs, "finish_run", lambda usage, now: finish(usage, now, tmp_path))
    monkeypatch.setattr(runs, "load_runs", lambda folder=tmp_path: load(folder))
    return AppTest.from_file("app.py", default_timeout=20)


def page_text(page):
    return " ".join(m.value for m in page.markdown)


def test_page_shows_the_small_total(page):
    page.run()
    assert not page.exception
    assert "$0.0042 / $10.00" in page_text(page)


def test_wrong_batch_end_gives_a_warning_not_a_crash(page, monkeypatch):
    monkeypatch.setenv("BATCH_END", "31.03.2027")
    page.run()
    assert not page.exception
    assert "BATCH_END" in page.warning[0].value
    assert "$0.0042" in page_text(page)


def test_error_message_never_shows_the_key(page, monkeypatch):
    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")
    monkeypatch.setattr(api, "get_key_info", fail)
    page.run()
    assert "InvalidHeader" in page.error[0].value
    assert "fake-key" not in page.error[0].value


def test_key_over_its_limit(page, monkeypatch):
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO | {"usage": 10.5, "limit_remaining": -0.5})
    page.run()
    assert not page.exception
    assert "the limit is used up" in page_text(page)
    assert "-$0.50" in page_text(page)


def test_zero_limit_is_shown_as_a_limit(page, monkeypatch):
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO | {"usage": 0, "limit": 0, "limit_remaining": 0})
    page.run()
    assert not page.exception
    assert "none set" not in page_text(page)


def test_start_and_stop_show_the_cost(page, monkeypatch):
    page.run()
    page.text_input(key="run_name").input("<b>quiz</b>")
    page.button(key="start_run").click().run()
    assert not page.exception
    assert "&lt;b&gt;quiz&lt;/b&gt;" in page_text(page)   # typed HTML is shown as text
    # The total grows during the run. Stop must ask again, not use the cached answer.
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO | {"usage": INFO["usage"] + 0.0031})
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "$0.0031" in page.success[0].value
    assert page.button(key="start_run")   # ready for the next run


def test_network_error_on_stop_keeps_the_run_open(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()

    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")
    monkeypatch.setattr(api, "get_key_info", fail)
    page.button(key="stop_run").click().run()
    assert runs.open_run() is not None
    assert all("fake-key" not in e.value for e in page.error)


def test_finished_run_appears_in_the_list(page):
    page.run()
    assert "Past runs" not in page_text(page)   # no empty table
    page.text_input(key="run_name").input("<i>quiz</i>")
    page.button(key="start_run").click().run()
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "Past runs" in page_text(page)
    assert "<td>&lt;i&gt;quiz&lt;/i&gt;</td>" in page_text(page)


def test_list_shows_only_the_newest_runs(page, monkeypatch):
    start = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
    past = [runs.Run(f"run {n}", start, start, 0.001) for n in range(12, 0, -1)]   # 12 is newest
    monkeypatch.setattr(runs, "load_runs", lambda: (past, 1))
    page.run()
    text = page_text(page)
    assert "<td>run 12</td>" in text and "<td>run 3</td>" in text
    assert "<td>run 2</td>" not in text
    assert "runs.csv" in page.warning[0].value   # the damaged line is reported


def test_answer_without_a_total_changes_nothing(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO | {"usage": None})
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "no total" in page.error[0].value
    assert runs.open_run()["usage"] == INFO["usage"]


def test_unwritable_file_gives_a_message_not_a_crash(page, monkeypatch):
    page.run()
    page.button(key="start_run").click().run()

    def locked(usage, now):
        raise PermissionError("runs.csv")
    monkeypatch.setattr(runs, "finish_run", locked)
    page.button(key="stop_run").click().run()
    assert not page.exception
    assert "PermissionError" in page.error[0].value
