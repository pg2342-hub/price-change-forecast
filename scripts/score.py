"""Score the locked forecast once the January and February 2027 trip files are public.

    python scripts/score.py --raw raw/ --boroughs raw/boroughs.geojson

raw/ holds the unzipped files for December 2025 to February 2026 and January to February 2027.
Writes results/score.json. The forecast file is read, never changed.
--year 2026 runs the same steps on a year with no January 19 change, as a rehearsal.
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

MEASURES = {"long_share": "long_share_change", "gap": "gap_change"}


def score(forecast: dict, before: list[dict], after: list[dict]) -> dict:
    a, b = by_group(before), by_group(after)
    moved = {
        "long_share": real_long_share(after) - real_long_share(before),
        "gap": average_change(a, b, LONG) - average_change(a, b, (0,)),
    }
    out = {}
    for name, key in MEASURES.items():
        real = moved[name] - forecast["normal_january"]["average"][name]
        guesses = {
            "forecast": forecast["forecast"][key],
            "no_change": 0.0,
            "same_response_per_percent": forecast["rules_of_thumb"]["same_response_per_percent"][key],
        }
        miss = {k: round(abs(v - real), 5) for k, v in guesses.items()}
        out[name] = {
            "real_change_less_normal": round(real, 5),
            "forecast": guesses["forecast"],
            "range": [forecast["low"][key], forecast["high"][key]],
            "inside_range": forecast["low"][key] <= real <= forecast["high"][key],
            "miss": miss,
            "closest": min(miss, key=miss.get),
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
    )
    text = json.dumps(result, indent=1) + "\n"
    if y == 2027:
        (ROOT / "results/score.json").write_text(text)
    print(text)
