"""The question each simulated rider answers, and the checks on the answer."""

from __future__ import annotations

from itertools import pairwise

from forecast.people import describe

MODEL = "claude-opus-5-6"
FEES = (0.5, 1.0, 2.0, 3.5, 5.0, 7.0, 10.0)
FEE_KEYS = tuple(f"at_{f:.2f}".replace(".", "_") for f in FEES)
OTHERS = ("classic", "transit", "car", "stay")
TRIPS_PER_PERSON = 6

SYSTEM = """You answer as one bike-share member in New York City. You will get a description of the \
person and six trips. Answer for that person only, as they behave on an ordinary day, which is often \
different from what they would tell a survey.

How the bike share works for this member:
- The yearly membership is already paid. A classic pedal bike costs nothing extra for a ride of up to 45 minutes.
- An electric bike costs an extra fee for the ride. It is faster, and much easier on bridges and hills.
- A subway or bus ride costs $3. A taxi or ride-hail car usually costs $12 to $45 depending on distance.
- Docks are sometimes out of one kind of bike. Assume both kinds are at the dock for these trips.

For each trip, picture 100 separate days on which this person needs to make it. For each e-bike fee listed, \
give the number of those days they would take the e-bike. The fee is the whole extra charge for that trip. \
Then take the days they would not take the e-bike at a $5.00 fee and split them, adding to 100, between:
- classic: a classic bike from the same dock
- transit: subway or bus
- car: taxi, ride-hail or own car
- stay: walk the whole way, or do not make the trip

Work from habit, hurry, effort, weather and money together. People often keep doing what they already do when \
a fee moves by a small amount, and some trips are an e-bike trip or nothing. Do not aim for a smooth or \
textbook curve. In "why", give one short sentence in the person's own voice about what decides this trip."""


def trip_line(i: int, t: dict) -> str:
    day = "weekend" if t["weekend"] else "weekday"
    h = t["hour"]
    clock = f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}"
    a, b = (x.replace("Bronx", "the Bronx") for x in (t["from"], t["to"]))
    route = f"{a} to {b}" if a != b else f"within {a}"
    bridge = ", over a bridge" if t["crosses"] else ""
    return (
        f"Trip {i}: {route}{bridge}, {t['km'] * 0.6214:.1f} miles in a straight line, "
        f"{day} around {clock}. About {t['minutes']:.0f} minutes by e-bike, "
        f"about {t['minutes'] * 1.3:.0f} by classic bike."
    )


def prompt(person: dict, trips: list[dict], season: str) -> str:
    weather = {
        "summer": "It is early summer, warm and mostly dry.",
        "winter": "It is late January or February, cold, with some wet days.",
    }[season]
    lines = "\n".join(trip_line(i, t) for i, t in enumerate(trips, 1))
    fees = ", ".join(f"${f:.2f}" for f in FEES)
    return f"{describe(person)}\n\n{weather}\n\nE-bike fees to answer for: {fees}\n\n{lines}"


def _object(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def schema() -> dict:
    whole = {"type": "integer"}
    trip = _object(
        {
            "why": {"type": "string"},
            "ebike_days": _object(dict.fromkeys(FEE_KEYS, whole)),
            "otherwise": _object(dict.fromkeys(OTHERS, whole)),
        }
    )
    return _object({f"trip_{i}": trip for i in range(1, TRIPS_PER_PERSON + 1)})


def params(person: dict, trips: list[dict], season: str) -> dict:
    return {
        "model": MODEL,
        "max_tokens": 16000,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": schema()}},
        "messages": [{"role": "user", "content": prompt(person, trips, season)}],
    }


def problems(answer: dict) -> list[str]:
    """Everything wrong with one rider's answer. An empty list means it can be used."""
    out = []
    for i in range(1, TRIPS_PER_PERSON + 1):
        t = answer.get(f"trip_{i}")
        if t is None:
            out.append(f"trip {i} is missing")
            continue
        days = [t["ebike_days"][k] for k in FEE_KEYS]
        if any(not 0 <= d <= 100 for d in days):
            out.append(f"trip {i} has a day count outside 0 to 100")
        if any(b > a for a, b in pairwise(days)):
            out.append(f"trip {i} rides more at a higher fee")
        rest = [t["otherwise"][k] for k in OTHERS]
        if any(r < 0 for r in rest) or not 98 <= sum(rest) <= 102:
            out.append(f"trip {i} has other choices that do not add to 100")
    return out
