"""Interface: the Streamlit page. Run with:  uv run streamlit run app.py"""
import os
from datetime import datetime, timezone
from html import escape

import requests
import streamlit as st
from dotenv import load_dotenv

import runs
import usage_api as api
from charts import COLORS, THEME, bars_svg, format_duration, format_money, gauge_svg

load_dotenv()
st.set_page_config(page_title="OpenRouter usage", page_icon="▮", layout="centered")

CSS = """
<style>
.stApp { background:var(--bg); color:var(--text); }
header[data-testid="stHeader"] { background:transparent; }
.block-container { max-width:880px; padding-top:2rem; }
.k { color:var(--total); font-size:11px; letter-spacing:.14em; text-transform:uppercase; font-weight:700; }
.h1 { font-size:28px; font-weight:700; margin:2px 0 2px; }
.sub { color:var(--muted); font-size:13px; margin-bottom:14px; }
.card { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
.lab { color:var(--muted); font-size:12px; }
.val { font-size:24px; font-weight:700; margin-top:4px; }
.note { background:var(--card); border-left:4px solid var(--level); border-radius:8px; padding:12px 16px; font-size:14px; }
.note b { color:var(--level); }
.runs { width:100%; border-collapse:collapse; margin-top:8px; font-size:14px; }
.runs th, .runs td { border:0; border-top:1px solid var(--border); padding:6px 8px 6px 0; text-align:left; }
.runs th { color:var(--muted); font-size:12px; font-weight:400; border-top:0; }
.runs .num { text-align:right; }
</style>
"""

LIVE_SECONDS = 60    # how often the open page refreshes itself
CACHE_SECONDS = 55   # a bit shorter, so each refresh finds the old answer expired
RUNS_SHOWN = 10      # older runs stay in data/runs.csv


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def fetch(api_key):
    """Return (API answer, UTC time of the call). Cached so extra reruns don't call the API."""
    # Time first: an answer that arrives just after midnight must not count for the new day.
    asked_at = datetime.now(timezone.utc)
    return api.get_key_info(api_key), asked_at


def card(label, value, color=None):
    """HTML for one number card. color draws a stripe on the left edge; the text stays neutral."""
    style = f' style="border-left:4px solid {color}"' if color else ""
    return f'<div class="card"{style}><div class="lab">{label}</div><div class="val">{value}</div></div>'


def handle_run_click(key, starting):
    """Start or stop a run. Streamlit calls this before it redraws the page.

    In: the API key; starting=True for Start, False for Stop.
    Out: nothing; the result text goes to st.session_state["run_message"].
    Does NOT draw anything.
    """
    # The cached total can be 55 s old, which would give a wrong cost: always ask again.
    fetch.clear()
    try:
        info, asked_at = fetch(key)
        usage = info.get("usage")
        if usage is None:   # counting it as $0 would give a wildly wrong cost
            raise ValueError("OpenRouter sent no total. Nothing changed, try again.")
        if starting:
            runs.start_run(st.session_state.get("run_name", ""), usage, asked_at)
            message = None   # the running card says enough
        else:
            run = runs.finish_run(usage, asked_at)
            message = "success", f"Run finished: {format_money(run.cost)} in {format_duration(run.duration)} (h:mm:ss)."
    except requests.RequestException as err:
        # Must come first: requests errors can also be ValueError or OSError, and their text can contain the key.
        message = "error", f"Could not read the total ({type(err).__name__}). Nothing changed, try again."
    except OSError as err:   # full disk, or the file is open in another program
        message = "error", f"Could not write the run files ({type(err).__name__}). Check the data folder, then try again."
    except ValueError as err:   # our own messages
        message = "error", str(err)
    st.session_state["run_message"] = message


def run_section(key, usage):
    """Draw Start (with a name field) or, while a run is open, its cost so far and Stop."""
    run = runs.open_run()
    if run is None:
        field, button = st.columns([3, 1], vertical_alignment="bottom")
        field.text_input("What did this run cost?", key="run_name", placeholder="e.g. interview app, 5 questions")
        button.button("▶ start run", key="start_run", on_click=handle_run_click, args=(key, True))
    else:
        so_far = format_money(max(usage - run["usage"], 0))
        # escape: the name is typed text, so a "<" in it must not become HTML
        label = f'Running since {run["started"].astimezone():%H:%M}: {escape(run["name"])}'
        st.markdown(card(label, f"{so_far} so far", THEME["total"]), unsafe_allow_html=True)
        st.button("■ stop run", key="stop_run", on_click=handle_run_click, args=(key, False))
        st.caption("OpenRouter may count a call late. Press refresh until the amount stops growing, then stop.")

    message = st.session_state.get("run_message")
    if message:
        kind, text = message
        (st.success if kind == "success" else st.error)(text)


def past_runs_section():
    """Draw the newest RUNS_SHOWN finished runs as a table; nothing if there are none."""
    past, skipped = runs.load_runs()
    if skipped:
        st.warning(f"Skipped {skipped} damaged line(s) in data/runs.csv.")
    if not past:
        return
    # One table row per run. escape: the name is typed text and must not become HTML.
    rows = "".join(
        f"<tr><td>{escape(run.name)}</td><td>{run.started.astimezone():%d %b, %H:%M}</td>"
        f'<td class="num">{format_duration(run.duration)}</td><td class="num">{format_money(run.cost)}</td></tr>'
        for run in past[:RUNS_SHOWN]
    )
    st.markdown(
        f'<div class="card"><div class="lab">Past runs, newest first (last {RUNS_SHOWN})</div>'
        '<table class="runs"><tr><th>Run</th><th>Started</th><th class="num">Time (h:mm:ss)</th>'
        f'<th class="num">Cost</th></tr>{rows}</table></div>',
        unsafe_allow_html=True,
    )


# A fragment is a part of the page that Streamlit can rerun alone, here on a timer.
@st.fragment(run_every=LIVE_SECONDS)
def main():
    """Draw the whole page. Reruns every LIVE_SECONDS while the page is open."""
    key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    if not key:
        st.error("No OPENROUTER_API_KEY found. Put it in .env next to app.py.")
        st.stop()

    if st.button("↻ refresh"):
        fetch.clear()

    try:
        info, fetched_at = fetch(key)
    except requests.HTTPError as err:
        st.error(f"OpenRouter said no ({err.response.status_code}). Check the key in .env.")
        st.stop()
    except requests.RequestException as err:
        # Only the error type: the full text of some errors contains the API key.
        st.error(f"Could not reach OpenRouter ({type(err).__name__}). Check your connection and the key in .env.")
        st.stop()

    # Live refresh would add a row every minute, so save only when something changed.
    # fetched_at (not "now") keeps an answer from just before midnight on its own day.
    snapshots, skipped = api.load_snapshots()
    if api.should_save(info, snapshots, fetched_at):
        api.save_snapshot(info, now=fetched_at)
        snapshots, skipped = api.load_snapshots()
    if skipped:
        st.warning(f"Skipped {skipped} damaged or future-dated line(s) in data/snapshots.csv.")

    usage = info.get("usage", 0) or 0
    limit = info.get("limit")
    remaining = info.get("limit_remaining")
    used_share = api.share_used(info)
    level = api.status_level(used_share)
    per_day = api.daily_spend(snapshots)
    avg, avg_source = api.average_per_day(info, per_day)
    days_left, empty_on = api.runway(remaining, avg)
    try:
        batch_end = api.batch_end_from_env()
    except ValueError:
        batch_end = None
        st.warning("BATCH_END in .env must look like 2027-03-05. Skipping the course-end check.")

    color = COLORS[level]
    # Hand the Python colours to the CSS as variables: "bg" becomes --bg, and so on.
    css_vars = "".join(f"--{name}:{value};" for name, value in (THEME | {"level": color}).items())
    st.markdown(f"<style>.stApp {{{css_vars}}}</style>" + CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="k">API usage · personal monitor</div>'
        '<div class="h1">$ openrouter-usage --watch</div>'
        f'<div class="sub">Key: {info.get("label", "?")} · updated {fetched_at.astimezone():%d %b %Y, %H:%M:%S} · live, every {LIVE_SECONDS} s</div>',
        unsafe_allow_html=True,
    )

    # The all-time total comes first: unlike "Today", it never resets at midnight UTC.
    # "/ limit" is left out when the limit resets, because the total never does.
    fixed_limit = limit is not None and not info.get("limit_reset")
    total_text = format_money(usage) + (f" / {format_money(limit)}" if fixed_limit else "")
    st.markdown(card("Used in total", total_text, THEME["total"]), unsafe_allow_html=True)

    left, right = st.columns([1, 2])
    with left:
        if limit is not None:
            st.markdown(f'<div class="card" style="text-align:center">{gauge_svg(used_share, limit, level)}</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(card("Limit", "none set"), unsafe_allow_html=True)
    with right:
        a, b = st.columns(2)
        rem_text = format_money(remaining) if remaining is not None else "∞"
        a.markdown(card("Remaining", rem_text, color), unsafe_allow_html=True)
        b.markdown(card("Today", format_money(info.get('usage_daily')), THEME["day"]), unsafe_allow_html=True)
        a.markdown(card("This week", format_money(info.get('usage_weekly')), THEME["week"]), unsafe_allow_html=True)
        b.markdown(card("This month", format_money(info.get('usage_monthly')), THEME["month"]), unsafe_allow_html=True)

    run_section(key, usage)
    past_runs_section()

    st.markdown(
        '<div class="card"><div class="lab" style="margin-bottom:10px">'
        'Daily spend, last 14 days (from your saved snapshots; pale = estimated, grey = no data)</div>'
        f'{bars_svg(per_day, avg)}</div>',
        unsafe_allow_html=True,
    )

    if days_left is None:
        text = "Runway: no limit on this key, or no spending in the days measured."
    elif days_left == 0 and remaining <= 0:
        text = "Runway: <b>the limit is used up</b>."
    else:
        lasts = (f"about <b>{days_left} days</b> (until about {empty_on:%d %b %Y})" if empty_on
                 else "<b>more than 10 years</b>")
        text = (f"Runway: at <b>{format_money(avg)}/day</b> ({avg_source}) your {format_money(remaining)} lasts {lasts}.")
        if batch_end:
            verdict = "enough for the course ✓" if empty_on is None or empty_on >= batch_end else "runs out BEFORE the course ends"
            text += f" Course ends {batch_end:%d %b %Y}: <b>{verdict}</b>."
    text += f" Turns amber at {api.AMBER_AT:.0%} used, red at {api.RED_AT:.0%}."
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


main()
