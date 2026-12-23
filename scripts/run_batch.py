"""Ask the simulated riders, through the Message Batches API.

    python scripts/run_batch.py --limit 6     # a first few, to check the answers read well
    python scripts/run_batch.py               # everyone not yet answered

Answers are saved in results/answers.json by rider, so nobody is asked twice.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from forecast.ask import MODEL, params, problems
from forecast.people import make_person

ANSWERS = ROOT / "results/answers.json"
# Batch prices per million tokens: half the standard $4 in and $20 out. Cache reads and writes too.
PRICE = {
    "input_tokens": 2.0,
    "output_tokens": 10.0,
    "cache_read_input_tokens": 0.10,
    "cache_creation_input_tokens": 4.0,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    limit = ap.parse_args().limit
    riders = json.loads((ROOT / "data/trips.json").read_text())
    saved = (
        json.loads(ANSWERS.read_text()) if ANSWERS.exists() else {"model": MODEL, "usage": {}, "riders": {}}
    )
    todo = [(n, r) for n, r in enumerate(riders) if r["id"] not in saved["riders"]]
    if limit:
        summer = [x for x in todo if x[1]["season"] == "summer"][: limit // 2]
        winter = [x for x in todo if x[1]["season"] == "winter"][: limit - limit // 2]
        todo = summer + winter
    if not todo:
        print("everyone has answered")
        return
    client = anthropic.Anthropic()
    batch = client.messages.batches.create(
        requests=[
            {"custom_id": r["id"], "params": params(make_person(n), r["trips"], r["season"])} for n, r in todo
        ]
    )
    print("batch", batch.id, "riders", len(todo), flush=True)
    while client.messages.batches.retrieve(batch.id).processing_status != "ended":
        time.sleep(20)
    dropped = {}
    for res in client.messages.batches.results(batch.id):
        if res.result.type != "succeeded":
            dropped[res.custom_id] = res.result.type
            continue
        msg = res.result.message
        for k in PRICE:
            saved["usage"][k] = saved["usage"].get(k, 0) + (getattr(msg.usage, k) or 0)
        if msg.stop_reason != "end_turn":
            dropped[res.custom_id] = msg.stop_reason
            continue
        answer = json.loads(next(b.text for b in msg.content if b.type == "text"))
        bad = problems(answer)
        if bad:
            dropped[res.custom_id] = bad
            continue
        saved["riders"][res.custom_id] = answer
    saved["riders"] = dict(sorted(saved["riders"].items()))
    saved["cost_usd"] = round(sum(saved["usage"][k] * p for k, p in PRICE.items()) / 1e6, 2)
    ANSWERS.write_text(json.dumps(saved, indent=1) + "\n")
    print("saved", len(saved["riders"]), "dropped", dropped, "total cost", saved["cost_usd"])


if __name__ == "__main__":
    main()
