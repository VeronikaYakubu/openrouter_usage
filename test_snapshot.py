"""Tests of the snapshot: fake answers, no network, no real log.

Run with:  uv run pytest
"""

import requests

import snapshot
import usage_api as api

INFO = {"usage": 1.0, "usage_daily": 0.2, "limit": 10}


def use_fakes(monkeypatch, path, answer):
    """Replace the API call with `answer` and the log with `path`."""
    load, save = api.load_snapshots, api.save_snapshot  # keep the originals
    monkeypatch.setattr(api, "get_key_info", answer)
    monkeypatch.setattr(
        api, "load_snapshots", lambda key_id: load(key_id, path)
    )
    monkeypatch.setattr(
        api,
        "save_snapshot",
        lambda info, key_id, now: save(info, key_id, path=path, now=now),
    )


def test_same_answer_is_saved_only_once(tmp_path, monkeypatch):
    use_fakes(monkeypatch, tmp_path / "s.csv", lambda key: INFO)
    # A fixed clock, so the test can't fail when it runs across midnight
    # UTC.
    fixed = snapshot.datetime(2026, 12, 16, 12, tzinfo=snapshot.timezone.utc)
    monkeypatch.setattr(
        snapshot,
        "datetime",
        type("Clock", (), {"now": staticmethod(lambda tz=None: fixed)}),
    )
    assert snapshot.take_snapshot("fake-key") == "Saved a snapshot."
    assert snapshot.take_snapshot("fake-key") == "Nothing new."


def test_failure_saves_nothing_and_hides_the_key(tmp_path, monkeypatch):
    def fail(key):
        raise requests.exceptions.InvalidHeader(f"Bearer {key}")

    use_fakes(monkeypatch, tmp_path / "s.csv", fail)
    message = snapshot.take_snapshot("fake-key")
    assert message == "Failed: InvalidHeader"
    assert not (tmp_path / "s.csv").exists()


def test_missing_key_is_reported():
    assert "No OPENROUTER_API_KEY" in snapshot.take_snapshot("")
