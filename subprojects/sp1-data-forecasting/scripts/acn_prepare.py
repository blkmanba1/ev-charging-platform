# -*- coding: utf-8 -*-
"""Turn an ACN-Data CSV into the flat file the forecasting pipeline reads.

The pipeline's loader parses timestamps with format="ISO8601" (with a mixed fallback), while the
API hands out RFC 1123 strings ("Tue, 01 Jan 2019 03:45:49 GMT"). Rather than teach the loader a
third date format, this script writes a small derived CSV whose columns are already the canonical
names and whose timestamps are ISO 8601 in UTC. The raw JSON and the raw CSV are left untouched, so
the derivation can always be repeated.

    python scripts/acn_prepare.py --site caltech
    python scripts/acn_prepare.py --site jpl
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"

OUT_COLUMNS = ["start", "end", "energy_kwh", "station_id", "ev_id"]


def prepare(site: str) -> Path:
    src = RAW / f"acn-{site}" / f"sessions-{site}.csv"
    dst = RAW / f"acn-{site}" / f"sessions-{site}-pipeline.csv"
    df = pd.read_csv(src)

    out = pd.DataFrame({
        "start": pd.to_datetime(df["connectionTime"], format="%a, %d %b %Y %H:%M:%S GMT",
                                errors="coerce", utc=True),
        # `end` is the end of the CHARGING window, not of the occupancy: the municipal
        # exports map their charging duration here, so ACN uses doneChargingTime. Using the
        # disconnect time instead smears each session's energy over ~6 h and flattens the
        # hourly series, which is what made the first transfer run fail.
        "end": pd.to_datetime(df["doneChargingTime"], format="%a, %d %b %Y %H:%M:%S GMT",
                              errors="coerce", utc=True),
        "energy_kwh": pd.to_numeric(df["kWhDelivered"], errors="coerce"),
        "station_id": df["stationID"].astype("string"),
        "ev_id": df["userID"].astype("string"),
    })
    before = len(out)
    out = out.dropna(subset=["start", "energy_kwh"])
    out = out[out["energy_kwh"] >= 0]
    out = out.sort_values("start")

    # a session that ends before it starts is a data error, not a zero-length session
    bad = (out["end"].notna()) & (out["end"] < out["start"])
    if bad.any():
        print(f"  dropping {int(bad.sum())} rows whose end precedes their start")
        out = out[~bad]

    out.to_csv(dst, index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    print(f"{site}: {before} rows in, {len(out)} written -> {dst.relative_to(ROOT)}")
    print(f"  span {out['start'].min()} .. {out['start'].max()}")
    print(f"  stations {out['station_id'].nunique()}, users {out['ev_id'].nunique()}")
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="caltech", choices=["caltech", "jpl", "office001"])
    args = ap.parse_args()
    prepare(args.site)
