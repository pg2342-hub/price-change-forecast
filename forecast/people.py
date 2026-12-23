"""Build the simulated riders.

The trips are real. The people are invented: the public trip files carry no
demographics, so the mixes below are assumptions, written here so they can be argued with.
"""

from __future__ import annotations

import random

TRAITS = {
    "age": [(23, 0.18), (28, 0.22), (33, 0.19), (39, 0.15), (46, 0.12), (54, 0.09), (63, 0.05)],
    "income": [
        ("under $40,000", 0.16),
        ("$40,000 to $75,000", 0.24),
        ("$75,000 to $125,000", 0.28),
        ("$125,000 to $200,000", 0.20),
        ("over $200,000", 0.12),
    ],
    "home": [("Manhattan", 0.48), ("Brooklyn", 0.31), ("Queens", 0.14), ("the Bronx", 0.07)],
    "rides_per_week": [(1, 0.2), (3, 0.3), (6, 0.27), (10, 0.23)],
    "main_use": [
        ("getting to and from work", 0.42),
        ("errands and seeing friends", 0.33),
        ("delivery or gig work", 0.05),
        ("getting to the subway or a ferry", 0.12),
        ("exercise and fun", 0.08),
    ],
    "fitness": [
        ("pedals hard without minding", 0.3),
        ("is fine on flat streets but avoids hills and bridges", 0.45),
        ("tires quickly on a heavy bike", 0.25),
    ],
    "money_habit": [
        ("watches the running fee and knows what most rides cost", 0.25),
        ("has a rough idea of the fee and notices a big one", 0.45),
        ("rarely looks at the fee until the card statement comes", 0.3),
    ],
    "time_pressure": [("is usually running late", 0.35), ("usually leaves with time to spare", 0.65)],
}


def make_person(n: int, seed: int = 20270119) -> dict:
    rng = random.Random(f"{seed}-{n}")
    return {
        k: rng.choices([v for v, _ in opts], weights=[w for _, w in opts])[0] for k, opts in TRAITS.items()
    }


def describe(p: dict) -> str:
    return (
        f"You are {p['age']} and live in {p['home']}. Your household income is {p['income']} a year. "
        f"You ride about {p['rides_per_week']} time{'' if p['rides_per_week'] == 1 else 's'} a week, "
        f"mostly for {p['main_use']}. "
        f"On a bike, you are someone who {p['fitness']}. With money, you are someone who "
        f"{p['money_habit']}. You are someone who {p['time_pressure']}."
    )
