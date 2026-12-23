"""How far does the July-style reading move when no price changed?

    python scripts/normal_swing.py --raw raw/ --boroughs raw/boroughs.geojson

Compares the three weeks before and after ordinary winter dates in 2025-26 with the same dates a year
earlier. Needs the November to March files for both winters. Writes data/normal_swing.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from prepare_trips import counts, group_trips, load, shifted

from forecast.model import average_change, by_group

# Three-week windows that stay clear of the January price rises.
RANGES = (("2025-11-22", "2025-12-14"), ("2026-01-27", "2026-03-10"))
DAYS = 21


def change(c, day: str) -> float:
    before = by_group(counts(c, shifted(day, -DAYS), day))
    return average_change(before, by_group(counts(c, day, shifted(day, DAYS))))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--boroughs", type=Path, required=True)
    a = ap.parse_args()
    con = duckdb.connect()
    load(con, a.raw, a.boroughs)
    group_trips(con)
    dates = {}
    for start, end in RANGES:
        day = start
        while day <= end:
            year_before = (dt.date.fromisoformat(day).replace(year=int(day[:4]) - 1)).isoformat()
            dates[day] = round(change(con, day) - change(con, year_before), 5)
            day = shifted(day, 1)
    typical = math.sqrt(math.fsum(v * v for v in dates.values()) / len(dates))
    out = {"typical_swing": round(typical, 5), "dates": dates}
    (ROOT / "data/normal_swing.json").write_text(json.dumps(out, indent=1) + "\n")
    print("typical swing", round(typical, 4), "over", len(dates), "dates")
