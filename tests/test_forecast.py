import hashlib
import json
import math
import sys
from pathlib import Path

import pytest

from forecast import model as m
from forecast.ask import FEE_KEYS, FEES, OTHERS, params, problems, prompt
from forecast.people import make_person
from forecast.prices import SCHEDULES, fee

ROOT = Path(__file__).resolve().parent.parent
RIDERS = json.loads((ROOT / "data/trips.json").read_text())
OBSERVED = json.loads((ROOT / "data/observed.json").read_text())
SAVED = json.loads((ROOT / "results/answers.json").read_text())
FORECAST = json.loads((ROOT / "results/forecast.json").read_text())
WINTER = m.choices(RIDERS, SAVED["riders"], "winter")
MARKET = m.Market(WINTER, OBSERVED["windows"]["winter"], SCHEDULES["2026"])


@pytest.mark.parametrize(
    ("minutes", "crosses", "name", "dollars"),
    [
        (10, False, "2026", 2.70),
        (30, False, "2026", 8.10),
        (30, True, "2026", 5.40),
        (30, False, "2027", 3.65),
        (30, True, "2027", 3.65),
        (10, True, "2027", 2.70),
        (50, True, "2027", 13.50),
        (30, True, "early_2024", 4.00),
    ],
)
def test_fees(minutes, crosses, name, dollars):
    assert fee(minutes, crosses, SCHEDULES[name]) == pytest.approx(dollars)


def test_every_rider_answered_and_every_answer_is_usable():
    assert {r["id"] for r in RIDERS} == set(SAVED["riders"])
    assert not {k: problems(a) for k, a in SAVED["riders"].items() if problems(a)}


def test_bad_answers_are_caught():
    good = json.loads(json.dumps(next(iter(SAVED["riders"].values()))))
    good["trip_1"]["ebike_days"][FEE_KEYS[-1]] = 100
    good["trip_2"]["otherwise"]["car"] += 40
    del good["trip_3"]
    assert len(problems(good)) == 3


def test_the_question_never_names_the_operator_the_date_or_the_real_price_change():
    for n, r in enumerate(RIDERS):
        text = (
            prompt(make_person(n), r["trips"], r["season"])
            + params({**make_person(n)}, r["trips"], r["season"])["system"][0]["text"]
        )
        for word in ("Citi", "Lyft", "2024", "2026", "2027", "3.65", "5.40", "cap"):
            assert word not in text.replace("escape", "")


def test_lined_up_with_real_trips():
    now = MARKET.run(SCHEDULES["2026"], 1.0)
    for r in OBSERVED["windows"]["winter"]:
        assert now[r["group"]]["ebike"] == pytest.approx(r["ebike"], rel=1e-6)
        assert now[r["group"]]["classic"] == pytest.approx(r["classic"], rel=1e-6)


def test_same_price_changes_nothing_and_a_lower_price_never_loses_riders():
    base = MARKET.run(SCHEDULES["2026"], 0.7)
    cut = MARKET.run(SCHEDULES["2027"], 0.7)
    for g in base:
        assert cut[g]["ebike"] >= base[g]["ebike"] - 1e-6
        assert sum(cut[g][k] for k in ("ebike", *OTHERS)) == pytest.approx(
            sum(base[g][k] for k in ("ebike", *OTHERS))
        )


def test_strength_recovers_a_known_value():
    summer = m.Market(
        m.choices(RIDERS, SAVED["riders"], "summer"), OBSERVED["windows"]["summer"], SCHEDULES["early_2024"]
    )
    target = m.average_change(summer.run(summer.base, 1), summer.run(SCHEDULES["july_2024"], 0.37))
    assert m.set_strength(summer, target) == pytest.approx(0.37, abs=1e-6)


def test_reading_between_fees_hits_the_asked_fees():
    c = WINTER[0]
    for f, x in zip(FEES, c.curve, strict=True):
        assert c.at(f) == pytest.approx(x)


def test_forecast_sits_inside_its_range():
    for k in ("long_share_change", "gap_change"):
        assert FORECAST["low"][k] < FORECAST["forecast"][k] < FORECAST["high"][k]


def scored(before, after, **kw):
    pytest.importorskip("duckdb")
    pytest.importorskip("shapely")
    sys.path.insert(0, str(ROOT / "scripts"))
    from score import score

    return score(FORECAST, before, after, **kw)


def test_a_quiet_january_scores_as_no_change():
    w = OBSERVED["january"]["2026"]
    out = scored(w["before"], w["after"], leave_out="2026")["gap"]
    assert out["closest"] == ["no_change"]
    assert not out["inside_range"]


def test_a_january_that_matches_the_forecast_wins_and_the_gap_decides():
    w = OBSERVED["january"]["2026"]
    usual = FORECAST["normal_january"]
    push = FORECAST["forecast"]["gap_change"] + usual["average"]["gap"] - usual["2026"]["gap"]
    after = [
        dict(r, classic=r["classic"] * math.exp(-push) if r["group"] in m.LONG else r["classic"])
        for r in w["after"]
    ]
    out = scored(w["before"], after)
    assert out["gap"]["miss"]["forecast"] == pytest.approx(0, abs=1e-4)
    assert out["gap"]["closest"] == ["forecast"]
    assert out["gap"]["decides_the_winner"]
    assert not out["long_share"]["decides_the_winner"]


def test_nothing_locked_has_changed():
    lock = json.loads((ROOT / "results/LOCK.json").read_text())
    for name, digest in lock["sha256"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name
