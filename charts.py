"""Interface helpers: draw the gauge, the bars and the progress.

Pure functions: numbers in, SVG or HTML text out. No API calls, no
Streamlit.
"""

import math
from datetime import timedelta

# Every colour of the page lives here. Text stays neutral; colour marks
# what a number is.
THEME = {
    "bg": "#0F1117",
    "card": "#181A20",
    "border": "#2A2E3A",
    "track": "#2A2E3A",
    "text": "#E8EAF0",
    "muted": "#9AA1B2",
    "total": "#9887EF",  # violet
    "day": "#338CED",  # blue: the Today card and the daily bars
    "week": "#E24D8B",  # magenta
    "month": "#E76624",  # orange
    "time": "#9AA1B2",  # grey: course time is not money
}
# Reserved for "how much of the limit is used", so a warning never looks
# like decoration.
COLORS = {"ok": "#00A888", "amber": "#FBB315", "red": "#EB6263"}
TRACK = THEME["track"]
MUTED = THEME["muted"]
FG = THEME["text"]
FONT = "'JetBrains Mono','DejaVu Sans Mono',monospace"
TOP_ROOM = 18  # px above the bars


def format_money(amount):
    """Turn a $ amount into display text.

    Examples: 0.0027 -> "$0.0027", 6.4 -> "$6.40".
    In: a number, or None (OpenRouter may leave a field empty; shown as
    $0.00).
    Out: text with 2 decimals, or 4 decimals for amounts under one cent.
    Does NOT change the stored value: the CSV log keeps full precision.
    """
    amount = amount or 0
    if amount < 0:  # over the limit: "-$0.50", not "$-0.50"
        return "-" + format_money(-amount)
    # One LLM call often costs less than a cent; 2 decimals would hide
    # it as $0.00.
    if 0 < amount < 0.0001:
        return "&lt;$0.0001"  # "&lt;" is how HTML and SVG write "<"
    if 0 < amount < 0.01:
        return f"${amount:.4f}"
    return f"${amount:,.2f}"


def format_duration(duration):
    """Turn a timedelta into text such as "0:05:12" (no fractions)."""
    return str(timedelta(seconds=int(duration.total_seconds())))


def gauge_svg(used_share, limit, level):
    """Half-circle gauge: how much of the limit is used."""
    r = 80
    arc = math.pi * r
    share = min(max(used_share, 0.0), 1.0)
    color = COLORS[level]
    return f"""<svg width="220" height="130" viewBox="0 0 220 130">
<path d="M30 110 A80 80 0 0 1 190 110" fill="none" stroke="{TRACK}"
 stroke-width="18" stroke-linecap="round"/>
<path d="M30 110 A80 80 0 0 1 190 110" fill="none" stroke="{color}"
 stroke-width="18" stroke-linecap="round"
 stroke-dasharray="{arc * share:.1f} {arc:.1f}"/>
<text x="110" y="92" text-anchor="middle" font-size="30"
 font-weight="700" fill="{FG}" font-family="{FONT}">{share * 100:.0f}%</text>
<text x="110" y="116" text-anchor="middle" font-size="12"
 fill="{MUTED}" font-family="{FONT}">of ${limit:,.2f} used</text>
</svg>"""


def progress_html(label, value, share, color):
    """One labelled bar, like "Course time ... 9 of 94 days (9.6%)".

    In: two texts, the filled share (0..1, larger values fill the bar)
    and a colour.
    Out: HTML text. Does NOT escape the texts: pass only our own words
    and numbers.
    """
    width = min(max(share, 0.0), 1.0) * 100
    return (
        '<div style="display:flex; justify-content:space-between; '
        'font-size:13px; margin-top:8px">'
        f'<span style="color:{MUTED}">{label}</span>'
        f"<span>{value} ({share:.1%})</span></div>"
        f'<div style="background:{TRACK}; border-radius:4px; height:8px; '
        'margin-top:4px">'
        f'<div style="background:{color}; border-radius:4px; height:8px; '
        f'width:{width:.1f}%"></div></div>'
    )


def bars_svg(per_day, avg, width=760, height=150):
    """Draw one bar per day and a dashed average line.

    A pale bar is estimated, a grey tick means no data.
    """
    values = [d.amount for d in per_day if d.amount is not None]
    # Never 0, and small enough to show sub-cent days
    top = max(values + [avg, 0.0001])
    n = len(per_day)
    slot = width / n
    bar_w = slot * 0.62
    # The average line can sit at the very top (y=0), so leave room
    # above it for its label.
    parts = [
        f'<svg width="100%" viewBox="0 {-TOP_ROOM} {width} '
        f'{TOP_ROOM + height + 24}">'
    ]
    for i, (day, value, estimated) in enumerate(per_day):
        x = i * slot + (slot - bar_w) / 2
        if value is None:
            parts.append(
                f'<rect x="{x:.1f}" y="{height - 2}" width="{bar_w:.1f}" '
                f'height="2" fill="{TRACK}"/>'
            )
        else:
            h = max(value / top * height, 1)
            opacity = 0.35 if estimated else 1 if i == n - 1 else 0.75
            hint = " (estimated)" if estimated else ""
            parts.append(
                f'<rect x="{x:.1f}" y="{height - h:.1f}" width="{bar_w:.1f}" '
                f'height="{h:.1f}" rx="2"'
                f' fill="{THEME["day"]}" opacity="{opacity}">'
                f"<title>{day:%d %b}: {format_money(value)}{hint}</title>"
                "</rect>"
            )
        if i % 2 == 1 or n <= 7:
            parts.append(
                f'<text x="{x + bar_w / 2:.1f}" y="{height + 16}" '
                'font-size="10" text-anchor="middle"'
                f' fill="{MUTED}" font-family="{FONT}">{day:%d %b}</text>'
            )
    if avg > 0:
        y = height - avg / top * height
        parts.append(
            f'<line x1="0" x2="{width}" y1="{y:.1f}" y2="{y:.1f}" '
            f'stroke="{FG}" stroke-dasharray="5 4"/>'
        )
        parts.append(
            f'<text x="4" y="{y - 5:.1f}" font-size="11" fill="{FG}" '
            f'font-family="{FONT}">avg {format_money(avg)}/day</text>'
        )
    parts.append("</svg>")
    return "".join(parts)
