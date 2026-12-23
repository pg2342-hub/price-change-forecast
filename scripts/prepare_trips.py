"""Turn the public monthly trip files into the two small files the forecast uses.

    python scripts/prepare_trips.py --raw raw/ --boroughs raw/boroughs.geojson

raw/ holds the unzipped monthly CSVs from https://s3.amazonaws.com/tripdata/index.html
(June to August 2023, December 2023 to February 2024, June to August 2024, December 2024 to
February 2025, and December 2025 to February 2026). Writes data/trips.json, a sample of real
member trips for the simulated riders, and data/observed.json, what riders actually did.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

import duckdb
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecast.model import GROUPS

PEOPLE = {"summer": 120, "winter": 200}
WINDOWS = {
    "summer": ("2024-06-19", "2024-07-10"),  # three weeks before the July 2024 rise
    "winter": ("2026-01-19", "2026-03-01"),  # last winter, same dates as the forecast
}


def load(c, raw: Path, boroughs: Path) -> None:
    c.execute(
        f"""create table raw as select rideable_type = 'electric_bike' e, try_cast(started_at as timestamp) s,
        (epoch(try_cast(ended_at as timestamp)) - epoch(try_cast(started_at as timestamp))) / 60 m,
        start_station_id sid, end_station_id eid, try_cast(start_lat as double) alat,
        try_cast(start_lng as double) alng, try_cast(end_lat as double) blat, try_cast(end_lng as double) blng,
        member_casual = 'member' mem
        from read_csv('{raw}/**/*.csv', header=true, all_varchar=true, ignore_errors=true, union_by_name=true)"""
    )
    shapes = {
        f["properties"]["BoroName"]: shape(f["geometry"])
        for f in json.loads(boroughs.read_text())["features"]
    }
    rows = []
    for sid, lat, lng in c.execute(
        """select sid, avg(lat), avg(lng) from (select sid, alat lat, alng lng from raw union all
        select eid, blat, blng from raw) where sid is not null and lat > 40 group by 1 order by 1"""
    ).fetchall():
        near = min(shapes, key=lambda b: shapes[b].distance(Point(lng, lat)))
        if shapes[near].distance(Point(lng, lat)) < 0.003:
            rows.append((sid, lat, lng, near))
    c.execute("create table st(sid varchar, lat double, lng double, boro varchar)")
    c.executemany("insert into st values (?,?,?,?)", rows)


def group_trips(c) -> None:
    """Give every member trip the minutes it takes by e-bike, whichever bike was used."""
    c.execute(
        """create table j as select r.e, r.s, r.m, a.sid, b.sid eid, a.boro ab, b.boro bb,
        2*6371*asin(sqrt(pow(sin(radians(b.lat-a.lat)/2),2)
          + cos(radians(a.lat))*cos(radians(b.lat))*pow(sin(radians(b.lng-a.lng)/2),2))) km
        from raw r join st a on r.sid=a.sid join st b on r.eid=b.sid where r.mem and r.m between 1 and 60"""
    )
    c.execute(
        """create table od as select sid, eid, median(m) em from j where e and km>0.2
        group by 1,2 having count(*)>=3"""
    )
    a, b = c.execute("select regr_intercept(m,km), regr_slope(m,km) from j where e and km>0.2").fetchone()
    edges = " ".join(f"when em < {hi} then {i}" for i, (_, hi) in enumerate(GROUPS[:-1]))
    c.execute(
        f"""create table t as select *, (ab='Manhattan')<>(bb='Manhattan') xm, case {edges} else {len(GROUPS) - 1} end k
        from (select j.*, coalesce(od.em, {a}+{b}*j.km) em from j left join od using (sid,eid) where j.km>0.2)
        where em<=45"""
    )


def counts(c, start: str, end: str) -> list[dict]:
    rows = c.execute(
        """select k, sum(e::int), sum((not e)::int), sum((e and m>13.519 and m<=45)::int), sum((e and m<=45)::int)
        from t where s>=? and s<? group by 1 order by 1""",
        [start, end],
    ).fetchall()
    keys = ("group", "ebike", "classic", "ebike_long", "ebike_to_45")
    return [dict(zip(keys, map(int, r))) for r in rows]


def shifted(day: str, days: int) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=days)).isoformat()


def observed(c) -> dict:
    out = {"windows": {k: counts(c, *w) for k, w in WINDOWS.items()}, "july": {}, "january": {}}
    for year in (2023, 2024):
        for d in (21, 28):
            event = f"{year}-07-10"
            out["july"][f"{year}_{d}"] = {
                "before": counts(c, shifted(event, -d), event),
                "after": counts(c, event, shifted(event, d)),
            }
    for year in (2024, 2025, 2026):
        out["january"][str(year)] = {
            "before": counts(c, f"{year}-01-05", f"{year}-01-19"),
            "after": counts(c, f"{year}-01-19", f"{year}-03-01"),
        }
    return out


def sample(c) -> list[dict]:
    people = []
    for season, n in PEOPLE.items():
        start, end = WINDOWS[season]
        picks = []
        for k in [*range(len(GROUPS)), 1]:  # one trip from each fee group, and a second common one
            offset = len(picks)
            picks.append(
                c.execute(
                    """select round(em,1), xm, ab, bb, round(km,2), hour(s), dayofweek(s) in (0,6), e, k
                    from t where k=? and s>=? and s<?
                    order by hash(epoch_ms(s)::varchar||sid||eid||?::varchar), s, sid, eid limit ?""",
                    [k, start, end, offset, n],
                ).fetchall()
            )
        keys = ("minutes", "crosses", "from", "to", "km", "hour", "weekend", "took_ebike", "group")
        for i in range(n):
            trips = [dict(zip(keys, p[i])) for p in picks]
            people.append({"id": f"{season}-{i:03d}", "season": season, "trips": trips})
    return people


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--boroughs", type=Path, required=True)
    a = ap.parse_args()
    con = duckdb.connect()
    load(con, a.raw, a.boroughs)
    group_trips(con)
    obs = observed(con)
    ppl = sample(con)
    assert all(math.isfinite(t["minutes"]) for p in ppl for t in p["trips"])
    (ROOT / "data/observed.json").write_text(json.dumps(obs, indent=1) + "\n")
    (ROOT / "data/trips.json").write_text(json.dumps(ppl, indent=1) + "\n")
    print(len(ppl), "riders,", sum(len(p["trips"]) for p in ppl), "trips")
