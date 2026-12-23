"""Score the locked forecast once the January and February 2027 trip files are public.

    python scripts/score.py --raw raw/ --boroughs raw/boroughs.geojson

raw/ holds exactly these unzipped months: December 2025, January and February 2026, and January and
February 2027. Writes results/score.json. The forecast file is read, never changed.
--year 2026 rehearses on a year with no January 19 change, leaving 2026 out of the usual January.

The rules, fixed before the price change:
- "gap" decides the winner: e-bike rides per classic ride on trips over 13.5 minutes, against trips under
  7 minutes. "long_share" is reported beside it and decides nothing.
- The winner is the smallest miss. Two guesses within 0.02 of each other share the win.
- No score if the cap starts on another date or at another price, if the per-minute rate also changes that
  day, or if the files miss more than seven days of either window. Storm days stay in.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from prepare_trips import counts, group_trips, load

from forecast.model import LONG, average_change, by_group, real_long_share

MEASURES = {"gap": "gap_change", "long_share": "long_share_change"}
TIE = 0.02


def usual(forecast: dict, name: str, leave_out: str | None = None) -> float:
    years = [y for y in forecast["normal_january"] if y not in ("average", leave_out)]
    return sum(forecast["normal_january"][y][name] for y in years) / len(years)


def score(forecast: dict, before: list[dict], after: list[dict], leave_out: str | None = None) -> dict:
    a, b = by_group(before), by_group(after)
    moved = {
        "long_share": real_long_share(after) - real_long_share(before),
        "gap": average_change(a, b, LONG) - average_change(a, b, (0,)),
    }
    out = {}
    for name, key in MEASURES.items():
        real = moved[name] - usual(forecast, name, leave_out)
        guesses = {
            "forecast": forecast["forecast"][key],
            **{k: v[key] for k, v in forecast["rules_of_thumb"].items()},
        }
        miss = {k: round(abs(v - real), 5) for k, v in guesses.items()}
        out[name] = {
            "real_change_less_normal": round(real, 5),
            "forecast": guesses["forecast"],
            "range": [forecast["low"][key], forecast["high"][key]],
            "inside_range": forecast["low"][key] <= real <= forecast["high"][key],
            "miss": miss,
            "closest": sorted(k for k, v in miss.items() if v - min(miss.values()) <= TIE),
            "decides_the_winner": key == forecast["primary_measure"],
        }
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--boroughs", type=Path, required=True)
    ap.add_argument("--year", type=int, default=2027)
    a = ap.parse_args()
    con = duckdb.connect()
    load(con, a.raw, a.boroughs)
    group_trips(con)
    y = a.year
    result = score(
        json.loads((ROOT / "results/forecast.json").read_text()),
        counts(con, f"{y}-01-05", f"{y}-01-19"),
        counts(con, f"{y}-01-19", f"{y}-03-01"),
        leave_out=str(y),
    )
    text = json.dumps(result, indent=1) + "\n"
    if y == 2027:
        (ROOT / "results/score.json").write_text(text)
    print(text)
