"""Glue: save one snapshot without opening the page, then exit.

Can be started in the background whenever a terminal opens (see
README.md).
By hand:  uv run python snapshot.py
"""

import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

import usage_api as api


def take_snapshot(api_key):
    """Ask OpenRouter once and log the answer if it is new.

    In: the API key.
    Out: a short text saying what happened (never contains the key).
    Does NOT retry: the next terminal tries again.
    """
    if not api_key:
        return "No OPENROUTER_API_KEY found in .env."
    # Time first, as in app.py: an answer from around midnight must not
    # count for the new day.
    asked_at = datetime.now(timezone.utc)
    try:
        info = api.get_key_info(api_key)
    except requests.RequestException as err:
        # Only the error type: the full text of some errors contains the
        # API key.
        return f"Failed: {type(err).__name__}"
    key_id = api.key_fingerprint(api_key)
    snapshots, _ = api.load_snapshots(key_id)
    if not api.should_save(info, snapshots, asked_at):
        return "Nothing new."
    api.save_snapshot(info, key_id, now=asked_at)
    return "Saved a snapshot."


if __name__ == "__main__":
    # Full path to .env, because a new terminal starts in another
    # folder.
    load_dotenv(Path(__file__).parent / ".env")
    message = take_snapshot((os.getenv("OPENROUTER_API_KEY") or "").strip())
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}")
