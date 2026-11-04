# -*- coding: utf-8 -*-
"""Summarise an ACN-Data site with the same measures used on the two municipal releases.

Reads the CSV produced by scripts/fetch_acn.py and writes data/interim/acn-summary.json.
The point is comparability: the numbers below are defined exactly as in
docs/eda-patterns, except that ACN-Data gives idle time directly through doneChargingTime
rather than by differencing two durations.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"D:\AAA_my_study\AAA_dsh_workspace\项目\ev-charging-platform")
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "interim"


def load(site: str) -> pd.DataFrame:
    path = RAW / f"acn-{site}" / f"sessions-{site}.csv"
    df = pd.read_csv(path)
    for col in ("connectionTime", "disconnectTime", "doneChargingTime"):
        df[col] = pd.to_datetime(df[col], format="%a, %d %b %Y %H:%M:%S GMT",
                                 errors="coerce", utc=True)
    # the site timezone column is a pytz name; convert for the local-clock questions
    tz = df["timezone"].dropna().mode()
    local = tz.iloc[0] if len(tz) else "America/Los_Angeles"
    for col in ("connectionTime", "disconnectTime", "doneChargingTime"):
        df[col] = df[col].dt.tz_convert(local)
    df["dwell_min"] = (df["disconnectTime"] - df["connectionTime"]).dt.total_seconds() / 60
    df["charge_min"] = (df["doneChargingTime"] - df["connectionTime"]).dt.total_seconds() / 60
    df["idle_min"] = (df["disconnectTime"] - df["doneChargingTime"]).dt.total_seconds() / 60
    return df, local


def hourly_profile(df: pd.DataFrame) -> pd.Series:
    rows = []
    for start, charge, energy in zip(df["connectionTime"], df["charge_min"], df["kWhDelivered"]):
        if not np.isfinite(charge) or charge <= 0 or not np.isfinite(energy) or energy <= 0:
            continue
        charge = min(float(charge), 24 * 60)
        t, remaining = start, charge
        while remaining > 0:
            hour_end = t.floor("h") + pd.Timedelta(hours=1)
            step = min(remaining, (hour_end - t).total_seconds() / 60)
            if step <= 0:
                break
            rows.append((t.floor("h"), energy * step / charge))
            remaining -= step
            t = hour_end
    if not rows:
        return pd.Series(dtype=float)
    c = pd.DataFrame(rows, columns=["hour", "kwh"])
    c["hod"] = c["hour"].dt.hour
    days = max((df["connectionTime"].max() - df["connectionTime"].min()).days, 1)
    return c.groupby("hod")["kwh"].sum() / days


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default="caltech", choices=["caltech", "jpl", "office001"])
    args = ap.parse_args()
    site = args.site
    df, local = load(site)
    profile = hourly_profile(df)
    arrivals = df["connectionTime"].dt.hour.value_counts().sort_index()

    users = df["userID"].dropna().astype("string")
    per_user = users.value_counts()
    top = per_user.head(max(int(round(len(per_user) * 0.1)), 1))

    summary = {
        "site": site,
        "timezone": local,
        "sessions": int(len(df)),
        "stations": int(df["stationID"].nunique()),
        "energy_mwh": round(float(df["kWhDelivered"].sum()) / 1000, 1),
        "energy_median_kwh": round(float(df["kWhDelivered"].median()), 2),
        "energy_mean_kwh": round(float(df["kWhDelivered"].mean()), 2),
        "dwell_median_min": round(float(df["dwell_min"].median()), 1),
        "charge_median_min": round(float(df["charge_min"].median()), 1),
        "idle_median_min": round(float(df["idle_min"].median()), 1),
        "idle_share_of_dwell_measured": round(float(df["idle_min"].clip(lower=0).sum()
                                                   / df["dwell_min"].sum()), 3),
        "sessions_idle_gt_1h": round(float((df["idle_min"] > 60).mean()), 3),
        "arrivals_peak_hour": int(arrivals.idxmax()),
        "arrivals_trough_hour": int(arrivals.idxmin()),
        "demand_peak_hour": int(profile.idxmax()) if len(profile) else -1,
        "demand_trough_hour": int(profile.idxmin()) if len(profile) else -1,
        "peak_share_pct": round(float(profile.max() / profile.sum() * 100), 1) if len(profile) else None,
        "peak_trough_ratio": round(float(profile.max() / max(profile.min(), 1e-9)), 1) if len(profile) else None,
        "span": [str(df["connectionTime"].min())[:10], str(df["connectionTime"].max())[:10]],
        "users": int(len(per_user)),
        "user_coverage": round(float(len(users) / len(df)), 3),
        "sessions_per_user_median": float(per_user.median()) if len(per_user) else None,
        "sessions_per_user_p90": float(per_user.quantile(0.9)) if len(per_user) else None,
        "top10pct_session_share": round(float(top.sum() / per_user.sum()), 3) if len(per_user) else None,
        "single_session_user_share": round(float((per_user == 1).mean()), 3) if len(per_user) else None,
    }
    (OUT / f"acn-summary-{site}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    for k, v in summary.items():
        print(f"{k:32s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
