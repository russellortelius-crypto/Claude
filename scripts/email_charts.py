#!/usr/bin/env python3
"""Draw the daily email's charts as PNG files.

The daily scheduled task runs this from a checkout of the repo after it has added any new chart
rows, and attaches the PNGs to the email in the order printed:

    python3 scripts/email_charts.py data /tmp/gulf/charts

The first five charts use the hand-kept chart files (launches, ship_incidents, casualties, uae,
opening_wave). The last three use the outside data that .github/workflows/fetch-data.yml fetches
(brent, hormuz_coverage, fires), the same as the website's Charts page. The script skips an
outside file that is missing, so the email can carry fewer than eight charts.

Prints a JSON list, one object per chart: {"path", "title", "caption"}. The caption is one line
with the chart's latest figure, for use under the chart in the email.

Needs matplotlib (pip install matplotlib). The build and the website do not.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager, ticker  # noqa: E402

WAR_START = "2026-02-28"
LOW_INTAKE = 10000  # the chart dims GDELT days with fewer monitored articles than this, as on the site

C = ["#2f6db5", "#d9822b", "#5a9e6f", "#8a63b8"]
PREWAR, DIM, LAST_YEAR = "#b8bcc2", "#c9d8ec", "#a7abb1"
FG, MUTED = "#222", "#666"


def setup_fonts():
    names = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in ["Calibri", "Carlito"] if f in names), "DejaVu Sans")
    plt.rcParams.update({"font.family": font, "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#9aa0a6", "axes.labelcolor": "#444", "xtick.color": "#555", "ytick.color": "#555"})


def d(s): return datetime.strptime(s, "%Y-%m-%d")
def lab(s): return f"{d(s):%b} {d(s).day}"
def fmt(v): return f"{int(round(v)):,}"
def usd(v): return f"${v:,.2f}"


def load(data_dir, name, key=None, optional=False):
    """Load data/<name>; keep the last row for each value of key (a correction is a later row)."""
    path = os.path.join(data_dir, name)
    if not os.path.exists(path):
        if optional:
            return None
        raise SystemExit(f"missing {path}")
    rows = json.load(open(path, encoding="utf-8"))
    if key is None:
        return rows
    last = {}
    for r in rows:
        last[r[key]] = r
    return list(last.values())


def finish(fig, ax, title, sub, path, grid="y"):
    lines = sub.count("\n") + 1
    ax.set_title(title, loc="left", fontsize=13, color=FG, fontweight="bold", pad=10 + 12 * lines)
    ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom", linespacing=1.4)
    ax.grid(axis=grid, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def columns(rows, series, title, sub, path):
    rows = sorted(rows, key=lambda r: r["date"])
    n, k = len(rows), len(series)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    width = 0.8 / k
    for j, (key, label, ci) in enumerate(series):
        xs = [i - 0.4 + width * (j + 0.5) for i in range(n)]
        vals = [r.get(key) or 0 for r in rows]
        bars = ax.bar(xs, vals, width=width * (0.92 if k > 1 else 0.8), color=C[ci], label=label)
        if k == 1 and n <= 24:
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), fmt(v), ha="center", va="bottom", fontsize=7.5, color=FG)
        elif k > 1:
            ax.text(xs[-1] + width / 2 + 0.05, vals[-1], fmt(vals[-1]), ha="left", va="center", fontsize=8, color=FG)
    step = max(1, -(-n // 12))
    ticks = [i for i in range(n) if (n - 1 - i) % step == 0]
    ax.set_xticks(ticks)
    ax.set_xticklabels([lab(rows[i]["date"]) for i in ticks], rotation=0, fontsize=8)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, p: fmt(v)))
    ax.set_xlim(-0.6, n - 0.4 + (0.6 if k > 1 else 0))
    ax.set_ylim(0, max(max((r.get(s[0]) or 0) for r in rows) for s in series) * 1.12)
    if k > 1:
        ax.legend(frameon=False, fontsize=8, loc="upper left")
    return finish(fig, ax, title, sub, path)


def hbars(rows, keys, title, sub, path):
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(rows) + 1.3))
    labels = [r["country"] for r in rows][::-1]
    left = [0] * len(rows)
    for key, label, ci in keys:
        vals = [(r.get(key) or 0) for r in rows][::-1]
        ax.barh(labels, vals, left=left, color=C[ci], label=label, height=0.65)
        left = [a + b for a, b in zip(left, vals)]
    for y, v in enumerate(left):
        ax.text(v, y, "  " + fmt(v), va="center", fontsize=8.5, color=FG)
    ax.set_xlim(0, max(left) * 1.12)
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda v, p: fmt(v)))
    if len(keys) > 1:
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    return finish(fig, ax, title, sub, path, grid="x")


def daily_bars(rows, values, colors, title, sub, path, yfmt):
    """One thin bar per day, with a tick at the first row of each month."""
    n = len(rows)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    ax.bar(range(n), values, width=0.8, color=colors)
    ticks = [i for i in range(n) if i == 0 or rows[i]["date"][:7] != rows[i - 1]["date"][:7]]
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{d(rows[i]['date']):%b}" for i in ticks], fontsize=8)
    ax.set_xlim(-1, n)
    ax.set_ylim(0, max(values) * 1.1)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, p: yfmt(v)))
    return finish(fig, ax, title, sub, path)


# ---------------------------------------------------------------- outside data (same logic as assets/charts.js)


def chart_brent(rows, path):
    rows = sorted(rows, key=lambda r: r["date"])
    latest = rows[-1]
    prewar = [r for r in rows if r["date"] < WAR_START]
    peak = max(rows, key=lambda r: r["price_usd"])
    figures = f"Latest: {usd(latest['price_usd'])} on {lab(latest['date'])}"
    if prewar:
        figures += f". Last pre-war close: {usd(prewar[-1]['price_usd'])} on {lab(prewar[-1]['date'])}"
    figures += f". High: {usd(peak['price_usd'])} on {lab(peak['date'])}"
    daily_bars(rows, [r["price_usd"] for r in rows],
               [PREWAR if r["date"] < WAR_START else C[1] for r in rows],
               "Brent crude oil price",
               "Europe Brent spot price, US dollars per barrel (EIA). Grey: before the war began Feb 28.\n" + figures,
               path, lambda v: f"${v:,.0f}")
    return "Brent crude oil price (US EIA). " + figures + "."


def chart_hormuz(rows, path):
    rows = sorted((r for r in rows if r.get("all_articles")), key=lambda r: r["date"])
    for r in rows:
        r["share"] = round(r["articles"] / r["all_articles"] * 100000) / 10
    solid = [r for r in rows if r["all_articles"] >= LOW_INTAKE] or rows
    latest, peak = solid[-1], max(solid, key=lambda r: r["share"])
    figures = f"Latest full day: {latest['share']:.1f} on {lab(latest['date'])}. Peak: {peak['share']:.1f} on {lab(peak['date'])}"

    def color(r):
        if r["all_articles"] < LOW_INTAKE:
            return DIM
        return PREWAR if r["date"] < WAR_START else C[0]

    daily_bars(rows, [r["share"] for r in rows], [color(r) for r in rows],
               "News coverage of the Strait of Hormuz",
               "Articles mentioning the strait per 10,000 articles GDELT monitored. "
               f"Pale: GDELT took in under {fmt(LOW_INTAKE)} articles that day.\n" + figures,
               path, lambda v: f"{v:,.0f}")
    return "News coverage of the Strait of Hormuz, per 10,000 articles (GDELT). " + figures + "."


def fire_weeks(rows):
    """Weekly totals from the first day in the file, as on the site. A week's 2025 total is
    kept only when every day in it has a 2025 figure, so the chart compares like with like."""
    rows = sorted(rows, key=lambda r: r["date"])
    start = date.fromisoformat(rows[0]["date"])
    weeks = {}
    for r in rows:
        k = (date.fromisoformat(r["date"]) - start).days // 7
        w = weeks.setdefault(k, {"start": (start + timedelta(days=7 * k)).isoformat(), "days": 0, "now": 0, "prev": 0, "prev_days": 0})
        w["days"] += 1
        w["now"] += r["outside_flares"]
        if r.get("last_year_outside_flares") is not None:
            w["prev"] += r["last_year_outside_flares"]
            w["prev_days"] += 1
    out = [weeks[k] for k in sorted(weeks)]
    for w in out:
        if w["prev_days"] != w["days"]:
            w["prev"] = None
    return out


def chart_fires(rows, path):
    weeks = fire_weeks(rows)
    full = [w for w in weeks if w["days"] == 7]
    last_full = full[-1] if full else weeks[-1]
    war = [w for w in weeks if w["start"] >= WAR_START and w["prev"] is not None]
    war_now, war_prev = sum(w["now"] for w in war), sum(w["prev"] for w in war)
    figures = f"Week of {lab(last_full['start'])}: {fmt(last_full['now'])}"
    if last_full["prev"] is not None:
        figures += f" (2025: {fmt(last_full['prev'])})"
    if war_prev:
        figures += f". Since the war began: {fmt(war_now)} vs {fmt(war_prev)} in the same weeks of 2025"

    n = len(weeks)
    fig, ax = plt.subplots(figsize=(9, 3.8))
    width = 0.42
    ax.bar([i - width / 2 for i in range(n)], [w["now"] for w in weeks], width=width, color=C[1], label="2026")
    ax.bar([i + width / 2 for i in range(n)], [w["prev"] or 0 for w in weeks], width=width, color=LAST_YEAR, label="Same weeks of 2025")
    step = max(1, -(-n // 12))
    ticks = [i for i in range(n) if (n - 1 - i) % step == 0]
    ax.set_xticks(ticks)
    ax.set_xticklabels([lab(weeks[i]["start"]) for i in ticks], fontsize=8)
    ax.set_xlim(-0.7, n - 0.3)
    ax.set_ylim(0, max(max(w["now"], w["prev"] or 0) for w in weeks) * 1.12)
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda v, p: fmt(v)))
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    finish(fig, ax, "Satellite fire detections around the Gulf",
           "Weekly detections away from routine gas flare sites, Kuwait to the Gulf of Oman (NASA FIRMS). "
           "A detection is a heat source, not a confirmed strike.\n" + figures, path)
    return ("Satellite fire detections around the Gulf, weekly, away from routine flare sites (NASA FIRMS). "
            + figures + ". A detection is a heat source, not a confirmed strike.")


# ---------------------------------------------------------------- main


def draw_all(data_dir, out):
    os.makedirs(out, exist_ok=True)
    setup_fonts()
    charts = []

    def add(name, title, caption):
        charts.append({"path": os.path.abspath(os.path.join(out, name)), "title": title, "caption": caption})

    p = lambda name: os.path.join(out, name)  # noqa: E731

    L = load(data_dir, "launches.json", "date")
    last = max(L, key=lambda r: r["date"])
    sub = f"Running total, JINSA count (lower bound). Latest: {fmt(last['launched_since_jul7'])} as of {lab(last['date'])}"
    columns(L, [("launched_since_jul7", "Launched since Jul 7", 0)], "Iranian missiles and drones launched since July 7", sub, p("1_launches.png"))
    add("1_launches.png", "Iranian missiles and drones launched since July 7", sub + ".")

    S = load(data_dir, "ship_incidents.json", "date")
    last = max(S, key=lambda r: r["date"])
    sub = f"IMO running count of confirmed incidents since Feb 28. Latest: {fmt(last['confirmed_incidents'])} as of {lab(last['date'])}"
    columns(S, [("confirmed_incidents", "Confirmed incidents", 0)], "Attacks on ships in the Gulf, Hormuz and Gulf of Oman", sub, p("2_ships.png"))
    add("2_ships.png", "Attacks on ships in the Gulf, Hormuz and Gulf of Oman", sub + ".")

    cas_all = load(data_dir, "casualties.json", "country")
    cas = sorted([r for r in cas_all if r["country"] not in ("Iran", "Lebanon") and r.get("killed") is not None], key=lambda r: -r["killed"])
    ir = next((r for r in cas_all if r["country"] == "Iran"), None)
    lb = next((r for r in cas_all if r["country"] == "Lebanon"), None)
    extra = "; ".join(x for x in [f"Iran {fmt(ir['killed'])}" if ir else "", f"Lebanon {fmt(lb['killed'])}" if lb else ""] if x)
    sub = f"JINSA compiled figures (lower bounds). Not shown: {extra} killed"
    hbars(cas, [("killed", "Killed", 0)], "Deaths outside Iran and Lebanon", sub, p("3_deaths.png"))
    add("3_deaths.png", "Deaths outside Iran and Lebanon", sub + ".")

    sub = "Running totals reported by the UAE Ministry of Defence, Mar 1 to May 10"
    columns(load(data_dir, "uae.json", "date"), [("drones", "Drones", 1), ("ballistic", "Ballistic missiles", 0), ("cruise", "Cruise missiles", 2)],
            "UAE air defense engagements", sub, p("4_uae.png"))
    add("4_uae.png", "UAE air defense engagements", sub + ".")

    ow = sorted(load(data_dir, "opening_wave.json", "country"), key=lambda r: -(r["missiles"] + r["drones"]))
    sub = "Missiles and drones fired at each country, Feb 28 to Mar 18"
    hbars(ow, [("missiles", "Missiles", 0), ("drones", "Drones", 1)], "Opening wave: launches at Gulf states", sub, p("5_opening_wave.png"))
    add("5_opening_wave.png", "Opening wave: launches at Gulf states", sub + ".")

    for file, name, title, fn in [
        ("brent.json", "6_brent.png", "Brent crude oil price", chart_brent),
        ("hormuz_coverage.json", "7_hormuz_coverage.png", "News coverage of the Strait of Hormuz", chart_hormuz),
        ("fires.json", "8_fires.png", "Satellite fire detections around the Gulf", chart_fires),
    ]:
        rows = load(data_dir, file, "date", optional=True)
        if rows:
            add(name, title, fn(rows, p(name)))
    return charts


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(draw_all(argv[1], argv[2]), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
