<div align="center">

# $ openrouter-usage --watch

**See what your OpenRouter key spends, how long the credit lasts, and what each run of your app costs.**

[![tests](https://github.com/VeronikaYakubu/openrouter_usage/actions/workflows/tests.yml/badge.svg)](https://github.com/VeronikaYakubu/openrouter_usage/actions/workflows/tests.yml)
![Python 3.14](https://img.shields.io/badge/python-3.14-338CED)
![Streamlit](https://img.shields.io/badge/built%20with-Streamlit-E24D8B)
[![License: MIT](https://img.shields.io/badge/license-MIT-9887EF)](LICENSE)

[Quick start](#quick-start) · [What you get](#what-you-get) · [Privacy](#privacy) · [Contribute](#contribute) · [How it works](#design)

<img src="docs/images/overview.png" width="820" alt="The page: $3.39 of $10.00 used, a gauge at 34%, cards for remaining, today, this week and this month, and two bars comparing budget with course time">

<sub>All pictures show sample data.</sub>

</div>

## Why

One call to a language model often costs less than a cent, so it is hard to notice where the money goes. This page shows even the tiny amounts, keeps the daily history that OpenRouter doesn't offer for a key, and tells you early when the credit won't last.

It runs on your own computer, with your own key.

## What you get

| | |
|---|---|
| 🔴 **Live numbers** | Total, today, this week, this month and what is left. Refreshes every 60 s. |
| 🧾 **Cost per run** | Press Start, use your app, press Stop. The cost follows by itself; that can take a few minutes. |
| 🐢 **Budget pace** | Is your money moving faster than your course? |
| 📊 **Daily spending** | The last 14 days, with your average. |
| ⏳ **Runway** | How many days the credit lasts, and whether that is enough. |
| 🚩 **Top-up flag** | A warning from 80% used, before your app stops working. |

**Good to know:** your spending is always there, because OpenRouter counts it even while the page is closed. Runs are different: the page records one only when you press Start before it and Stop after it. The daily chart begins on the day you first open the page.

### What did that run cost?

Compare two models or two prompts with real numbers. Finished runs stay in a list, where you can rename or delete them.

**After Stop, the app waits for the cost.** It can take a few minutes until OpenRouter has recorded your calls. Keep the page open and don't use the key for anything else during that time. [Why this matters](#how-exact-is-the-cost-of-a-run)

<img src="docs/images/runs.png" width="820" alt="A list of five finished runs with start, duration and cost, for example a chat app with a small model for $0.02 and with a large model for $0.24">

### Where does the money go?

A bar for each day, your average, and how long the rest will last. Pale bars are estimates for days when the app was closed.

<img src="docs/images/daily-spend.png" width="820" alt="Bar chart of daily spending over 14 days with an average of $0.21 per day, and a line saying the credit lasts about 31 days">

### When do I need more credit?

The page turns amber from 80% used and red from 95%.

<img src="docs/images/top-up.png" width="820" alt="The page in amber: a flag says top-up needed soon, $1.40 of $10.00 left, and the gauge shows 86%">

## Quick start

### Tools you need

Already have them? Go straight to [the app](#get-and-start-the-app).

- [Git](https://git-scm.com/downloads), to download the project.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), to run it. It gets the right Python version and all packages by itself.
- Your own OpenRouter key.

### Get and start the app

1. Get the code and open its folder:
   ```
   git clone https://github.com/VeronikaYakubu/openrouter_usage.git
   cd openrouter_usage
   ```
2. Create the file for your key. This copies the empty template to a new file called `.env`:
   ```
   cp .env.example .env
   ```
   Open `.env` (Windows: `notepad .env`, Mac: `open -e .env`, Linux: `nano .env`), put your key after `OPENROUTER_API_KEY=` and save. Git ignores this file, so your key stays on your computer.
3. Start the page. The first start takes longer, because uv installs the packages:
   ```
   uv run streamlit run app.py
   ```
4. The page opens in your browser. If it doesn't, open the link shown in the terminal. It starts with `localhost`, which means your own computer: only you can see the page, and only while the app is running.
5. To stop the app, press `Ctrl+C` in the terminal.

Then open "course dates" on the page and pick your first and last day, so that it can compare your spending with the time.

<details>
<summary><b>Windows blocks the app?</b> (error 4551, "application control policy")</summary>

Smart App Control, a protection in Windows 11, blocks programs without a signature. The Python that uv downloads has none, but the one from python.org does. You don't need to switch the protection off.

Run these in PowerShell, in the project folder:

1. Install the signed Python. If `py` is not found, get the Python install manager from [python.org](https://www.python.org/downloads/) first:
   ```
   py install 3.14
   ```
2. Build the project's environment again with it. Your `.env` stays as it is:
   ```
   uv venv --clear --no-managed-python --python 3.14
   ```
3. Start the page. Use this command from now on:
   ```
   uv run --no-managed-python python -m streamlit run app.py
   ```

</details>

## Privacy

- **Your key** stays in `.env`, which Git ignores. It is sent only to OpenRouter.
- **Your spending** stays in the `data/` folder on your computer. Git ignores it too.
- **Only you can open the page:** it answers only on your own computer, not on the network.
- **Made for screenshots:** the page itself never displays your key. If you paste a key into a name field by mistake, it is hidden as soon as you leave the field. Your spending and run names are visible.

**Never share your key**, and never put it in a commit, an issue, a chat or a screenshot. Take a quick look at the picture before you share it.

## Contribute

New features, fixes and questions are welcome. Pick one of the [ideas](IDEAS.md) or bring your own, and see [CONTRIBUTING.md](CONTRIBUTING.md) for the steps. The tests need no key and no internet.

---

# For developers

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

<details>
<summary>Show what each file does</summary>

| File | What it does |
|---|---|
| `usage_api.py` | Calls OpenRouter, keeps the snapshot log, does the maths |
| `charts.py` | Gauge and bar chart as SVG |
| `app.py` | The Streamlit page |
| `.env.example` | Template for your own `.env` |
| `snapshot.py` | Saves one snapshot without the page; can start by itself when a terminal opens (see below) |
| `runs.py` | Measures what one run cost: total some minutes after Stop minus total at Start |
| `settings.py` | Loads and saves the course dates picked on the page |
| `.github/workflows/tests.yml` | Runs all tests on Linux, Windows and macOS for every pull request |
| `conftest.py` | Test setup: stops any test from changing the real `data/` folder |
| `test_usage_api.py` | Tests for the maths (no network) |
| `test_charts.py` | Tests for the money text and the chart (no network) |
| `test_app.py` | Tests of the page with a fake OpenRouter answer (no network) |
| `test_snapshot.py` | Tests of the automatic snapshot (no network) |
| `test_runs.py` | Tests of the run cost (no network) |
| `test_settings.py` | Tests of the course dates (no network) |
| `.streamlit/config.toml` | Dark terminal theme and font |
| `static/` | The font JetBrains Mono, with its own license |
| `docs/images/` | README pictures, made with sample data |
| `data/snapshots.csv` | Your usage log (created on first run, not committed) |
| `data/last_snapshot.log` | One line: what the last automatic snapshot did (not committed) |
| `data/current_run.json` | The open run; exists from Start until its cost is saved (not committed) |
| `data/runs.csv` | Finished runs (not committed) |
| `data/settings.json` | Your course dates (not committed) |

</details>

## Function contracts

<details>
<summary>Show what goes into and comes out of each function</summary>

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
| `open_run()` | the open-run file | dict with name, started, usage, key_id, stopped (None while running), cost (only if known but not logged yet), or None | change the file |
| `one_at_a_time(function)` | a function that changes the run files | the same function, used by one browser tab at a time | protect against a second copy of the app |
| `update_open_run(data_dir, **new)` | folder, values by name | the open-run file with these values | check the values |
| `stop_run(now)` | UTC time | saves the Stop time in the open-run file; `ValueError` if none is open | calculate the cost, call the API |
| `settle_run(usage, key_id, now)` | total $ or None, key fingerprint, UTC time | None while waiting, else `Run(name, started, finished, cost)`, also logged, with cost None if none arrived in time | wait, call the API |
| `same_key(run, key)` | the open run, the key | True if the run was started with this key | check that the key works |
| `settle(key, usage, asked_at)` | the key, total $ or None, UTC time | the result text for the page | draw it |
| `write_in_one_step(path, content)` | path, new content as bytes | the replaced file, never half-written | keep the old content |
| `append_run(run, path)` | a `Run`, the log | the log with one more row | change the old rows |
| `discard_run(run)` | the run shown on the page | True if it was deleted | touch another open run or finished runs |
| `delete_runs(selected)` | finished runs from `load_runs` | number of runs removed, for good | touch the open run, damaged lines or the spending data |
| `rename_run(run, new_name)` | a finished run, text | True if renamed, False if it is no longer in the log | change its times or cost |
| `rewrite_log(selected, change, data_dir)` | runs, a function that changes one line | number of lines changed; shared by delete and rename | change any other line |
| `hide_secrets(text)` | any text | the text with `[hidden key]` in place of keys, shortened keys and fingerprints | recognise very short pieces of a key |
| `clean_name(text)` | typed text | a name without secrets, at most 200 characters, or "unnamed run" | change the name of a saved run |
| `cost_text(cost, money)` | $ or None, a function that formats money | the cost as text, or "no response from log" for None | show an unknown cost as $0.00 |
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

</details>

## Run

```
cd openrouter_usage
uv run streamlit run app.py        # start the page
uv run python snapshot.py         # save one snapshot by hand
uv run pytest                      # tests
uv run ruff format                 # set the layout of the code (PEP 8)
uv run ruff check                  # report what else breaks PEP 8
```

Needs `.env` with `OPENROUTER_API_KEY=...` (never committed). The course dates are set on the page.

## Linux, macOS and Windows

<details>
<summary>Show the setup for each system and the automatic snapshot</summary>

The Python code is the same everywhere. On a new computer: install uv, copy the project, create `.env`, run `uv sync`. `.venv` can't be copied between systems, and each computer keeps its own log in `data/`.

Only the automatic snapshot needs a hook that fits the terminal. Replace `path/to` with the place where you put the project.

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

</details>

## Known limits

### How exact is the cost of a run?

**The most precise measurement:** only one person uses the key at a time, and that person makes no further API calls until the cost of the run has been recorded.

**Costs arrive late.** OpenRouter does not add a call to the key's total at the moment the call ends. In five runs on 2026-12-25 the cost was first seen 41 to 97 seconds after Stop (the page checks only every 60 s, so the real delay may be shorter). OpenRouter's documentation mentions no delay, so there is no guaranteed maximum.

So the app does not save the cost at Stop. It decides again at every refresh of the page:

| Time since Stop | The total has grown | It has not grown | No usable answer (OpenRouter unreachable, another key in `.env`, or a total lower than at Start) |
|---|---|---|---|
| under 2 min | wait | wait | wait |
| 2 to 5 min | save the cost | wait | wait |
| 5 to 10 min | save the cost | save "no response from log" | wait |
| over 10 min | save "no response from log" | save "no response from log" | save "no response from log" |

If the cost is known but `data/runs.csv` can't be written, for example because it is open in Excel, the app keeps the cost and tries again at every refresh.

> **The 2 minutes are our own choice, not a promise by OpenRouter.** In five runs on 2026-12-25 the cost was first seen 41 to 97 seconds after Stop. That is a small sample from one evening. If OpenRouter takes longer, a run with several calls can be saved with a cost that is **too low, without a warning**. For an important measurement, compare the cost with the Logs page of OpenRouter. To wait longer, change `MIN_WAIT` in `runs.py`, but keep it below `MAX_WAIT` (5 minutes), and `MAX_WAIT` below `TOO_LATE` (10 minutes). Otherwise runs are saved without a cost.

It waits at all, even if the total has already grown, because the first call of a run can be counted before the last one. After 10 minutes the total may include other spending, so no cost is saved. This happens when the page was closed: the decision then waits until you open it again.

**Costs can be mixed up.** The app does not see single calls. It sees one number, the all-time total of the key, and calculates `cost = total when the cost is saved - total at Start`. Everything that reaches the total between these two moments counts as this run, no matter who or what caused it. Example:

| Time | What happens | Total of the key |
|---|---|---|
| 12:00 | Start run A | $1.000 |
| 12:01 | Run A makes a call for $0.005, not counted yet | $1.000 |
| 12:02 | Stop run A: the app starts waiting | $1.000 |
| 12:03 | You make call B for $0.020, not meant for run A | $1.000 |
| 12:04 | OpenRouter has counted both calls | $1.025 |
| 12:05 | The app saves **$0.025 instead of $0.005** for run A | $1.025 |

The same happens in three other cases:

- Another person or another app uses the same key during the run or the wait.
- A call made shortly **before** Start is counted after Start: it is added to the new run.
- A call of run A is counted only after its cost was saved, and run B is already open: it is added to B.

The app hides Start while a run is waiting and shows a warning, but it cannot detect a mixup, because the total does not say where the money came from. Your total spending is still correct; only the split between runs is wrong.

**A run without a cost** has the cost `unknown` in `data/runs.csv` and shows "no response from log" in the list, never $0.00. Runs with a free model end like this too, because their total never grows.

### Other limits

- The chart can only estimate which day money was spent on when the app was closed for several days.
- Live update works only while the page is open: every 60 s, with a 55 s cache. The refresh button clears the cache.
- `usage_daily` resets at midnight UTC (not at midnight where you live), so "today" follows UTC days.
- After changing `.env`, restart the app: a running app keeps the old key.
- If the limit resets (for example monthly), the runway ignores the refill and can look too short.

## Design log (newest first)

<details>
<summary>Show all changes</summary>

- **2026-12-25:** the shortest wait after Stop is 2 minutes instead of 3, based on five measured runs. The known limits explain the risk. The page itself gives no exact time, because OpenRouter promises none.
- **2026-12-25:** after Stop the app waits 3 to 5 minutes for the cost, because reading it at once gave $0.00. `finish_run` became `stop_run` (saves the time) and `settle_run` (decides at every refresh). There is no loop, and the time limit is kept in the file, so waiting always ends once the page is open. Only one browser tab at a time can change the run files, and an open run stays visible without a network. A total lower than at Start no longer deletes the run.
- **2026-12-25:** a run can have no known cost (`unknown` in the log, "no response from log" on the page), so that it never looks like a free run. First part of waiting for the cost after Stop. The known limits now explain late costs and mixups.
- **2026-12-23:** first try on a real Windows 11 computer. Smart App Control blocked uv's Python, so the quick start explains how to use the signed one.
- **2026-12-23:** code formatted to PEP 8 with `ruff` (79 characters per line, 72 for comments).
- **2026-12-23:** JetBrains Mono for the whole page. The font files are in the project, so opening the page contacts no font service.
- **2026-12-23:** new start of the README with pictures (sample data), and no personal details in examples and tests.
- **2026-12-23:** `CONTRIBUTING.md`, `IDEAS.md` and automatic tests on three systems.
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

</details>

## License

MIT, see [LICENSE](LICENSE): use, change and share it, but keep the copyright notice. The font JetBrains Mono in `static/` has its own license, the [SIL Open Font License](static/JetBrainsMono-LICENSE.txt).
