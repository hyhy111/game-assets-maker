"""Render README charts from GitHub stargazer dates, one UTC date per line."""

import math
import sys
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

MEDIA = Path(__file__).resolve().parents[1] / ".github" / "media"


def render(days: list[date], today: date, *, dark: bool) -> str:
    if not days or max(days) > today:
        raise ValueError("Expected a non-empty list of past or current UTC dates")
    counts = Counter(days)
    start = min(days)
    span = (today - start).days
    total = len(days)
    recent = sum(count for day, count in counts.items() if (today - day).days < 7)
    peak = max(counts.values())
    peak_day = min(day for day, count in counts.items() if count == peak)

    if dark:
        bg, border, ink, muted = "#10151d", "#303946", "#f4f7fa", "#a6b4c6"
        gold, accent, bar, highlight = "#ffba52", "#ffd084", "#9883ee", "#c2b4ff"
    else:
        bg, border, ink, muted = "#ffffff", "#dce2ea", "#182230", "#536277"
        gold, accent, bar, highlight = "#d97706", "#984607", "#8068cc", "#6041ba"

    left, right, top, bottom = 78, 840, 137, 307
    unit = 10 ** max(0, math.floor(math.log10(total / 5)))
    step = next(n * unit for n in (1, 2, 5, 10) if n * unit * 5 >= total)
    ticks = math.ceil(total / step)

    def x(day: date) -> float:
        return right - (today - day).days * (right - left) / max(1, span)

    def y(value: int) -> float:
        return bottom - value * (bottom - top) / (ticks * step)

    pill = 52 + len(f"{total:,}") * 26
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="464" viewBox="0 0 960 464"'
        ' role="img" aria-labelledby="title desc" font-family="Segoe UI, Helvetica, Arial, sans-serif">',
        '<title id="title">Star history of hyhy111/game-assets-maker</title>',
        f'<desc id="desc">{total} stars, {recent} in the last 7 days. Peak day: {peak_day} with {peak} stars.</desc>',
        '<defs><linearGradient id="area" x2="0" y2="1">',
        f'<stop stop-color="{gold}" stop-opacity=".26"/><stop offset="1" stop-color="{gold}" stop-opacity=".02"/>',
        "</linearGradient></defs>",
        f'<rect x=".5" y=".5" width="959" height="463" rx="18" fill="{bg}" stroke="{border}"/>',
        f'<path fill="{gold}" d="M42 18l3.4 7 7.6 1.1-5.5 5.4 1.3 7.5-6.8-3.6-6.8 3.6 1.3-7.5-5.5-5.4 7.6-1.1Z"/>',
        f'<g fill="{muted}" font-size="15">',
        '<text x="64" y="35" font-size="14" font-weight="700" letter-spacing="2">GITHUB STARS</text>',
        f'<text x="30" y="88" font-size="46" font-weight="700" fill="{ink}">{total:,}</text>',
        f'<rect x="{pill}" y="56" width="160" height="32" rx="16" fill="{gold}" fill-opacity=".15"/>',
        f'<text x="{pill + 80}" y="77" text-anchor="middle" fill="{accent}" font-weight="600">'
        f"+{recent:,} in 7 days</text>",
        f'<text x="928" y="45" text-anchor="end" font-size="19" font-weight="600" fill="{ink}">'
        "hyhy111/game-assets-maker</text>",
        f'<text x="928" y="76" text-anchor="end">{start} — {today} · UTC</text>',
        f'<path d="M1 107H959 M{left} 383H{right}" stroke="{border}"/>',
    ]
    for i in range(ticks + 1):
        level = y(i * step)
        svg.append(f'<path d="M{left} {level:.1f}H{right}" stroke="{border}" stroke-dasharray="3 5"/>')
        svg.append(f'<text x="62" y="{level + 5:.1f}" text-anchor="end">{i * step:,}</text>')

    # The line stays flat on days without new stars. Bars use their own scale below it.
    points = []
    running = 0
    previous = start
    width = min(18, (right - left) * 0.6 / max(1, span))
    for day, count in sorted(counts.items()):
        if day - previous > timedelta(days=1):
            points.append(f"{x(day - timedelta(days=1)):.1f},{y(running):.1f}")
        running += count
        previous = day
        points.append(f"{x(day):.1f},{y(running):.1f}")
        height = 50 * count / peak
        color = highlight if day == peak_day else bar
        svg.append(
            f'<rect x="{x(day) - width / 2:.2f}" y="{383 - height:.1f}" width="{width:.2f}" '
            f'height="{height:.1f}" rx="1.5" fill="{color}"/>'
        )
    if previous < today:
        points.append(f"{right},{y(total):.1f}")
    line = " ".join(points)
    end = y(total)
    svg += [
        f'<polygon points="{x(start):.1f},{bottom} {line} {right},{bottom}" fill="url(#area)"/>',
        f'<polyline points="{line}" fill="none" stroke="{gold}" stroke-width="3.5" stroke-linejoin="round"/>',
        f'<circle cx="{right}" cy="{end:.1f}" r="12" fill="{gold}" opacity=".18"/>',
        f'<circle cx="{right}" cy="{end:.1f}" r="5.5" fill="{bg}" stroke="{gold}" stroke-width="3"/>',
        f'<text x="862" y="{end + 6:.1f}" fill="{accent}" font-size="19" font-weight="700">{total:,}</text>',
        f'<text x="62" y="338" text-anchor="end" fill="{highlight}">+{peak:,}</text>',
    ]
    intervals = min(6, span)
    for index in range(intervals + 1):
        day = start + timedelta(days=round(index * span / max(1, intervals)))
        label = day.strftime("%m/%d" if span < 365 else "%Y-%m")
        svg.append(f'<text x="{x(day):.1f}" y="407" text-anchor="middle">{label}</text>')

    svg += [
        f'<path d="M32 438h24" stroke="{gold}" stroke-width="4" stroke-linecap="round"/>',
        '<text x="67" y="443">Total stars</text>',
        f'<path d="M181 445v-8m7 8v-15m7 15v-11" stroke="{bar}" stroke-width="4"/>',
        '<text x="207" y="443">Daily stars</text>',
        f'<text x="928" y="443" text-anchor="end">Peak day · {peak_day}   '
        f'<tspan fill="{highlight}" font-weight="700">+{peak:,}</tspan></text>',
        "</g></svg>",
    ]
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    days = [date.fromisoformat(line.strip()) for line in sys.stdin if line.strip()]
    today = datetime.now(UTC).date()
    for dark in (False, True):
        target = MEDIA / ("star-history-dark.svg" if dark else "star-history.svg")
        target.write_text(render(days, today, dark=dark), encoding="utf-8", newline="\n")
