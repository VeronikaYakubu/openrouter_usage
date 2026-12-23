# CLAUDE.md: openrouter_usage

Only what's special to this project. General and course rules come from the CLAUDE.md files above.

- Key: `OPENROUTER_API_KEY` from `.env`.
- One job per file: only `usage_api.py` calls OpenRouter; `charts.py` draws; `app.py` lays out the page.
- Tests (`uv run pytest`) need no network, but ask me before running them, as for any run.
- Keep the terminal look (colours in `.streamlit/config.toml` and `charts.py`).
