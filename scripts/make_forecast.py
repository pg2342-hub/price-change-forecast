"""Set the strength on July 2024, then write the January 2027 forecast to results/forecast.json.

python scripts/make_forecast.py           # write the forecast
python scripts/make_forecast.py --check   # rebuild it and fail if anything differs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecast import model as m
from forecast.ask import OTHERS
from forecast.prices import SCHEDULES, fee

FILE = ROOT / "results/forecast.json"
INPUTS = ("data/trips.json", "data/observed.json", "data/normal_swing.json", "results/answers.json")
DRAWS = 200


def normal_january(observed: dict) -> dict:
    """How the two measures move from Jan 5-18 to Jan 19-Feb 28 in a year with no change on Jan 19."""
    out = {}
    for y, w in observed["january"].items():
        a, b = m.by_group(w["before"]), m.by_group(w["after"])
        out[y] = {
            "long_share": m.real_long_share(w["after"]) - m.real_long_share(w["before"]),
            "gap": m.average_change(a, b, m.LONG) - m.average_change(a, b, (0,)),
        }
    out["average"] = {
        k: math.fsum(out[y][k] for y in observed["january"]) / len(observed["january"])
        for k in ("long_share", "gap")
    }
    return out


def result(winter: m.Market, real: dict, strength: float) -> dict:
    before, after = winter.run(winter.base, strength), winter.run(SCHEDULES["2027"], strength)
    long_before = {k: math.fsum(before[g][k] for g in m.LONG) for k in ("ebike", *OTHERS)}
    long_after = {k: math.fsum(after[g][k] for g in m.LONG) for k in ("ebike", *OTHERS)}
    return {
        "strength": strength,
        "long_share_before": m.long_share(before, real),
        "long_share_after": m.long_share(after, real),
        "long_share_change": m.long_share(after, real) - m.long_share(before, real),
        "gap_change": m.average_change(before, after, m.LONG) - m.average_change(before, after, (0,)),
        "long_ebike_trips_change": long_after["ebike"] / long_before["ebike"] - 1,
        "fees_change": math.fsum(after[g]["fees"] for g in after)
        / math.fsum(before[g]["fees"] for g in before)
        - 1,
        "moved_from": {k: long_before[k] - long_after[k] for k in OTHERS},
        "by_group": {
            str(g): {
                "ebike_share_before": before[g]["ebike"] / (before[g]["ebike"] + before[g]["classic"]),
                "ebike_share_after": after[g]["ebike"] / (after[g]["ebike"] + after[g]["classic"]),
                "ebike_trips_change": after[g]["ebike"] / before[g]["ebike"] - 1,
            }
            for g in before
        },
    }


def elasticity_line(winter: m.Market, real: dict, july: float, new_riders: bool) -> dict:
    """The rule of thumb: the July response per 1% of price, applied to every trip's price cut.

    July 2024 shows e-bike rides per classic ride, not where a rider would otherwise go. So there are two
    versions: every extra e-bike ride replaces a classic ride, or every one is new to the bike share.
    """
    e = july / math.log(SCHEDULES["july_2024"].rate / SCHEDULES["early_2024"].rate)
    base, new = SCHEDULES["2026"], SCHEDULES["2027"]
    before, after = {}, {}
    for g, r in real.items():
        mine = [c for c in winter.riders if c.group == g]
        share = r["ebike"] / (r["ebike"] + r["classic"])
        moved = []
        for c in mine:
            cut = math.log(fee(c.minutes, c.crosses, new) / fee(c.minutes, c.crosses, base))
            moved.append(m.sigmoid(m.logit(share) + e * cut))
        total = r["ebike"] + r["classic"]
        now = math.fsum(moved) / len(moved)
        before[g] = {"ebike": r["ebike"], "classic": r["classic"]}
        after[g] = {"ebike": total * now, "classic": total * (1 - now)}
        if new_riders:
            grow = r["classic"] / after[g]["classic"]
            after[g] = {k: v * grow for k, v in after[g].items()}
    return {
        "elasticity": e,
        "long_share_change": m.long_share(after, real) - m.long_share(before, real),
        "gap_change": m.average_change(before, after, m.LONG) - m.average_change(before, after, (0,)),
    }


def tidy(x):
    if isinstance(x, float):
        return round(x, 5)
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [tidy(v) for v in x]
    return x


def build() -> dict:
    riders = json.loads((ROOT / "data/trips.json").read_text())
    observed = json.loads((ROOT / "data/observed.json").read_text())
    saved = json.loads((ROOT / "results/answers.json").read_text())
    # How far the July reading moves on ordinary dates, when no price changed.
    margin = json.loads((ROOT / "data/normal_swing.json").read_text())["typical_swing"]
    real_s, real_w = observed["windows"]["summer"], observed["windows"]["winter"]
    s = m.choices(riders, saved["riders"], "summer")
    w = m.choices(riders, saved["riders"], "winter")
    july = m.july_change(observed)
    summer = m.Market(s, real_s, SCHEDULES["early_2024"])
    winter = m.Market(w, real_w, SCHEDULES["2026"])
    real = m.by_group(real_w)
    raw = m.average_change(summer.run(summer.base, 1), summer.run(SCHEDULES["july_2024"], 1))
    strength = m.set_strength(summer, july["net"])
    weak = m.set_strength(summer, july["net"] + margin)
    strong = m.set_strength(summer, july["net"] - margin)
    # How much the answer depends on which riders were drawn.
    rng = random.Random(20270119)
    names = sorted({c.rider for c in w})
    mine = {n: [c for c in w if c.rider == n] for n in names}
    draws = []
    for _ in range(DRAWS):
        crowd = [c for n in rng.choices(names, k=len(names)) for c in mine[n]]
        r = result(m.Market(crowd, real_w, SCHEDULES["2026"]), real, strength)
        draws.append((r["long_share_change"], r["gap_change"]))
    spread = [sorted(d[i] for d in draws) for i in (0, 1)]
    edge = DRAWS // 20
    out = {
        "price_change": "2027-01-19",
        "primary_measure": "gap_change",
        "scored_on": "2027-01-19 to 2027-02-28, against 2027-01-05 to 2027-01-18",
        "model": saved["model"],
        "riders": {"summer": len({c.rider for c in s}), "winter": len(names)},
        "cost_usd": saved["cost_usd"],
        "inputs_sha256": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in INPUTS},
        "july_2024": {"real": july, "riders_untuned": raw, "margin": margin},
        "normal_january": normal_january(observed),
        "forecast": result(winter, real, strength),
        "low": result(winter, real, weak),
        "high": result(winter, real, strong),
        "untuned": result(winter, real, 1.0),
        "shift": {str(g): winter.shift[g] for g in winter.shift},
        "rider_draw_90": {
            "long_share_change": [spread[0][edge], spread[0][-edge - 1]],
            "gap_change": [spread[1][edge], spread[1][-edge - 1]],
        },
        "rules_of_thumb": {
            "no_change": {"long_share_change": 0.0, "gap_change": 0.0},
            "same_response_from_classic": elasticity_line(winter, real, july["net"], False),
            "same_response_new_riders": elasticity_line(winter, real, july["net"], True),
        },
    }
    return tidy(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    text = json.dumps(build(), indent=1) + "\n"
    if ap.parse_args().check:
        sys.exit(0 if FILE.read_text() == text else "results/forecast.json does not match its inputs")
    FILE.write_text(text)
    print(text)
