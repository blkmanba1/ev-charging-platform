# ACN-Data — what it is, and how to get it

The supervisor's task sheet names Caltech ACN-Data as an example source, and his 26 October email
asks for *"a first summary of the Caltech ACN-Data"* before the next meeting. This note records the
verified facts, the access route, and why the project's contract is still built on the two municipal
releases.

## Where it lives

| | |
| --- | --- |
| Dataset page | <https://ev.caltech.edu/dataset> |
| Register (API token) | <https://ev.caltech.edu/register> |
| Retrieve the token | <https://ev.caltech.edu/login> |
| Project home | <https://ev.caltech.edu/> |
| Python client | `acnportal` — <https://github.com/zach401/acnportal> |
| Cite as | Lee, Li and Low, *ACN-Data: Analysis and Applications of an Open EV Charging Dataset*, e-Energy '19 |

Access costs nothing but a registration: the web interface downloads JSON directly, and the REST API
needs a free account, after which the token is used **as the API username with a blank password**.
There is no data-use agreement to sign and no institutional approval step — earlier notes in this
repository said otherwise and were wrong.

## Verified against the live API (2026-11-04)

| Check | Result |
| --- | --- |
| Token accepted | yes, HTTP 200 with `Authorization: Bearer <token>` |
| Caltech session count | **31,424** (`x-total-count` header) |
| Response shape | `{"_items": [...], "_links": {...}, "_meta": {...}}` |
| Records per request | 25 by default; **`max_results=100` works and is the cap** (`per_page`/`limit` are ignored) |
| Fields per record | `sessionID, siteID, stationID, spaceID, clusterID, userID, connectionTime, disconnectTime, doneChargingTime, kWhDelivered, timezone, userInputs` |

So the whole Caltech site is 315 requests at 100 per page. `scripts/fetch_acn.py` does exactly that,
sleeping 0.4&nbsp;s between pages, and writes the raw JSON, a flat CSV and a metadata sidecar with
SHA-256 for both.

## The three sites

| Site | id | Size | Character |
| --- | --- | --- | --- |
| Caltech | `caltech` | 54 EVSEs | one campus garage, public but mostly staff and students |
| JPL | `jpl` | 50 EVSEs | employees only, a normal workplace schedule |
| Office 1 | `office001` | 8 EVSEs | Silicon Valley office, employees only |

## Fields that matter to us

| Field | Why it matters |
| --- | --- |
| `connectionTime`, `disconnectTime` | the occupancy window, as in both municipal releases |
| `doneChargingTime` | **the moment the last non-zero current was drawn** — this is the honest idle time, measured rather than inferred |
| `kWhDelivered` | metered energy per session |
| `userID` | present (absent when a session is not claimed in the app) — per-user behaviour at all three sites, not just Palo Alto |
| `chargingCurrent`, `pilotSignal` | the within-session power curve, which neither municipal release has |
| `timezone` | pytz name per site, so the local-clock correction is explicit |

The last two rows are the real gain. Both municipal exports give one energy total and two durations;
ACN-Data gives the current trace, so the constant-rate assumption that the forecasting pipeline
documents can be tested rather than assumed, and `doneChargingTime` gives idle time directly instead
of differencing two durations.

## How to pull it

```text
# all sessions at one site, 25 per page
https://ev.caltech.edu/api/v1/sessions/caltech?pretty

# filtered
https://ev.caltech.edu/api/v1/sessions/caltech?where=kWhDelivered>=10&pretty

# with the measured time series (slow; use only when the trace is needed)
https://ev.caltech.edu/api/v1/sessions/caltech/ts
```

With the Python client the same data arrives as a DataFrame:

```python
import acnportal.acndata as acndata
client = acndata.DataClient("caltech")     # token from ev.caltech.edu/login
sessions = client.get_sessions()
```

## Two traps

- **The pre-October-2019 timezone bug.** The web interface returned timestamps offset by 7–8 hours
  before 10 October 2019. The API was never affected. Anything downloaded from the web interface for
  early sessions has to be treated as suspect.
- **The `/ts` endpoint is slow** and is throttled to one session per page. Pull the session table
  first, then fetch traces only for the sessions whose shape is actually being analysed.

## Why the contract still uses the municipal pair

| Criterion | Boulder + Palo Alto | ACN-Data |
| --- | --- | --- |
| Sites | 50 and 47 stations, 6 and 9.4 years | 3 sites, 54 + 50 + 8 EVSEs |
| Account needed | no | yes (free registration) |
| Metered energy | yes | yes |
| Within-session power | no | yes |
| User identifier | Palo Alto only (97 %) | yes, when claimed in the app |
| Licence clarity | CC0 1.0 / PDDL | site terms, no public-domain dedication |

The forecasting contract, the 77 tests and both reports are built and validated on the municipal
pair, and the supervisor accepted either region. ACN-Data is the natural **third site** for a
transfer check and for a measured idle-time analysis; it is not a prerequisite for Phase 1, and
swapping it in would mean re-deriving every number in the Phase-1 report for no gain in coverage.

## If it is to be used

The cheapest route is a third adapter entry rather than a rewrite:

1. add `us-acn-caltech` to `subprojects/sp1-data-forecasting/config/datasets.yaml` with
   `kind: sessions`, `timezone: America/Los_Angeles`, and the column map
   `start: connectionTime`, `end: disconnectTime`, `energy_kwh: kWhDelivered`, `ev_id: userID`,
   `station_id: stationID`;
2. add a `fetch_acn.py` that pages through `/api/v1/sessions/<site>`, stores the raw JSON under
   `data/raw/acn-<site>/` and records a SHA-256 of each file, as `fetch_datasets.py` already does;
3. run the unchanged pipeline and compare the cross-site numbers with the Palo Alto ones.

Step 1 and 2 are about an hour of work once a token exists; the transfer comparison then costs one
more pipeline run.
