"""Interface: the Streamlit page.

Run with:  uv run streamlit run app.py
"""

import os
import re
from datetime import datetime, timezone
from html import escape

import requests
import streamlit as st
from dotenv import load_dotenv

import runs
import settings
import usage_api as api
from charts import (
    COLORS,
    THEME,
    bars_svg,
    format_duration,
    format_money,
    gauge_svg,
    progress_html,
)

load_dotenv()
st.set_page_config(
    page_title="OpenRouter usage", page_icon="▮", layout="centered"
)

CSS = """
<style>
.stApp { background:var(--bg); color:var(--text); }
header[data-testid="stHeader"] { background:transparent; }
.block-container { max-width:880px; padding-top:2rem; }
.k { color:var(--total); font-size:11px; letter-spacing:.14em;
  text-transform:uppercase; font-weight:700; }
.h1 { font-size:28px; font-weight:700; margin:2px 0 2px; }
.sub { color:var(--muted); font-size:13px; margin-bottom:14px; }
.card { background:var(--card); border:1px solid var(--border);
  border-radius:8px; padding:14px 16px; margin-bottom:14px; }
.lab { color:var(--muted); font-size:12px; }
.val { font-size:24px; font-weight:700; margin-top:4px; }
.note { background:var(--card); border-left:4px solid var(--level);
  border-radius:8px; padding:12px 16px; font-size:14px; }
.note b { color:var(--level); }
.runs { width:100%; border-collapse:collapse; margin-top:8px; font-size:14px; }
.runs th, .runs td { border:0; border-top:1px solid var(--border);
  padding:6px 8px 6px 0; text-align:left; }
.runs th { color:var(--muted); font-size:12px; font-weight:400; border-top:0; }
.runs .num { text-align:right; }
</style>
"""

LIVE_SECONDS = 60  # how often the open page refreshes itself
# A bit shorter, so each refresh finds the old answer expired
CACHE_SECONDS = 55
RUNS_SHOWN = 10  # older runs stay in data/runs.csv
NO_COST = "no response from log"  # shown for a run without a known cost


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def fetch(api_key):
    """Return (API answer, UTC time of the call).

    Cached, so extra reruns don't call the API.
    """
    # Time first: an answer that arrives just after midnight must not
    # count for the new day.
    asked_at = datetime.now(timezone.utc)
    return api.get_key_info(api_key), asked_at


def card(label, value, color=None):
    """Return the HTML for one number card.

    color draws a stripe on the left edge; the text stays neutral.
    """
    style = f' style="border-left:4px solid {color}"' if color else ""
    return (
        f'<div class="card"{style}><div class="lab">{label}</div>'
        f'<div class="val">{value}</div></div>'
    )


def same_key(run, key):
    """Return True if the open run was started with this API key.

    Runs from before fingerprints existed count as the same key.
    """
    return run["key_id"] in (None, api.key_fingerprint(key))


def write_error(err):
    """Return the message for run files that can't be written.

    Reasons: full disk, or the file is open in another program.
    """
    return (
        "error",
        f"Could not write the run files ({type(err).__name__}). "
        "Check the data folder, then try again.",
    )


def handle_start_click(key):
    """Start a run, before Streamlit redraws the page.

    In: the API key.
    Out: nothing; the result text goes to
    st.session_state["run_message"].
    Does NOT draw anything.
    """
    # The cached total can be 55 s old, which would give a wrong cost:
    # always ask again.
    fetch.clear()
    try:
        info, asked_at = fetch(key)
        usage = info.get("usage")
        if usage is None:  # counting it as $0 would give a wildly wrong cost
            raise ValueError(
                "OpenRouter sent no total. Nothing changed, try again."
            )
        runs.start_run(
            st.session_state.get("run_name", ""),
            usage,
            api.key_fingerprint(key),
            asked_at,
        )
        # Or the next run would get the same name
        st.session_state["run_name"] = ""
        message = None  # the running card says enough
    except requests.RequestException as err:
        # Must come first: requests errors can also be ValueError or
        # OSError, and their text can contain the key.
        message = (
            "error",
            f"Could not read the total ({type(err).__name__}). "
            "Nothing changed, try again.",
        )
    except OSError as err:
        message = write_error(err)
    except ValueError as err:  # our own messages
        message = "error", str(err)
    st.session_state["run_message"] = message


def handle_stop_click():
    """Stop the run, before the redraw. The cost follows in settle.

    Works without a network too: the Stop time is saved in any case.
    """
    # After the computer slept, the cached answer can be hours old. Then
    # settle_run would think that the clock was changed.
    fetch.clear()
    try:
        runs.stop_run(datetime.now(timezone.utc))
        message = None  # the waiting card says enough
    except OSError as err:
        message = write_error(err)
    except ValueError as err:  # our own messages
        message = "error", str(err)
    st.session_state["run_message"] = message


def settle(key, usage, asked_at):
    """Save the cost of a stopped run if it is time for that.

    Called at every refresh, also when OpenRouter gave no answer (usage
    is None), so that the waiting always ends.
    The result text goes to st.session_state["run_message"], an error to
    "settle_error".
    Does NOT draw anything.
    """
    # Only the newest try counts: another tab may have saved the run
    # since the last error.
    st.session_state["settle_error"] = None
    try:
        waiting = runs.open_run()  # read first: settle_run deletes it
    except OSError:
        return  # run_section shows this error
    if waiting is None or waiting["stopped"] is None:
        return
    try:
        run = runs.settle_run(usage, api.key_fingerprint(key), asked_at)
    except OSError as err:
        st.session_state["settle_error"] = write_error(err)
        return
    if run is None:  # still waiting, or another tab was faster
        return
    if run.cost is None:
        # The app can't know the reason for certain, so it doesn't guess
        reason = (
            "no cost could be read in time. Possible reasons: a free model, "
            "a closed page, or OpenRouter was unreachable"
            if same_key(waiting, key)
            else "the API key was changed while the run was waiting"
        )
        message = (
            "error",
            f"{NO_COST.capitalize()}: {reason}. "
            "The run was saved without a cost.",
        )
    else:
        message = (
            "success",
            f"Run finished: {format_money(run.cost)} in "
            f"{format_duration(run.duration)} (h:mm:ss).",
        )
    st.session_state["run_message"] = message


def hide_pasted_key(field):
    """Clean a name field, given its key.

    Streamlit calls this as soon as its text changes.
    """
    st.session_state[field] = runs.hide_secrets(st.session_state[field])


def handle_discard_click(run):
    """Drop `run`, the one shown on the page, before the redraw."""
    try:
        deleted = runs.discard_run(run)
        st.session_state["run_message"] = (
            None
            if deleted
            else ("error", "Nothing was deleted: that run is no longer open.")
        )
    except OSError as err:
        st.session_state["run_message"] = (
            "error",
            f"Could not delete the open run ({type(err).__name__}).",
        )


def run_section(key, usage):
    """Draw Start, a running run with Stop, or a run that is waiting.

    If a running run belongs to another API key, offers to discard it
    instead of Stop.
    usage is None if OpenRouter gave no total. Start is drawn even then,
    or a typed name would be lost; handle_start_click refuses to start.
    """
    try:
        run = runs.open_run()
    except OSError as err:
        st.error(
            f"Could not read the open run ({type(err).__name__}). "
            "The page tries again at the next refresh."
        )
        return
    if run is None:
        field, button = st.columns([3, 1], vertical_alignment="bottom")
        field.text_input(
            "What did this run cost?",
            key="run_name",
            max_chars=runs.MAX_NAME,
            on_change=hide_pasted_key,
            args=("run_name",),
            placeholder="e.g. interview app, 5 questions",
        )
        button.button(
            "▶ start run",
            key="start_run",
            on_click=handle_start_click,
            args=(key,),
        )
    elif run["stopped"]:
        # No Start here: a second run's calls would be added to this one
        label = f"Stopped, cost not saved yet: {escape(run['name'])}"
        st.markdown(
            card(label, "waiting for OpenRouter", THEME["total"]),
            unsafe_allow_html=True,
        )
        if same_key(run, key):
            # No numbers: OpenRouter promises no maximum
            st.caption(
                "It can take a few minutes until OpenRouter has recorded "
                "your calls. The cost then appears here by itself. "
                "Keep this page open."
            )
            st.warning(
                "Don't use this key until the cost is saved. "
                "Other calls would be added to this run."
            )
        else:
            last = int(runs.TOO_LATE.total_seconds() // 60)
            st.warning(
                "This run was started with another API key. Put that key back "
                f"in .env and restart the app within {last} minutes after "
                "Stop, or the run is saved without a cost."
            )
    else:
        # escape: the name is typed text, so a "<" in it must not become
        # HTML
        since = f"{run['started'].astimezone():%H:%M}"
        label = f"Running since {since}: {escape(run['name'])}"
        if same_key(run, key):
            so_far = (
                "cost so far unknown"
                if usage is None
                else f"{format_money(max(usage - run['usage'], 0))} so far"
            )
            st.markdown(
                card(label, so_far, THEME["total"]), unsafe_allow_html=True
            )
            st.button(
                "■ stop run",
                key="stop_run",
                on_click=handle_stop_click,
            )
            st.caption(
                "Press stop when your last answer is complete. "
                "The app then waits for the cost."
            )
        else:
            st.markdown(
                card(label, "started with another API key", THEME["total"]),
                unsafe_allow_html=True,
            )
            st.button(
                "✕ discard run",
                key="discard_run",
                on_click=handle_discard_click,
                args=(run,),
            )
            st.caption(
                "To finish this run, put its key back in .env and restart the "
                "app. Discard deletes it."
            )

    for field in ("run_message", "settle_error"):
        message = st.session_state.get(field)
        if message:
            kind, text = message
            (st.success if kind == "success" else st.error)(text)


def plain(text):
    """Escape Markdown signs, so a name like "*a*" shows as typed."""
    return re.sub(r"([\\`*_{}\[\]()<>#+\-.!$:|~&])", r"\\\1", text)


def handle_select_all(keys, ticked):
    """Tick or untick every run, before the page is redrawn."""
    for key in keys:
        st.session_state[key] = ticked


def handle_ask_delete(asking):
    """Open or close the "are you sure" step."""
    st.session_state["asking_delete"] = asking


def handle_delete(selected):
    """Delete the runs shown in the question and leave a message."""
    st.session_state["asking_delete"] = False
    try:
        count = runs.delete_runs(selected)
        message = "success", f"Deleted {count} run(s)."
    except OSError as err:
        # Full disk, or the file is open in another program
        message = (
            "error",
            f"Could not delete ({type(err).__name__}). "
            "Check the data folder, then try again.",
        )
    st.session_state["run_message"] = message


def handle_rename(run, field, tick):
    """Rename `run` to the text in `field`, then untick it.

    Unticking closes the field.
    """
    try:
        if runs.rename_run(run, st.session_state[field]):
            message = "success", "Run renamed."
        else:
            message = (
                "error",
                "Nothing was renamed: that run is no longer in the list.",
            )
        st.session_state[tick] = False
    except OSError as err:
        # Full disk, or the file is open in another program
        message = (
            "error",
            f"Could not rename ({type(err).__name__}). "
            "Check the data folder, then try again.",
        )
    st.session_state["run_message"] = message


def manage_runs_section(past):
    """Draw the closed "manage runs" part.

    Tick one run to rename it, or any number to delete them.
    In: all finished runs, newest first. Spending data is not affected.
    """
    # One box per run, even if a line is in the file twice: two boxes
    # with the same key crash the page.
    past = list({(run.started, run.finished): run for run in past}.values())
    with st.expander("manage runs"):
        # The key contains the run's times, not its position, so a new
        # run can't move a tick.
        keys = [
            f"pick {run.started.isoformat()} {run.finished.isoformat()}"
            for run in past
        ]
        with st.container(height=260 if len(past) > 6 else "content"):
            # "${:.4f}".format: always 4 decimals, to tell runs apart
            ticks = [
                st.checkbox(
                    f"{run.started.astimezone():%d %b, %H:%M} · "
                    f"{plain(run.name)} · "
                    f"{plain(cost_text(run.cost, '${:.4f}'.format))}",
                    key=key,
                )
                for run, key in zip(past, keys)
            ]
        selected = [run for run, ticked in zip(past, ticks) if ticked]
        if not selected:
            # Otherwise the next tick would jump straight to the
            # question
            st.session_state["asking_delete"] = False

        if len(selected) == 1:
            run, tick = selected[0], keys[past.index(selected[0])]
            field = f"name {tick}"
            if field not in st.session_state:
                # Start with the current name, to fix typos quickly
                st.session_state[field] = run.name
            name, button = st.columns([3, 1], vertical_alignment="bottom")
            name.text_input(
                "New name",
                key=field,
                max_chars=runs.MAX_NAME,
                on_change=hide_pasted_key,
                args=(field,),
            )
            button.button(
                "rename",
                key="rename_run",
                on_click=handle_rename,
                args=(run, field, tick),
            )
        else:
            st.caption("Tick exactly one run to rename it.")
            for key in keys:  # forget text that was typed but not saved
                st.session_state.pop(f"name {key}", None)

        all_ticked = len(selected) == len(past)
        left, right = st.columns(2)
        left.button(
            "select none" if all_ticked else "select all",
            key="select_all",
            on_click=handle_select_all,
            args=(keys, not all_ticked),
        )
        right.button(
            "delete selected",
            key="delete_selected",
            disabled=not selected,
            on_click=handle_ask_delete,
            args=(True,),
        )
        if st.session_state.get("asking_delete"):
            st.warning(
                f"Delete {len(selected)} run(s) for good? Your spending data "
                "stays."
            )
            yes, no = st.columns(2)
            yes.button(
                "yes, delete",
                key="confirm_delete",
                on_click=handle_delete,
                args=(selected,),
            )
            no.button(
                "cancel",
                key="cancel_delete",
                on_click=handle_ask_delete,
                args=(False,),
            )


def cost_text(cost, money=format_money):
    """Return a run's cost as text, or NO_COST if it is unknown.

    In: $ or None; money, the function that formats a known cost.
    format_money alone would show None as $0.00, like a free run.
    """
    return NO_COST if cost is None else money(cost)


def past_runs_section():
    """Draw the newest RUNS_SHOWN finished runs as a table.

    Draws nothing if there are none.
    """
    past, skipped = runs.load_runs()
    if skipped:
        st.warning(f"Skipped {skipped} damaged line(s) in data/runs.csv.")
    if not past:
        return
    # One table row per run. escape: the name is typed text and must not
    # become HTML.
    rows = "".join(
        f"<tr><td>{escape(run.name)}</td>"
        f"<td>{run.started.astimezone():%d %b, %H:%M}</td>"
        f'<td class="num">{format_duration(run.duration)}</td>'
        f'<td class="num">{cost_text(run.cost)}</td></tr>'
        for run in past[:RUNS_SHOWN]
    )
    st.markdown(
        '<div class="card"><div class="lab">Past runs, newest first (last '
        f"{RUNS_SHOWN})</div>"
        '<table class="runs"><tr><th>Run</th><th>Started</th>'
        '<th class="num">Time (h:mm:ss)</th>'
        f'<th class="num">Cost</th></tr>{rows}</table></div>',
        unsafe_allow_html=True,
    )
    manage_runs_section(past)


def topup_flag(info):
    """Draw "top-up needed" when the budget is (nearly) used up."""
    state = api.topup_state(info)
    if state is None:
        return
    text = "Top-up needed now" if state == "now" else "Top-up needed soon"
    left = format_money(info["limit"] * max(1 - api.share_used(info), 0))
    st.markdown(
        f'<div class="note" style="margin-bottom:14px"><b>⚑ {text}</b>: '
        f"{left} of {format_money(info['limit'])} left.</div>",
        unsafe_allow_html=True,
    )


def pace_sentence(used, time_share, phase):
    """Say in one sentence how the money compares with the time."""
    if phase == "before":
        return "The course hasn't started yet."
    if phase == "after":
        return "The course is over."
    if used >= 1:
        return "The budget is used up."
    return {
        "slower": "You are spending more slowly than the course is moving ✓",
        "on pace": "You are spending about as fast as the course is moving.",
        "faster": "You are spending faster than the course is moving.",
    }[api.budget_pace(used, time_share)]


def handle_save_dates():
    """Save the two picked dates, before the page is redrawn."""
    try:
        settings.save_dates(
            st.session_state["course_start"], st.session_state["course_end"]
        )
        message = "success", "Course dates saved."
    except ValueError as err:  # our own messages from settings.py
        message = "error", str(err)
    except OSError as err:
        # Full disk, or the file is open in another program
        message = (
            "error",
            f"Could not save the dates ({type(err).__name__}). "
            "Check the data folder, then try again.",
        )
    st.session_state["dates_message"] = message


def dates_section(dates):
    """Draw the closed "course dates" part: two dates and "save"."""
    with st.expander("course dates"):
        # Another tab may have saved new dates. Without this, the fields
        # here would keep the old ones, and "save" would bring them
        # back.
        if st.session_state.get("dates_in_fields", "nothing yet") != dates:
            st.session_state["dates_in_fields"] = dates
            start, end = dates or (None, None)
            st.session_state["course_start"] = start
            st.session_state["course_end"] = end
        first, last, button = st.columns(
            [2, 2, 1], vertical_alignment="bottom"
        )
        first.date_input(
            "First day", value=None, key="course_start", format="YYYY-MM-DD"
        )
        last.date_input(
            "Last day", value=None, key="course_end", format="YYYY-MM-DD"
        )
        button.button("save", key="save_dates", on_click=handle_save_dates)
        message = st.session_state.get("dates_message")
        if message:
            kind, text = message
            (st.success if kind == "success" else st.error)(text)


def pace_section(info, dates, color):
    """Draw course time and budget as bars, and say which is ahead.

    Without dates it asks for them. Without a fixed limit there is no
    budget to compare, so only the time is shown.
    """
    if dates is None:
        html = (
            '<div style="margin-top:8px; font-size:14px">'
            "Set your course dates to compare spending with time.</div>"
        )
    else:
        # *dates: start and end as two arguments
        passed, total, time_share = api.course_progress(*dates)
        html = progress_html(
            "Course time",
            f"{passed} of {total} days",
            time_share,
            THEME["time"],
        )
        used = api.share_used(info)
        if used is not None and not info.get("limit_reset"):
            limit = info["limit"]
            html += progress_html(
                "Budget used",
                f"{format_money(used * limit)} of {format_money(limit)}",
                used,
                color,
            )
            sentence = pace_sentence(
                used, time_share, api.course_phase(*dates)
            )
            html += (
                '<div style="margin-top:10px; font-size:14px">'
                f"{sentence}</div>"
            )
    st.markdown(
        f'<div class="card"><div class="lab">Budget pace</div>{html}</div>',
        unsafe_allow_html=True,
    )
    dates_section(dates)


def page_style(color):
    """Apply the look of the page. color is that of the limit."""
    # Hand the Python colours to the CSS as variables: "bg" becomes
    # --bg, and so on.
    css_vars = "".join(
        f"--{name}:{value};"
        for name, value in (THEME | {"level": color}).items()
    )
    st.markdown(
        f"<style>.stApp {{{css_vars}}}</style>" + CSS, unsafe_allow_html=True
    )


# A fragment is a part of the page that Streamlit can rerun alone, here
# on a timer.
@st.fragment(run_every=LIVE_SECONDS)
def main():
    """Draw the whole page.

    Reruns every LIVE_SECONDS while the page is open.
    """
    key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    if not key:
        st.error("No OPENROUTER_API_KEY found. Put it in .env next to app.py.")
        st.stop()

    if st.button("↻ refresh"):
        fetch.clear()

    try:
        info, fetched_at = fetch(key)
    except requests.RequestException as err:
        if isinstance(err, requests.HTTPError):
            text = (
                f"OpenRouter said no ({err.response.status_code}). "
                "Check the key in .env."
            )
        else:
            # Only the error type: the full text of some errors contains
            # the API key.
            text = (
                f"Could not reach OpenRouter ({type(err).__name__}). "
                "Check your connection and the key in .env."
            )
        page_style(COLORS["ok"])
        st.error(text)
        # The open run needs no answer: it can still be stopped, and its
        # waiting ends.
        settle(key, None, datetime.now(timezone.utc))
        run_section(key, None)
        st.stop()

    # Not "or 0" as below: a missing total must not look like $0
    settle(key, info.get("usage"), fetched_at)

    # Live refresh would add a row every minute, so save only when
    # something changed. fetched_at (not "now") keeps an answer from
    # just before midnight on its own day.
    key_id = api.key_fingerprint(key)
    snapshots, skipped = api.load_snapshots(key_id)
    if api.should_save(info, snapshots, fetched_at):
        api.save_snapshot(info, key_id, now=fetched_at)
        snapshots, skipped = api.load_snapshots(key_id)
    if skipped:
        st.warning(
            f"Skipped {skipped} damaged or future-dated line(s) in "
            "data/snapshots.csv."
        )

    usage = info.get("usage", 0) or 0
    limit = info.get("limit")
    remaining = info.get("limit_remaining")
    used_share = api.share_used(info)
    level = api.status_level(used_share)
    per_day = api.daily_spend(snapshots)
    avg, avg_source = api.average_per_day(info, per_day)
    days_left, empty_on = api.runway(remaining, avg)
    dates = settings.load_dates()

    color = COLORS[level]
    page_style(color)
    st.markdown(
        '<div class="k">API usage · personal monitor</div>'
        '<div class="h1">$ openrouter-usage --watch</div>'
        # Never show info["label"]: it contains the first and last
        # characters of the API key.
        '<div class="sub">Updated '
        f"{fetched_at.astimezone():%d %b %Y, %H:%M:%S} · live, every "
        f"{LIVE_SECONDS} s</div>",
        unsafe_allow_html=True,
    )

    topup_flag(info)

    # The all-time total comes first: unlike "Today", it never resets at
    # midnight UTC. "/ limit" is left out when the limit resets, because
    # the total never does.
    fixed_limit = limit is not None and not info.get("limit_reset")
    total_text = format_money(usage) + (
        f" / {format_money(limit)}" if fixed_limit else ""
    )
    st.markdown(
        card("Used in total", total_text, THEME["total"]),
        unsafe_allow_html=True,
    )

    left, right = st.columns([1, 2])
    with left:
        if limit is not None:
            gauge = gauge_svg(used_share, limit, level)
            st.markdown(
                f'<div class="card" style="text-align:center">{gauge}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(card("Limit", "none set"), unsafe_allow_html=True)
    with right:
        a, b = st.columns(2)
        rem_text = format_money(remaining) if remaining is not None else "∞"
        a.markdown(card("Remaining", rem_text, color), unsafe_allow_html=True)
        b.markdown(
            card("Today", format_money(info.get("usage_daily")), THEME["day"]),
            unsafe_allow_html=True,
        )
        a.markdown(
            card(
                "This week",
                format_money(info.get("usage_weekly")),
                THEME["week"],
            ),
            unsafe_allow_html=True,
        )
        b.markdown(
            card(
                "This month",
                format_money(info.get("usage_monthly")),
                THEME["month"],
            ),
            unsafe_allow_html=True,
        )

    pace_section(info, dates, color)
    # Not `usage`: there, a missing total is already 0
    run_section(key, info.get("usage"))
    past_runs_section()

    st.markdown(
        '<div class="card"><div class="lab" style="margin-bottom:10px">'
        "Daily spend, last 14 days (from your saved snapshots; "
        "pale = estimated, grey = no data)</div>"
        f"{bars_svg(per_day, avg)}</div>",
        unsafe_allow_html=True,
    )

    if days_left is None:
        text = (
            "Runway: no limit on this key, "
            "or no spending in the days measured."
        )
    elif days_left == 0 and remaining <= 0:
        text = "Runway: <b>the limit is used up</b>."
    else:
        lasts = (
            f"about <b>{days_left} days</b> (until about {empty_on:%d %b %Y})"
            if empty_on
            else "<b>more than 10 years</b>"
        )
        text = (
            f"Runway: at <b>{format_money(avg)}/day</b> ({avg_source}) "
            f"your {format_money(remaining)} lasts {lasts}."
        )
        if dates and api.course_phase(*dates) != "after":
            verdict = (
                "enough for the course ✓"
                if empty_on is None or empty_on >= dates.end
                else "runs out BEFORE the course ends"
            )
            text += f" Course ends {dates.end:%d %b %Y}: <b>{verdict}</b>."
    text += (
        f" Turns amber at {api.AMBER_AT:.0%} used, red at {api.RED_AT:.0%}."
    )
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


main()
