# Sample forecast file (shared with the team)

`sp1-demand-forecast-sample.csv` is a **seven-day slice** of an SP1 forecast: 168 hourly rows,
2023-11-06 08:00Z to 2023-11-13 07:00Z, produced by the December baseline model (ridge regression) on
the Boulder dataset.

It exists because the December milestone in the supervisor's plan is "each of you shares a sample
file so others can build on it", and because a reader who only wants to see the format should not
have to run the pipeline.

## Columns

| Column | Unit | Meaning |
| --- | --- | --- |
| `timestamp` | — | ISO-8601 UTC, interval **start**, exactly one hour apart |
| `predicted_demand_kwh` | kWh | energy demanded in that hour |
| `lower_bound_kwh` | kWh | lower end of the 90 % prediction interval, clipped at zero |
| `upper_bound_kwh` | kWh | upper end of the same interval |

The full run is 720 rows (30 days); the schema and the units are identical. Definitions, missing-value
rules and the file naming convention live in `docs/integration-contract.md` — that document, not this
file, is the contract.

## How to regenerate it

```bash
python subprojects/sp1-data-forecasting/scripts/train_baseline_model.py \
    --dataset us-boulder-ev --forecast-days 30 --train-window-days 180
# writes data/december/processed/sp1-demand-forecast-v1.csv (600 out-of-sample rows)
```

The sample in this folder is the first 168 rows of that file. The numbers behind it are in
`docs/december-baseline-model/`.

## What this file is not

It is not a production feed: the timestamps are historical (the evaluation window ends 2023-12-01),
and the values are out-of-sample predictions for that window rather than a live forecast. SP2 should
read the file produced by the run command above, not this slice.
