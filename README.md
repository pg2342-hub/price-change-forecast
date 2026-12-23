# Price change forecast

[![tests](https://github.com/pg2342-hub/price-change-forecast/actions/workflows/tests.yml/badge.svg)](https://github.com/pg2342-hub/price-change-forecast/actions/workflows/tests.yml)

Simulated bike-share riders forecast how a price change plays out, locked before the real numbers arrive.

**[Set a price and see who switches](https://pranavgudise.dev/price-change-forecast/)**

On January 19, 2027, New York City's Citi Bike caps member e-bike rides of 45 minutes or less at $3.65. Until then the cap is $5.40 and covers only rides that enter or leave Manhattan. Nobody knows yet how riders will react. This repo holds a forecast made before the change, and the script that will score it.

## What it does

1. Takes 1,920 real member trips from the public trip files and gives them to 320 invented riders, six each.
2. Asks Claude to answer as each rider: at seven different e-bike fees, on how many days out of 100 would you take the e-bike, and what would you do otherwise? The prompts name New York City but not the operator, the year or the planned price.
3. Lines the answers up with how often real members took the e-bike on those trips.
4. Tunes one number, how hard riders react to price, on the July 2024 rise from 20 to 24 cents a minute.
5. Puts in the January 2027 price and saves the forecast.

## The forecast

| Measure, January 19 to February 28 | Forecast | Range | Rule of thumb |
|---|---|---|---|
| **Decides the score:** e-bike rides per classic ride on trips over 13.5 minutes, change against trips under 7 minutes | +29% | +6% to +58% | +14% |
| Also reported: share of member e-bike rides over 13.5 minutes, beyond the usual January rise | +1.2 points | +0.3 to +2.1 | +0.3 or +1.6 |

In the simulation the first number comes from 11% more e-bike rides on trips over 13.5 minutes, more than half of them from the subway or bus. The public files can't confirm that split.

The rule of thumb applies the July 2024 response per 1% of price to every trip. July 2024 does not show where riders would otherwise go, so the second measure has two versions: every extra e-bike ride replaces a classic ride (+0.3), or every one is new to the bike share (+1.6). The deciding measure barely depends on that choice. The full output is in `results/forecast.json`.

`results/LOCK.json` holds the SHA-256 of the forecast, the answers, the data and the scoring code, and CI fails if any of them changes.

## What the tuning showed

After the July 2024 rise, the riders' first answers cut e-bike rides per classic ride by 15%. For real members that ratio fell by about 8%, measured against the same dates in 2023. The strength that matches them is 0.50. That reading is noisy: on winter dates when no price changed, the same measure typically moves by about 7% either way (`data/normal_swing.json`). The forecast range comes from moving the July reading by one such swing in each direction, so a result outside it would not be rare.

The January price rises of 2024, 2025 and 2026 were not used. All three Januaries had one, so there is no quiet January to compare them with, and new e-bikes were being added at the same time.

## Limits

- The people are invented. The public files carry no ages, incomes or habits, so `forecast/people.py` lists the assumed mix.
- One past rise sets the strength, and a price cut may not mirror a rise.
- The riders assume both kinds of bike are at the dock.
- Members on the reduced fare are not separated in the public files, and the free e-bike minutes members get also end the same day.
- Trips are grouped by how long they usually take by e-bike. About 3 in 10 real e-bike rides over 13.5 minutes were on trips that usually take less, and the simulation gives those no response.
- Claude may know about the July 2024 rise from its training. It cannot know what happens after January 19, 2027.
- Taxes are left out.

## Run it

Python 3.11 or later. Rebuilding the forecast needs no packages and no API key.

```
python3 scripts/make_forecast.py --check   # rebuild the forecast and compare it with the saved one
python3 scripts/build_demo.py --check      # same for the page
pip install -e ".[dev]" && pytest
```

Asking the riders again uses the Message Batches API through the "Ask the riders" workflow. The whole run cost $3.41 with Claude Opus 5.6.

## Scoring it

The January and February 2027 trip files should be public by about mid March 2027.

```
pip install -e ".[data]"
python3 scripts/score.py --raw raw/ --boroughs raw/boroughs.geojson
```

`raw/` should hold the unzipped files for December 2025, January and February 2026, and January and February 2027. The rules were fixed before the change:

- The first measure in the table decides. The second is reported beside it.
- The change from January 5 to 18 to January 19 to February 28, less the average of the same change in 2024, 2025 and 2026, is compared with the forecast, "nothing changes" and the rule of thumb.
- The smallest miss wins. Guesses within 0.02 of each other (in log terms) share the win.
- There is no score if the cap starts on another date or at another price, if the per-minute rate changes the same day, or if the files miss more than seven days of either window. Storm days stay in.

The script writes `results/score.json`, and the result gets published whichever guess is closest. `--year 2026` rehearses it on a year with no January 19 change, compared with 2024 and 2025 only. It picks "nothing changes".

## Data

Trip files: [Citi Bike system data](https://citibikenyc.com/system-data). Borough shapes: [dwillis/nyc-maps](https://github.com/dwillis/nyc-maps). This project is not affiliated with Citi Bike, Lyft or New York City.
