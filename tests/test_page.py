"""The page's JavaScript has to give the same numbers as the Python forecast."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_demo import page_data

FORECAST = json.loads((ROOT / "results/forecast.json").read_text())


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_page_matches_forecast():
    script = (
        f"const D={json.dumps(page_data())};\n{(ROOT / 'scripts/engine.js').read_text()}\n"
        "const a=totals(D.base),b=totals(D.next),L=t=>t[2].ebike+t[3].ebike+t[4].ebike,"
        "F=t=>t.reduce((s,x)=>s+x.fees,0);"
        "console.log(JSON.stringify({long:L(b)/L(a)-1,fees:F(b)/F(a)-1,g:b.map((x,i)=>x.ebike/a[i].ebike-1)}))"
    )
    got = json.loads(
        subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True).stdout
    )
    want = FORECAST["forecast"]
    assert got["long"] == pytest.approx(want["long_ebike_trips_change"], abs=2e-4)
    assert got["fees"] == pytest.approx(want["fees_change"], abs=2e-4)
    for g, v in enumerate(got["g"]):
        assert v == pytest.approx(want["by_group"][str(g)]["ebike_trips_change"], abs=2e-4)


def test_page_has_no_long_dashes():
    text = (ROOT / "docs/index.html").read_text()
    assert "\u2014" not in text and "\u2013" not in text
