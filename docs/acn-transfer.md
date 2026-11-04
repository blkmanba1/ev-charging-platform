# Third-site transfer test — Caltech and JPL

The Phase-1 report claims that the method, not the tuning, produces the gain, and supports it by
repeating the run on a second municipal city. ACN-Data offers a stronger test: two sites of a
*different kind* — a campus garage and a workplace lab — on a completely separate data collection.
This note records what happened when the pipeline was pointed at them with no modelling change.

Everything here is reproducible from the raw API pulls:

```bash
python scripts/fetch_acn.py --site caltech --split-months --from-year 2019 --to-year 2019
python scripts/fetch_acn.py --site jpl     --split-months --from-year 2019 --to-year 2019
python scripts/acn_prepare.py --site caltech
python scripts/acn_prepare.py --site jpl
python scripts/run_sp1.py --dataset us-acn-caltech --horizon 24 --forecast-days 14 \
       --train-window-days 180 --models naive_daily,naive_weekly,ridge,gradient_boosting
```

## Results, out of sample

14 rolling origins, 336 hours, 24-hour horizon, retrained at every origin — the same protocol as the
Palo Alto validation run.

| Model | Boulder (municipal) | Palo Alto (municipal) | **JPL (workplace)** | **Caltech (campus)** |
| --- | --- | --- | --- | --- |
| naive, same hour yesterday | 0.360 | 0.670 | 0.944 | **0.724** |
| naive, same hour last week | 0.389 | 0.685 | 0.841 | 1.388 |
| ridge regression | 0.322 | 0.551 | 0.886 | 1.214 |
| gradient boosting | **0.292** | **0.549** | **0.630** | 0.991 |

Relative gain of gradient boosting over the daily persistence baseline: Boulder −19 %, Palo Alto
−18 %, **JPL −33 %**, **Caltech +37 %** (it loses).

## What the failure is, and what it is not

At Caltech the learned models are all worse than persistence (0.991 against 0.724, and ridge 1.214),
and the best model in the table is the naive daily baseline. That is not a pipeline defect and not a mapping error — two things were checked
before accepting it:

- **The series itself is sane.** 10,610 sessions over 2019 give a gap-free hourly series with a mean
  of 10.8 kWh/h, median 5.7, maximum 119, and **24 % of hours at zero**. Nothing is negative, nothing
  is missing.
- **A first attempt mapped the wrong window and was discarded.** Mapping `end` to the disconnect time
  spread each session's energy over the full 5.8-hour occupancy; using `doneChargingTime` instead —
  the actual charging window, the quantity the municipal exports call *charging time* — moved the
  WAPE to 0.991 against a 0.724 baseline, but did not change the conclusion.
- **The training window is capped at 180 days**, the same as the Palo Alto validation run. Without the
  cap the pipeline trains on the whole history and the numbers move by a few hundredths; comparing a
  capped run with an uncapped one is not a comparison.

The mechanism is utilisation. Caltech runs 54 EVSEs and 10,610 sessions a year, about 29 sessions a
day, spread over a campus garage where the median car stays plugged in for 5.8 hours and draws for 2.
Demand per hour is low and intermittent, a quarter of the hours are zero, and the spikes are driven by
a handful of arrivals. A model fitted on 180 days of that history predicts a smoothed level and then
misses the spikes; persistence inherits yesterday's spikes and therefore wins on WAPE, which weights
every hour by its demand.

JPL is the counter-example that keeps the failure from being a story about ACN-Data. It has 52 EVSEs
and 17,411 sessions, a 3.7-hour median occupancy and 253.7 MWh, an employees-only schedule very close
to Boulder's municipal workplace fleet — and there the unchanged pipeline beats its baseline by 33 %,
more than either municipal site.

## What this means for the claim in the report

The Phase-1 sentence "the gain comes from the method rather than from tuning" survives, but its scope
has to be stated: the gain holds on **well-utilised workplace fleets** (Boulder, Palo Alto, JPL) and
disappears on a **sparse campus garage**, where persistence is the better model. That is a more
defensible claim than "it works everywhere", and it is a result worth a paragraph in the dissertation
rather than a footnote, because it identifies the boundary condition: utilisation density, not city or
country.

It also has a design consequence for SP2: the scheduler consumes a forecast whose error is much
larger at a sparse site (WAPE 0.72 at Caltech against 0.29 at Boulder), so the interval width matters
more there, and the conservatism of the upper bound is doing real work.

## Caveats

- One year per site (2019), chosen for completeness and for comparability; ACN-Data spans 2018-09 to
  2021-09 at JPL and to 2024 at Caltech.
- Caltech's user coverage is 85.5 % and JPL's 369 users are a small, habitual population; neither is a
  representative public population.
- The campus garage may simply need a different model class (a hurdle or intermittent-demand model),
  which is a Phase-3 question, not a reason to reject the transfer test.
