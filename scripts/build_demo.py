"""Build docs/index.html from the forecast and the riders' answers.

python scripts/build_demo.py           # write the page
python scripts/build_demo.py --check   # fail if the committed page is out of date
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from demo_chrome import chrome

from forecast.ask import FEE_KEYS, FEES, OTHERS
from forecast.people import make_person
from forecast.prices import SCHEDULES

PAGE = ROOT / "docs/index.html"


def load(path: str):
    return json.loads((ROOT / path).read_text())


def clean(text: str) -> str:
    return text.replace("\u2014", ", ").replace("\u2013", " to ").strip()


def about(p: dict) -> str:
    return f"Age {p['age']}, lives in {p['home']}, earns {p['income']}. Rides mostly for {p['main_use']}."


def trip(t: dict) -> str:
    a, b = (x.replace("Bronx", "the Bronx") for x in (t["from"], t["to"]))
    where = f"{a} to {b}" if a != b else f"Within {a}"
    where = where[0].upper() + where[1:]
    clock = f"{(t['hour'] % 12) or 12} {'AM' if t['hour'] < 12 else 'PM'}"
    return f"{where}, {t['minutes']:.0f} minutes, {'weekend' if t['weekend'] else 'weekday'} at {clock}."


def schedule(name: str) -> dict:
    s = SCHEDULES[name]
    return {"rate": s.rate, "cap": s.cap, "all": s.cap_everywhere}


def page_data() -> dict:
    f, answers = load("results/forecast.json"), load("results/answers.json")["riders"]
    real = load("data/observed.json")["windows"]["winter"]
    people, riders = [], []
    for n, r in enumerate(load("data/trips.json")):
        if r["season"] != "winter":
            continue
        people.append(about(make_person(n)))
        mine = []
        for i, t in enumerate(r["trips"], 1):
            a = answers[r["id"]][f"trip_{i}"]
            rest = [max(a["otherwise"][k], 2 if k == "classic" else 0) for k in OTHERS]
            mine.append(
                {
                    "g": t["group"],
                    "m": t["minutes"],
                    "x": t["crosses"],
                    "d": [a["ebike_days"][k] for k in FEE_KEYS],
                    "o": [round(x / sum(rest), 4) for x in rest],
                    "u": round(random.Random(f"{r['id']}-{i}").random(), 4),
                    "why": clean(a["why"]),
                    "t": trip(t),
                }
            )
        riders.append(mine)
    return {
        "fees": FEES,
        "base": schedule("2026"),
        "next": schedule("2027"),
        "strength": f["forecast"]["strength"],
        "shift": [f["shift"][str(r["group"])] for r in real],
        "real": [r["ebike"] + r["classic"] for r in real],
        "people": people,
        "riders": riders,
    }


def percent(x: float) -> str:
    return f"{x * 100:.0f}%"


def rise(x: float) -> str:
    v = round((math.exp(x) - 1) * 100)
    return f"{v:+d}%".replace("-", "\u2212")


def chart(f: dict, wide: bool) -> str:
    """The deciding measure: every guess, and how far ordinary Januaries stray, on one scale."""
    normal, key = f["normal_january"], "gap_change"
    thumb = f["rules_of_thumb"]["same_response_from_classic"][key]
    guess, low, high = (f[k][key] for k in ("forecast", "low", "high"))
    w, left, right, step = (720, 212, 24, 52) if wide else (340, 14, 22, 62)
    top, lo, hi = 62, -0.15, 0.65

    def x(v: float) -> float:
        """Place a change in log terms on a percent scale."""
        return round(left + (math.exp(v) - 1 - lo) / (hi - lo) * (w - left - right), 1)

    rows = ["Nothing changes", "Rule of thumb", "Simulated riders", "What happened"]
    h = top + step * len(rows) + 26
    p = [
        (
            f'<svg class="{"wide" if wide else "narrow"}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="Forecast rise of {rise(guess)}, range {rise(low)} to {rise(high)}">'
        )
    ]
    title = ["E-bike rides per classic ride on trips over 13.5 minutes, change against trips under 7"]
    if not wide:
        title = ["E-bike rides per classic ride, trips over", "13.5 minutes against trips under 7"]
    p += [f'<text x="{0 if wide else left}" y="{16 + 18 * i}">{t}</text>' for i, t in enumerate(title)]
    bottom = top + step * len(rows)
    for tick in (0, 20, 40, 60):
        at = x(math.log(1 + tick / 100))
        p.append(
            f'<line x1="{at}" x2="{at}" y1="{top - 6}" y2="{bottom}" stroke="var(--rule)"/>'
            f'<text class="m" x="{at}" y="{bottom + 18}" text-anchor="middle">{f"+{tick}%" if tick else 0}</text>'
        )
    for i, name in enumerate(rows):
        y = top + step * i + (step / 2 if wide else step / 2 + 10)
        p.append(
            f'<text x="0" y="{y + 5}">{name}</text>'
            if wide
            else f'<text x="{left}" y="{y - 16}">{name}</text>'
        )
        if i == 0:
            for yr in ("2024", "2025", "2026"):
                p.append(
                    f'<circle cx="{x(normal[yr]["gap"] - normal["average"]["gap"])}" cy="{y}" r="6" '
                    f'fill="var(--paper)" stroke="var(--ink)" stroke-width="1.5"><title>{yr}</title></circle>'
                )
            p.append(f'<text class="m" x="{x(0.09)}" y="{y + 5}">2024, 2025, 2026</text>')
        elif i == 1:
            p.append(
                f'<circle cx="{x(thumb)}" cy="{y}" r="6" fill="var(--ink)"/>'
                f'<text class="m" x="{x(thumb) + 14}" y="{y + 5}">{rise(thumb)}</text>'
            )
        elif i == 2:
            p.append(
                f'<rect x="{x(low)}" y="{y - 10}" width="{round(x(high) - x(low), 1)}" height="20" rx="10" '
                f'fill="var(--green-wash)" stroke="var(--green)"/><circle cx="{x(guess)}" cy="{y}" r="7" '
                f'fill="var(--green)"/><text class="big" x="{x(guess)}" y="{y - 16}" text-anchor="middle">'
                f"{rise(guess)}</text>"
            )
        else:
            mid = x(0) + (w - right - x(0)) / 2 + (0 if wide else 30)
            p.append(
                f'<line x1="{x(-0.12)}" x2="{w - right}" y1="{y}" y2="{y}" stroke="var(--ink-2)" '
                f'stroke-dasharray="2 5"/><text class="m" x="{mid:.0f}" y="{y - 8}" '
                f'text-anchor="middle">known around March 2027</text>'
            )
    return "".join(p) + "</svg>"


def july(f: dict) -> str:
    """How far e-bike rides per classic ride fell after the July 2024 rise."""
    bars = [
        ("Riders as first answered", f["july_2024"]["riders_untuned"], "var(--ink)"),
        ("Real members", f["july_2024"]["real"]["net"], "var(--green)"),
    ]
    out = []
    for wide in (True, False):
        w, left = (720, 212) if wide else (340, 14)
        p = [
            (
                f'<svg class="{"wide" if wide else "narrow"}" viewBox="0 0 {w} {130 if wide else 160}" role="img" '
                'aria-label="Fall in e-bike rides per classic ride after July 10, 2024">'
                f'<text x="{0 if wide else left}" y="16">Fall in e-bike rides per classic ride, July 2024</text>'
            )
        ]
        for i, (name, v, color) in enumerate(bars):
            drop = 1 - math.exp(v)
            width = round(drop / 0.18 * (w - left - 60), 1)
            y = 38 + i * 46 if wide else 50 + i * 56
            p.append(
                f'<text x="0" y="{y + 19}">{name}</text>'
                if wide
                else f'<text x="{left}" y="{y - 6}">{name}</text>'
            )
            p.append(
                f'<rect x="{left}" y="{y}" width="{width}" height="28" rx="6" fill="{color}"/>'
                f'<text class="big" x="{left + width + 10}" y="{y + 21}">{percent(drop)}</text>'
            )
        out.append("".join(p) + "</svg>")
    return "".join(out)


def lock_note() -> str:
    path = ROOT / "results/LOCK.json"
    if not path.exists():
        return '<p class="lock">Draft. The forecast is not locked yet.</p>'
    lock = json.loads(path.read_text())
    return (
        f'<p class="lock">Locked {lock["date"]}, before the change. '
        f'<a href="{lock["release"]}">Release on GitHub</a>. '
        f"SHA-256 of the forecast: {lock['sha256']['results/forecast.json']}</p>"
    )


def build() -> str:
    f = load("results/forecast.json")
    fc, low, high = f["forecast"], f["low"], f["high"]
    moved = fc["moved_from"]
    total = sum(moved.values())
    fill = {
        "__CHART__": chart(f, True) + chart(f, False),
        "__JULY__": july(f),
        "__LONG__": percent(fc["long_ebike_trips_change"]),
        "__LONG_LO__": percent(low["long_ebike_trips_change"]),
        "__LONG_HI__": percent(high["long_ebike_trips_change"]),
        "__FROM_TRANSIT__": f"{100 * moved['transit'] / total:.0f}",
        "__FROM_CLASSIC__": f"{100 * moved['classic'] / total:.0f}",
        "__GAP__": percent(math.exp(fc["gap_change"]) - 1),
        "__GAP_LO__": percent(math.exp(low["gap_change"]) - 1),
        "__GAP_HI__": percent(math.exp(high["gap_change"]) - 1),
        "__THUMB__": percent(math.exp(f["rules_of_thumb"]["same_response_from_classic"]["gap_change"]) - 1),
        "__STRENGTH__": f"{fc['strength']:.2f}",
        "__SWING__": f"{(math.exp(f['july_2024']['margin']) - 1) * 100:.0f}%",
        "__COST__": f"${f['cost_usd']:.2f}",
        "__LOCK__": lock_note(),
        "__ENGINE__": (ROOT / "scripts/engine.js").read_text(),
        "__DATA__": json.dumps(page_data(), separators=(",", ":")).replace("<", "\\u003c"),
    }
    page = (ROOT / "scripts/demo_template.html").read_text()
    for k, v in fill.items():
        page = page.replace(k, v)
    return chrome(page, "price-change-forecast")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    text = build()
    if ap.parse_args().check:
        sys.exit(0 if PAGE.read_text() == text else "docs/index.html is out of date")
    PAGE.write_text(text)
    print("wrote docs/index.html,", len(text) // 1000, "KB")
