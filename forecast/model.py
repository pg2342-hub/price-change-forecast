"""Turn the riders' answers into a forecast.

1. Each rider's days-out-of-100 give a chance of taking the e-bike at any fee.
2. Each fee group is lined up with how often real members took the e-bike on those trips.
3. One number, the strength, scales how hard riders react to price. It is set once, on the July 2024 rise.
4. The January 2027 prices then go in, and nothing is adjusted afterwards.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass

from forecast.ask import FEE_KEYS, FEES, OTHERS
from forecast.prices import SCHEDULES, Schedule, fee

# Trips are grouped by how long they take on an e-bike, because the fee follows the minutes.
# 13.519 minutes is where the $3.65 cap starts to matter at 27 cents a minute.
GROUPS = ((0.0, 7.0), (7.0, 13.519), (13.519, 20.0), (20.0, 30.0), (30.0, 45.0))
LONG = (2, 3, 4)
ALL = tuple(range(len(GROUPS)))
WINDOW_DAYS = ("21", "28")


def logit(p: float) -> float:
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


@dataclass(frozen=True)
class Choice:
    """One rider on one trip."""

    rider: str
    group: int
    minutes: float
    crosses: bool
    curve: tuple[float, ...]  # log-odds of the e-bike at each asked fee
    other: tuple[float, ...]  # where the other days go: classic, transit, car, stay

    def at(self, dollars: float) -> float:
        """Log-odds of the e-bike at a fee, reading between the asked fees on a log-dollar scale."""
        x = min(max(dollars, FEES[0]), FEES[-1])
        i = min(bisect_right(FEES, x) - 1, len(FEES) - 2)
        share = math.log(x / FEES[i]) / math.log(FEES[i + 1] / FEES[i])
        return self.curve[i] + share * (self.curve[i + 1] - self.curve[i])


def choices(riders: list[dict], answers: dict, season: str) -> list[Choice]:
    out = []
    for r in riders:
        if r["season"] != season or r["id"] not in answers:
            continue
        for i, t in enumerate(r["trips"], 1):
            a = answers[r["id"]][f"trip_{i}"]
            days = [min(max(a["ebike_days"][k], 1), 99) / 100 for k in FEE_KEYS]
            rest = [max(a["otherwise"][k], 2 if k == "classic" else 0) for k in OTHERS]
            total = math.fsum(rest)
            out.append(
                Choice(
                    r["id"],
                    t["group"],
                    t["minutes"],
                    t["crosses"],
                    tuple(map(logit, days)),
                    tuple(x / total for x in rest),
                )
            )
    return out


def solve(f: Callable[[float], float], lo: float, hi: float) -> float:
    """Where a rising function crosses zero."""
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if f(mid) > 0 else (mid, hi)
    return (lo + hi) / 2


class Market:
    """The riders, lined up with real member trips under the prices of the time."""

    def __init__(self, riders: list[Choice], real: list[dict], base: Schedule):
        self.riders = riders
        self.real = {r["group"]: r for r in real}
        self.base = base
        self.count = {g: sum(c.group == g for c in riders) for g in self.real}
        self.shift = {g: self._line_up(g) for g in self.real}

    def _weight(self, p: float, classic: float) -> float:
        # The sample holds trips that were taken by bike. A trip that is often made some other way
        # stands for more trips than one that is nearly always a bike trip.
        return 1 / (p + (1 - p) * classic)

    def _line_up(self, g: int) -> float:
        mine = [c for c in self.riders if c.group == g]
        real = self.real[g]
        target = real["ebike"] / (real["ebike"] + real["classic"])

        def gap(shift: float) -> float:
            shares = []
            for c in mine:
                p = sigmoid(c.at(fee(c.minutes, c.crosses, self.base)) + shift)
                shares.append(p * self._weight(p, c.other[0]))
            return math.fsum(shares) / len(mine) - target

        return solve(gap, -12, 12)

    def run(self, schedule: Schedule, strength: float) -> dict[int, dict[str, float]]:
        """Trips by choice in each fee group, in real member trips, and the e-bike fees they pay."""
        parts = {g: {k: [] for k in ("ebike", *OTHERS, "fees")} for g in self.real}
        for c in self.riders:
            then = c.at(fee(c.minutes, c.crosses, self.base))
            now = c.at(fee(c.minutes, c.crosses, schedule))
            before = sigmoid(then + self.shift[c.group])
            p = sigmoid(then + self.shift[c.group] + strength * (now - then))
            w = self._weight(before, c.other[0])
            parts[c.group]["ebike"].append(w * p)
            parts[c.group]["fees"].append(w * p * fee(c.minutes, c.crosses, schedule))
            for k, share in zip(OTHERS, c.other, strict=True):
                parts[c.group][k].append(w * (1 - p) * share)
        out = {}
        for g, p in parts.items():
            scale = (self.real[g]["ebike"] + self.real[g]["classic"]) / self.count[g]
            out[g] = {k: math.fsum(v) * scale for k, v in p.items()}
        return out


def log_ratio(x: dict) -> float:
    return math.log(x["ebike"] / x["classic"])


def average_change(before: dict[int, dict], after: dict[int, dict], groups=ALL) -> float:
    """Change in log(e-bike trips / classic trips), averaged over groups by trips before."""
    size = {g: before[g]["ebike"] + before[g]["classic"] for g in groups}
    return math.fsum(size[g] * (log_ratio(after[g]) - log_ratio(before[g])) for g in groups) / math.fsum(
        size.values()
    )


def by_group(rows: list[dict]) -> dict[int, dict]:
    return {r["group"]: r for r in rows}


def long_share(trips: dict[int, dict], real: dict[int, dict]) -> float:
    """Share of e-bike rides of 45 minutes or less that ran past 13.5 minutes."""
    short = {g: real[g]["ebike_to_45"] / real[g]["ebike"] for g in real}
    past = {g: real[g]["ebike_long"] / real[g]["ebike"] for g in real}
    return math.fsum(trips[g]["ebike"] * past[g] for g in real) / math.fsum(
        trips[g]["ebike"] * short[g] for g in real
    )


def real_long_share(rows: list[dict]) -> float:
    return sum(r["ebike_long"] for r in rows) / sum(r["ebike_to_45"] for r in rows)


def july_change(observed: dict) -> dict:
    """What riders did after the July 2024 rise, less what they did on the same dates in 2023."""
    out = {}
    for d in WINDOW_DAYS:
        year = {
            y: average_change(
                by_group(observed["july"][f"{y}_{d}"]["before"]),
                by_group(observed["july"][f"{y}_{d}"]["after"]),
            )
            for y in ("2023", "2024")
        }
        out[d] = {"2023": year["2023"], "2024": year["2024"], "net": year["2024"] - year["2023"]}
    out["net"] = math.fsum(out[d]["net"] for d in WINDOW_DAYS) / len(WINDOW_DAYS)
    return out


def set_strength(summer: Market, target: float) -> float:
    before = summer.run(summer.base, 1.0)

    def gap(s: float) -> float:
        return target - average_change(before, summer.run(SCHEDULES["july_2024"], s))

    return solve(gap, 0.0, 6.0)
