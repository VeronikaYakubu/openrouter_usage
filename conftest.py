"""Shared test setup, loaded by pytest itself before any test."""

from pathlib import Path

import pytest

REAL_DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def protect_real_data(monkeypatch):
    """Fail any test that tries to change the real data/ folder.

    autouse=True applies it to every test, so nobody has to remember it.
    """

    def guarded(original):
        def wrapper(path, *args, **kwargs):
            mode = args[0] if args else kwargs.get("mode", "r")
            only_reads = original.__name__ == "open" and not set(
                str(mode)
            ) & set("wax+")
            if path.parent == REAL_DATA and not only_reads:
                raise AssertionError(
                    f"A test tried to change the real file {path.name}"
                )
            return original(path, *args, **kwargs)

        return wrapper

    for name in ("open", "write_bytes", "replace", "unlink"):
        monkeypatch.setattr(Path, name, guarded(getattr(Path, name)))
