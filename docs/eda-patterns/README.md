# November deliverable — charging patterns and user behaviour

The task sheet's November item for SP1 is *exploratory analysis of charging patterns and user
behaviour*. This folder holds that analysis: six pages, seven figures, and every number generated
from the raw session files rather than typed.

| File | What it is |
| --- | --- |
| `eda-patterns.tex` / `.pdf` | the report (6 pages) |
| `figures/*.png` | arrivals and departures, dwell versus charging, weekday-by-hour heatmap, monthly series, concurrency, user return distribution |
| `tables/keynumbers.tex` | LaTeX macros generated from `data/interim/eda-summary.json` |
| `tables/extra.tex` | the few macros that are not site-level statistics (arrival hours, row counts) |

## Rebuild

```bash
cd subprojects/sp1-data-forecasting
python scripts/eda_patterns.py          # writes the JSON, the figures and both .tex tables
cd ../../docs/eda-patterns
xelatex eda-patterns.tex && xelatex eda-patterns.tex
```

`scripts/eda_patterns.py` reads the two raw exports directly. It takes a few minutes because it
rebuilds the hourly demand profile by spreading every session over its charging window — that is
deliberate: the profile used for the peak figures has to come from the sessions, not from the
forecasting pipeline's output, or the two documents would quote different peaks.

## Two conventions that matter

- **Local wall-clock hours**, not UTC. "When do people plug in" is a local-clock question, and both
  exports already carry the station's local timestamps.
- **Two clocks are reported separately**: arrivals (count of plug-in events by hour) and load (kWh
  drawn per hour, from the spread). Arrivals peak at 12:00 in Boulder while load peaks at 11:00;
  conflating them is the easiest mistake to make with this data.

## What the analysis found

1. Idle time is the scheduler's headroom: 46.4 % of occupied port-time in Boulder and 19.6 % in Palo
   Alto is not charging, and 11.7 % of sessions leave the vehicle plugged in for over an hour after
   charging ends.
2. The relevant peak is the load clock, not the arrival clock (11:00 versus 12:00 in Boulder).
3. Weekends carry 28.6 % of sessions and 27.0 % of energy — below their share of the calendar.
4. Palo Alto's user IDs are heavy-tailed: 43.7 % of users appear once, and the top decile accounts
   for 75.7 % of sessions. That is the argument for forecasting the aggregate, not per vehicle.
5. Boulder carries no user identifier at all, so any per-user claim has to be sourced from Palo Alto
   and has to say so.
