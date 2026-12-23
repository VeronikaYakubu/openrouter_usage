"""Run with:  uv run pytest   (draws the page with a fake OpenRouter, no network)"""
import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

import usage_api as api

INFO = {"label": "test", "usage": 0.0042195, "usage_daily": 0, "usage_weekly": 0.0003,
        "usage_monthly": 0.0042195, "limit": 10, "limit_remaining": 9.9957805}


@pytest.fixture
def page(monkeypatch):
    """The page with a fake key, a fake API answer and no access to the real log."""
    st.cache_data.clear()
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-key")
    monkeypatch.setenv("BATCH_END", "2027-03-05")
    monkeypatch.setattr(api, "get_key_info", lambda key: INFO)
    monkeypatch.setattr(api, "load_snapshots", lambda: ([], 0))
    monkeypatch.setattr(api, "save_snapshot", lambda info, now: None)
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
