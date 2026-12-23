# openrouter_usage

A small dark Streamlit page that shows how much of your OpenRouter key you have used, how fast you are spending, how long the credit lasts, and what a single run of your own app costs.

It runs on your computer with your own key. The key is sent only to OpenRouter, and your usage log stays on your computer.

## Quick start

You need [Git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), which also installs the right Python version.

1. Get the code and open its folder:
   ```
   git clone <address of this repository>
   cd openrouter_usage
   ```
2. Create your settings file, then open `.env` in an editor and put your key after `OPENROUTER_API_KEY=`:
   ```
   cp .env.example .env
   ```
3. Start the page. The first start takes longer, because uv installs the packages:
   ```
   uv run streamlit run app.py
   ```
4. Open http://localhost:8501. To stop the app, press `Ctrl+C` in the terminal.

**Course dates:** open "course dates" on the page and pick the first and last day of your batch. The page then compares your spending with the course time.

**What did a run cost?** Type a name, press Start, use your own app with the same key, then press Stop.

**Never share your key**, and never put it in a commit, an issue or a screenshot.

**Want to add something?** See [CONTRIBUTING.md](CONTRIBUTING.md).

## Design

```
usage_api.py  (logic, no Streamlit)          app.py  (web interface)
  - get_key_info(key): calls OpenRouter         - reads .env, shows errors
  - save_snapshot / load_snapshots (CSV)         - cards, gauge, chart, runway line
  - daily_spend, average_per_day, runway         - refreshes every 60 s, saves a snapshot on change
  - status_level (ok / amber / red)
                    charts.py (draws the gauge and bars as SVG text)
```

- **One job per file.** Only `usage_api.py` talks to OpenRouter. `charts.py` only turns numbers into pictures. `app.py` only arranges things on the page.
- **OpenRouter has no day-by-day history for a key**, so the app keeps its own: while the page is open it checks every 60 s and appends a row to `data/snapshots.csv` when a usage number changed or a new UTC day started. The more often you open it, the better the chart gets. Spending made while the app was closed is found from the all-time total: exact after one closed night, spread evenly and drawn pale (estimated) after several days. Grey ticks are days before the log began.
- **Several keys, one log.** Each row carries a fingerprint of its key (`k_` and the first 8 characters of a SHA-256 hash, never the key itself), and the page uses only the rows of the current key. Two keys have two unrelated totals, so comparing them would show spending that never happened. Rows from before fingerprints belong to the next key in the log.
- **Only on your computer.** The page answers only at `localhost` (`.streamlit/config.toml`), so others on the same network cannot open it.
- **Safe to screenshot.** The page never shows the key, OpenRouter's label (a shortened key) or the fingerprint. Errors show only their type, and a key pasted as a run name is replaced when you leave the field, when it is saved and when it is read (until you leave the field, it is visible). Spending and run names are visible.
- **Average per day** comes from your log once it covers 3 full days (today is left out, it is unfinished); before that it uses `usage_weekly / days so far this week`, because OpenRouter's week starts on Monday (UTC).
- **Budget pace and top-up flag.** The pace compares the share of the budget used with the share of the course that is over; the runway below looks at recent spending and predicts. The budget is the limit OpenRouter reports for the key. From 80% used, "Top-up needed soon" appears at the top of the page.
- **Colours:** all in `THEME` and `COLORS` in `charts.py` (`config.toml` repeats the few Streamlit needs). Violet = total, blue = today and daily bars, magenta = week, orange = month. The limit is teal normally, amber from 80% used, red from 95%; those three are used for nothing else.

## Files

| File | What it does |
|---|---|
| `usage_api.py` | Calls OpenRouter, keeps the snapshot log, does the maths |
| `charts.py` | Gauge and bar chart as SVG |
| `app.py` | The Streamlit page |
| `.env.example` | Template for your own `.env` |
| `snapshot.py` | Saves one snapshot without the page; can start by itself when a terminal opens (see below) |
| `runs.py` | Measures what one run cost: total at Stop minus total at Start |
| `settings.py` | Loads and saves the course dates picked on the page |
| `.github/workflows/tests.yml` | Runs all tests on Linux, Windows and macOS for every pull request |
| `conftest.py` | Test setup: stops any test from changing the real `data/` folder |
| `test_usage_api.py` | Tests for the maths (no network) |
| `test_charts.py` | Tests for the money text and the chart (no network) |
| `test_app.py` | Tests of the page with a fake OpenRouter answer (no network) |
| `test_snapshot.py` | Tests of the automatic snapshot (no network) |
| `test_runs.py` | Tests of the run cost (no network) |
| `test_settings.py` | Tests of the course dates (no network) |
| `.streamlit/config.toml` | Dark terminal theme |
| `data/snapshots.csv` | Your usage log (created on first run, not committed) |
| `data/last_snapshot.log` | One line: what the last automatic snapshot did (not committed) |
| `data/current_run.json` | The open run; exists only between Start and Stop (not committed) |
| `data/runs.csv` | Finished runs (not committed) |
| `data/settings.json` | Your course dates (not committed) |

## Function contracts

| Function | In | Out | Does NOT do |
|---|---|---|---|
| `get_key_info(api_key)` | the key | OpenRouter's `data` dict (`usage`, `usage_daily`, `usage_weekly`, `usage_monthly`, `limit`, `limit_remaining`, `label`, ...) | retry, save anything, print |
| `key_fingerprint(api_key)` | the key | `k_` and 8 characters, always the same for the same key | reveal the key, check that it works |
| `load_snapshots(key_id)` | key fingerprint, the CSV log | (rows of this key, number of damaged or future-dated lines skipped) | repair the file |
| `daily_spend(snapshots, days=14)` | log rows | list of `DaySpend(day, amount or None, estimated)`, oldest first | know the exact day of spending after several closed days |
| `share_used(info)` | API answer | share of the current limit (0..1) or None | compare the all-time total with a resetting limit |
| `should_save(info, snapshots, now)` | API answer, log rows, UTC time | True if the answer adds something new; False if it has no total or is older than the last row | save anything, look at the limit |
| `runway(remaining, avg_per_day)` | $ left, $ per day | `(days_left, date)`, `(3650, None)` beyond 10 years, `(0, today)` when used up, or `(None, None)` | guess when there is no limit |
| `take_snapshot(api_key)` | the key | short text: saved, nothing new or failed | retry, show the key |
| `start_run(name, usage, key_id, now)` | name, total $, key fingerprint, UTC time | saves the open run; `ValueError` if one is open | call the API |
| `open_run()` | the open-run file | dict with name, started, usage, key_id, or None | change the file |
| `finish_run(usage, key_id, now)` | total $, key fingerprint, UTC time | `Run(name, started, finished, cost)`, also logged; `ValueError` if none is open, another key is used (the run stays open) or the total went down | call the API |
| `write_in_one_step(path, content)` | path, new content as bytes | the replaced file, never half-written | keep the old content |
| `append_run(run, path)` | a `Run`, the log | the log with one more row | change the old rows |
| `discard_run(run)` | the run shown on the page | True if it was deleted | touch another open run or finished runs |
| `delete_runs(selected)` | finished runs from `load_runs` | number of runs removed, for good | touch the open run, damaged lines or the spending data |
| `rename_run(run, new_name)` | a finished run, text | True if renamed, False if it is no longer in the log | change its times or cost |
| `rewrite_log(selected, change, data_dir)` | runs, a function that changes one line | number of lines changed; shared by delete and rename | change any other line |
| `hide_secrets(text)` | any text | the text with `[hidden key]` in place of keys, shortened keys and fingerprints | recognise very short pieces of a key |
| `clean_name(text)` | typed text | a name without secrets, at most 200 characters, or "unnamed run" | change the name of a saved run |
| `load_runs()` | the run log | (runs newest first, number of damaged lines skipped) | repair the file |
| `topup_state(info)` | API answer | `None`, `"soon"` (from 80% used) or `"now"` | raise a flag for a limit that refills by itself |
| `course_progress(start, end)` | first and last day | (days passed, total days, share); `ValueError` if the end is not later | load the dates |
| `budget_pace(used, time)` | two shares (0..1) | `"slower"`, `"on pace"` (up to 5 points more money than time) or `"faster"` | predict the future (see `runway`) |
| `course_phase(start, end)` | first and last day | `"before"`, `"during"` or `"after"` | compare money |
| `load_dates()` | the settings file | `CourseDates(start, end)`, or None if missing, damaged or locked | show a message |
| `save_dates(start, end)` | two dates | the saved file; `ValueError` if one is missing or the end is not later | check that the course is current |
| `progress_html(label, value, share, color)` | two texts, share, colour | one labelled bar as HTML | escape the texts |
| `format_money(amount)` | $ amount or None | text: 2 decimals, 4 under one cent | change the stored value |
| `format_duration(duration)` | a timedelta | text such as `0:05:12` | show fractions of a second |

## Run

```
cd openrouter_usage
uv run streamlit run app.py        # http://localhost:8501
uv run python snapshot.py         # save one snapshot by hand
uv run pytest                      # tests
```

Needs `.env` with `OPENROUTER_API_KEY=...` (never committed). The course dates are set on the page.

## Linux, macOS and Windows

The Python code is the same everywhere. On a new computer: install uv, copy the project, create `.env`, run `uv sync`. `.venv` can't be copied between systems, and each computer keeps its own log in `data/`.

Only the automatic snapshot needs a hook that fits the terminal. Adjust the folder if the project is somewhere else.

**Linux / WSL** (`~/.bash_aliases`) and **macOS** (`~/.zshrc`):

```bash
openrouter_dir=~/path/to/openrouter_usage
if [ -x "$openrouter_dir/.venv/bin/python" ]; then
    mkdir -p "$openrouter_dir/data"
    ("$openrouter_dir/.venv/bin/python" "$openrouter_dir/snapshot.py" > "$openrouter_dir/data/last_snapshot.log" 2>&1 &)
fi
unset openrouter_dir
```

**Windows PowerShell** (open the file with `notepad $PROFILE`), for a project folder on Windows itself, not in WSL:

```powershell
$dir = "$HOME\path\to\openrouter_usage"
$py = "$dir\.venv\Scripts\python.exe"
if (Test-Path $py) {
    New-Item -ItemType Directory -Force "$dir\data" | Out-Null
    # PowerShell needs two different files for normal output and errors
    Start-Process $py -ArgumentList "`"$dir\snapshot.py`"" -NoNewWindow `
        -RedirectStandardOutput "$dir\data\last_snapshot.log" `
        -RedirectStandardError "$dir\data\last_snapshot_errors.log"
}
```

Status: written for WSL first. The macOS and Windows hooks have not been tried on a real machine yet.

## Known limits

- The chart can only estimate which day money was spent on when the app was closed for several days.
- Live update works only while the page is open: every 60 s, with a 55 s cache. The refresh button clears the cache.
- `usage_daily` resets at midnight UTC (not at midnight where you live), so "today" follows UTC days.
- After changing `.env`, restart the app: a running app keeps the old key.
- If the limit resets (for example monthly), the runway ignores the refill and can look too short.
- A run's cost includes everything that used the key between Start and Stop, also other apps.
- OpenRouter may count a call late (delay not measured yet). Stopping too early gives a cost that is too low.

## Ideas for later

Optional features that nobody is working on yet. Pick one if you like it.

- **Undo for deleted runs:** deleting is final today. Before each deletion, copy `data/runs.csv` to a backup file, and add a "restore" button. Restoring should add the missing runs back, so that runs finished after the deletion are not lost.
- **Average cost per run name:** several runs with the same name could be summarised as one line: how many runs, and the average cost. That makes it easy to compare models or prompts.

## Design log (newest first)

- **2026-12-23:** `CONTRIBUTING.md` and automatic tests on three systems.
- **2026-12-23:** budget pace (money used compared with course time) and a "Top-up needed soon" flag. The course dates are picked on the page, so every batch can use its own; `BATCH_END` in `.env` is no longer used.
- **2026-12-23:** a finished run can be renamed under "manage runs".
- **2026-12-23:** finished runs can be deleted under "manage runs", with a confirmation.
- **2026-12-23:** no key, key label or fingerprint on the page, and the page is reachable only from your own computer.
- **2026-12-23:** key fingerprint in the snapshot log and the open run, so changing the API key no longer creates false spending.
- **2026-12-23:** ready to share: quick start, `.env.example`, and no personal setup notes.
- **2026-12-23:** fixes from the third review: run files are replaced in one step (never half-written), a run is never logged twice, an answer without a total is refused, an old cached answer is not logged after a newer one, and rows dated in the future are skipped with a warning.
- **2026-12-23:** table of the last 10 runs. Older ones stay in `data/runs.csv`.
- **2026-12-23:** Start and Stop buttons. Both ask OpenRouter again instead of using the cached total, and an open run shows its cost so far.
- **2026-12-23:** `runs.py` measures the cost of one run from the all-time total before and after. The open run is kept in a file, so a page reload does not lose it.
- **2026-12-23:** `snapshot.py` saves a snapshot whenever a terminal opens, so daily spending is known without opening the page.
- **2026-12-23:** fixes from the second review: average label no longer cut off, a used-up limit and a $0 limit are shown correctly.
- **2026-12-23:** new colours: neutral dark background and one accent per number, because the all-green look was tiring.
- **2026-12-23:** fixes from the first code review: missed spending, average, very long runway, midnight timestamps, damaged log lines, wrong `BATCH_END`, resetting limits, and no API key in error messages.
- **2026-12-23:** live update every 60 s (Streamlit fragment); a snapshot is saved only on change or a new UTC day.
- **2026-12-23:** amounts under one cent show 4 decimals (they were rounded to $0.00), and a new "Used in total" card shows all-time usage.
- **2026-12-16:** first version: OpenRouter `/key`, CSV snapshot log, gauge + daily bars + runway, terminal theme (look B).

## License

MIT, see [LICENSE](LICENSE): use, change and share it, but keep the copyright notice.
