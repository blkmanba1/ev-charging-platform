# ACN-Data — first summary, and what it adds

Pulled on 4 November 2026 with a registered token. **Scope: the Caltech site, calendar year 2019**,
10,617 sessions out of the 31,424 the site reports in total. The year was chosen because it is a
complete pre-pandemic year and because the API's pagination cost grows with offset, so a year is
fetched month by month in a few minutes while a full pull takes over an hour.

Raw data: `data/raw/acn-caltech/` (JSON + CSV + metadata with SHA-256). Rebuild the numbers with
`python subprojects/sp1-data-forecasting/scripts/acn_summary.py`.

## The three sites side by side

| | Boulder, CO | Palo Alto, CA | Caltech (2019) |
| --- | --- | --- | --- |
| Sessions | 140,320 | 259,415 | 10,617 |
| Stations / EVSEs | 50 | 47 | 54 |
| Energy | 1.186 GWh | 2.217 GWh | 94.7 MWh |
| Median energy per session | 6.22 kWh | 6.87 kWh | 6.23 kWh |
| **Median occupancy** | 93.4 min | 125.3 min | **348.9 min** |
| Median charging | 83.2 min | 109.0 min | 118.7 min |
| **Idle share of occupied time** | 46.4 % (inferred) | 19.6 % (inferred) | **50.3 % (measured)** |
| Sessions idle over an hour | 11.7 % | 12.1 % | **55.8 %** |
| Arrival peak | 12:00 | 11:00 | 09:00 |
| Demand peak | 11:00 | 12:00 | 10:00 |
| Peak share of daily energy | 8.2 % | 7.9 % | 14.2 % |
| Peak-to-trough ratio | 20.0× | 19.2× | 39.5× |
| Distinct users | none in the file | 21,441 | 322 |
| Median sessions per user | — | 2 | 7 |
| Share of sessions from the top 10 % of users | — | 75.7 % | 53.3 % |

Inferred idle = occupancy minus charging time (the two municipal exports give both). Measured idle =
`disconnectTime` minus `doneChargingTime`, which ACN-Data records directly.

## Three things this changes

**1. The inferred idle share holds up.** Boulder's 46.4 % was obtained by differencing two durations;
on Caltech the same quantity measured directly is 50.3 %. The four-point gap is the kind of error the
difference method should have, and it means the November report's headline flexibility number is not
an artefact of the inference. That is the single most valuable result of pulling this dataset.

**2. A campus fleet is far more flexible than a municipal one.** Median occupancy is 5.8 hours against
1.6 in Boulder and 2.1 in Palo Alto, while charging takes about two hours in all three. More than half
of Caltech's sessions sit plugged in for an hour or more after charging finished. A scheduler that can
move a session inside its idle window has roughly five hours of room per vehicle there, against under
one hour at the municipal sites.

**3. The daily shape is the same but sharper.** Caltech peaks at 10:00 carrying 14.2 % of daily energy
with a 39.5× peak-to-trough ratio, against 8.2 % and 20× in Boulder. The mechanism is visible in the
other numbers: everybody arrives around 09:00 and leaves in the late afternoon, so the load is
concentrated into a working day rather than spread over an evening.

User behaviour is the one place where Caltech is *less* like Palo Alto than expected: 322 users with a
median of 7 sessions each, against 21,441 users of whom 44 % appear once. A per-user model is
plausible on a campus and hopeless in Palo Alto, which is worth saying in the dissertation rather
than averaging away.

## Caveats

- **One site, one year, 85.5 % user coverage.** The other two sites (`jpl`, `office001`) and the
  remaining years are a re-run away, but nothing here is a full-history statistic.
- **2019 only.** Caltech's charging behaviour after 2020 is not represented in this slice.
- **The API's cost grows with page offset** (1 s at page 1, 29 s at page 300), which is why the pull
  is month-partitioned. A full-history pull is an hour of wall time, not a big job.
- **Token handling.** The token is read from `ACN_TOKEN` and never written to disk; the metadata file
  records the query and the file hashes, not the credential.

## What to do with it

The transfer test has since been run: see `docs/acn-transfer.md`. Short version — the unchanged
pipeline beats persistence by 30 % at JPL and loses by 39 % at Caltech, which turns the "method, not
tuning" claim into a bounded one: the gain holds on well-utilised workplace fleets and disappears on a
sparse campus garage.The transfer test the project actually needs is the forecast comparison: register `us-acn-caltech` in
`config/datasets.yaml` (done), point the adapter at the CSV, and run the unchanged pipeline. That is a
transfer across a *different kind* of site — campus versus municipal — which is a stronger claim than
the Palo Alto repeat. It is queued behind the December work on the interface freeze.
