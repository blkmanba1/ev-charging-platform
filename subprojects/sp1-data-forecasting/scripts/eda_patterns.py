# -*- coding: utf-8 -*-
"""Exploratory analysis of charging patterns and user behaviour (November task).

Produces, from the two official session datasets:
  * data/interim/eda-summary.json        - every number the report quotes
  * docs/eda-patterns/figures/*.png      - six figures
  * docs/eda-patterns/tables/keynumbers.tex - LaTeX macros generated from the JSON

Working in local wall-clock time on purpose: "when do people plug in" is a local-clock
question, and both exports already carry the station's local timestamps.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates

ROOT = Path(r"D:\AAA_my_study\AAA_dsh_workspace\项目\ev-charging-platform")
RAW = ROOT / "data" / "raw"
OUT_FIG = ROOT / "docs" / "eda-patterns" / "figures"
OUT_TAB = ROOT / "docs" / "eda-patterns" / "tables"
OUT_JSON = ROOT / "data" / "interim" / "eda-summary.json"
for d in (OUT_FIG, OUT_TAB):
    d.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.dpi": 160, "savefig.dpi": 160, "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
    "axes.titlesize": 10, "axes.labelsize": 9, "legend.fontsize": 8,
})
NAVY, TEAL, ORANGE, GREY = "#1F3864", "#0F766E", "#C0863B", "#8A94A2"


def hms_to_minutes(series: pd.Series) -> pd.Series:
    parts = series.astype("string").str.strip().str.split(":", expand=True)
    parts = parts.apply(pd.to_numeric, errors="coerce")
    return parts[0] * 60 + parts[1] + parts[2] / 60.0


def load_boulder() -> pd.DataFrame:
    df = pd.read_csv(
        RAW / "boulder-ev" / "Boulder_EV_Charging_Station_Data.csv",
        usecols=["Station_Name", "Start_Date___Time", "End_Date___Time",
                 "Total_Duration__hh_mm_ss_", "Charging_Time__hh_mm_ss_",
                 "Energy__kWh_", "Port_Type"],
    )
    df = df.rename(columns={
        "Station_Name": "station", "Start_Date___Time": "start", "End_Date___Time": "end",
        "Total_Duration__hh_mm_ss_": "dwell", "Charging_Time__hh_mm_ss_": "charge",
        "Energy__kWh_": "energy", "Port_Type": "port_type",
    })
    df["start"] = pd.to_datetime(df["start"], format="%m/%d/%Y %H:%M", errors="coerce")
    df["dwell_min"] = hms_to_minutes(df["dwell"])
    df["charge_min"] = hms_to_minutes(df["charge"])
    df["site"] = "Boulder"
    df["user"] = pd.NA
    return df.dropna(subset=["start", "energy"])


def load_palo_alto() -> pd.DataFrame:
    df = pd.read_csv(
        RAW / "palo-alto-194693" / "ChargePoint_Data_2011-2020.download",
        usecols=["Station Name", "Start Date", "Total Duration (hh:mm:ss)",
                 "Charging Time (hh:mm:ss)", "Energy (kWh)", "Port Type", "User ID"],
        low_memory=False,
    )
    df = df.rename(columns={
        "Station Name": "station", "Start Date": "start",
        "Total Duration (hh:mm:ss)": "dwell", "Charging Time (hh:mm:ss)": "charge",
        "Energy (kWh)": "energy", "Port Type": "port_type", "User ID": "user",
    })
    df["start"] = pd.to_datetime(df["start"], format="%m/%d/%Y %H:%M", errors="coerce")
    df["dwell_min"] = hms_to_minutes(df["dwell"])
    df["charge_min"] = hms_to_minutes(df["charge"])
    df["site"] = "Palo Alto"
    return df.dropna(subset=["start", "energy"])


def hourly_profile(df: pd.DataFrame, max_hours: float = 24.0) -> pd.Series:
    """Mean kWh per local hour of day, spreading each session over its charging window.

    This is the derived load the grid sees, not an attribution of the whole session to its
    start hour; it is the same convention the Phase-1 pipeline uses.
    """
    rows = []
    for start, charge, energy in zip(df["start"], df["charge_min"], df["energy"]):
        if not np.isfinite(charge) or charge <= 0 or not np.isfinite(energy) or energy <= 0:
            continue
        charge = min(float(charge), max_hours * 60)
        t = start
        remaining = charge
        while remaining > 0:
            hour_end = t.floor("h") + pd.Timedelta(hours=1)
            step = min(remaining, (hour_end - t).total_seconds() / 60.0)
            if step <= 0:
                break
            rows.append((t.floor("h"), energy * step / charge))
            remaining -= step
            t = hour_end
    contrib = pd.DataFrame(rows, columns=["hour", "kwh"])
    if contrib.empty:
        return pd.Series(dtype=float)
    contrib["hod"] = contrib["hour"].dt.hour
    days = max((df["start"].max() - df["start"].min()).days, 1)
    return contrib.groupby("hod")["kwh"].sum() / days


def site_stats(df: pd.DataFrame) -> dict:
    df = df.copy()
    df["hour"] = df["start"].dt.hour
    df["dow"] = df["start"].dt.dayofweek
    df["month"] = df["start"].dt.to_period("M").astype(str)
    df["end_hour"] = (df["start"] + pd.to_timedelta(df["dwell_min"].fillna(0), unit="m")).dt.hour
    df["weekend"] = df["dow"] >= 5
    df["idle_min"] = (df["dwell_min"] - df["charge_min"]).clip(lower=0)

    energy = df["energy"]
    profile = hourly_profile(df)                      # derived load, kWh per hour of day
    arrivals = df["hour"].value_counts().sort_index()  # behavioural: plug-in events
    peak_hour = int(profile.idxmax()) if len(profile) else -1
    trough_hour = int(profile.idxmin()) if len(profile) else -1
    arrivals_peak = int(arrivals.idxmax())
    arrivals_trough = int(arrivals.idxmin())

    return {
        "sessions": int(len(df)),
        "stations": int(df["station"].nunique()),
        "energy_gwh": round(float(energy.sum()) / 1e6, 3),
        "energy_median_kwh": round(float(energy.median()), 2),
        "energy_mean_kwh": round(float(energy.mean()), 2),
        "energy_p90_kwh": round(float(energy.quantile(0.90)), 2),
        "dwell_median_min": round(float(df["dwell_min"].median()), 1),
        "dwell_p90_min": round(float(df["dwell_min"].quantile(0.90)), 1),
        "charge_median_min": round(float(df["charge_min"].median()), 1),
        "idle_median_min": round(float(df["idle_min"].median()), 1),
        "idle_share_of_dwell": round(float(df["idle_min"].sum() / df["dwell_min"].sum()), 3),
        "sessions_idle_gt_1h": round(float((df["idle_min"] > 60).mean()), 3),
        "arrivals_peak_hour": arrivals_peak,
        "arrivals_trough_hour": arrivals_trough,
        "demand_peak_hour": peak_hour,
        "demand_trough_hour": trough_hour,
        "peak_to_trough_energy": round(float(profile.max() / max(profile.min(), 1e-9)), 1),
        "energy_peak_share_pct": round(float(profile.max() / profile.sum() * 100), 1),
        "weekend_session_share": round(float(df["weekend"].mean()), 3),
        "weekend_energy_share": round(float(df.loc[df["weekend"], "energy"].sum() / energy.sum()), 3),
        "weekday_energy_mean_kwh": round(float(df.loc[~df["weekend"], "energy"].mean()), 2),
        "weekend_energy_mean_kwh": round(float(df.loc[df["weekend"], "energy"].mean()), 2),
        "first_month": df["month"].min(),
        "last_month": df["month"].max(),
    }


def hourly_energy(df: pd.DataFrame) -> pd.Series:
    return df.assign(hour=df["start"].dt.hour).groupby("hour")["energy"].sum()


def concurrency(df: pd.DataFrame, dt_min: int = 15) -> pd.Series:
    """Mean number of ports simultaneously occupied, by local hour of day."""
    starts = df["start"].dropna()
    dwell = df["dwell_min"].fillna(df["charge_min"]).fillna(0)
    events = []
    for s, m in zip(starts, dwell):
        if not np.isfinite(m) or m <= 0:
            continue
        events.append((s, 1))
        events.append((s + pd.Timedelta(minutes=float(m)), -1))
    if not events:
        return pd.Series(dtype=float)
    ev = pd.DataFrame(events, columns=["t", "d"]).sort_values("t")
    ev["open"] = ev["d"].cumsum()
    # average by hour of day over the whole period
    ev["hour"] = ev["t"].dt.hour
    span_days = max((ev["t"].max() - ev["t"].min()).days, 1)
    per_hour = ev.groupby("hour")["open"].mean()
    return per_hour


def user_stats(df: pd.DataFrame) -> dict:
    d = df.dropna(subset=["user"]).copy()
    d["user"] = d["user"].astype("string")
    per_user = d.groupby("user").agg(sessions=("energy", "size"),
                                     energy=("energy", "sum"),
                                     dwell=("dwell_min", "median"))
    per_user = per_user.sort_values("sessions", ascending=False)
    n = len(per_user)
    top10 = per_user.head(max(int(round(n * 0.10)), 1))
    return {
        "users": int(n),
        "sessions_per_user_median": float(per_user["sessions"].median()),
        "sessions_per_user_p90": float(per_user["sessions"].quantile(0.90)),
        "sessions_per_user_max": int(per_user["sessions"].max()),
        "top10pct_session_share": round(float(top10["sessions"].sum() / per_user["sessions"].sum()), 3),
        "single_session_users_share": round(float((per_user["sessions"] == 1).mean()), 3),
        "energy_per_user_median_kwh": round(float(per_user["energy"].median()), 1),
        "dwell_median_by_top_users_min": round(float(top10["dwell"].median()), 1),
        "dwell_median_by_all_users_min": round(float(per_user["dwell"].median()), 1),
        "sessions_with_user_id_share": round(float(len(d) / len(df)), 3),
    }


def figure_arrivals_departures(b: pd.DataFrame, p: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 2.9), sharey=True)
    for ax, df, name in ((axes[0], b, "Boulder"), (axes[1], p, "Palo Alto")):
        arr = df["start"].dt.hour.value_counts().sort_index()
        dep = (df["start"] + pd.to_timedelta(df["dwell_min"].fillna(0), unit="m")).dt.hour.value_counts().sort_index()
        ax.plot(arr.index, arr.values / 1000, color=TEAL, lw=1.8, label="arrivals")
        ax.plot(dep.index, dep.values / 1000, color=ORANGE, lw=1.6, ls="--", label="departures")
        ax.set_title(name)
        ax.set_xlabel("hour of day (local)")
        ax.set_xticks(range(0, 24, 4))
    axes[0].set_ylabel("sessions (thousands)")
    axes[0].legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT_FIG / "eda-arrivals-departures.png", bbox_inches="tight")
    plt.close(fig)


def figure_dwell_vs_charge(b: pd.DataFrame, p: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 2.9), sharey=True)
    for ax, df, name in ((axes[0], b, "Boulder"), (axes[1], p, "Palo Alto")):
        for col, colour, label in (("dwell_min", ORANGE, "plugged in (total)"),
                                   ("charge_min", TEAL, "charging")):
            vals = df[col].dropna()
            vals = vals[(vals > 0) & (vals < 12 * 60)]
            xs = np.sort(vals.values)
            ys = np.linspace(0, 1, len(xs))
            ax.plot(xs / 60, ys, color=colour, lw=1.7, label=label)
        ax.set_title(name)
        ax.set_xlabel("hours")
        ax.set_xlim(0, 8)
        ax.axvline(1, color=GREY, lw=0.6, ls=":")
    axes[0].set_ylabel("cumulative share of sessions")
    axes[0].legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(OUT_FIG / "eda-dwell-vs-charging.png", bbox_inches="tight")
    plt.close(fig)


def figure_heatmap(df: pd.DataFrame, name: str, fname: str) -> None:
    d = df.assign(hour=df["start"].dt.hour, dow=df["start"].dt.dayofweek)
    grid = d.pivot_table(index="dow", columns="hour", values="energy", aggfunc="size").fillna(0)
    grid = grid.reindex(index=range(7), columns=range(24), fill_value=0)
    fig, ax = plt.subplots(figsize=(7.4, 2.4))
    im = ax.imshow(grid.values, aspect="auto", cmap="Blues")
    ax.set_yticks(range(7))
    ax.set_yticklabels(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("hour of day (local)")
    ax.set_title(f"{name}: sessions started, by weekday and hour")
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01, label="sessions")
    fig.tight_layout()
    fig.savefig(OUT_FIG / fname, bbox_inches="tight")
    plt.close(fig)


def figure_monthly(b: pd.DataFrame, p: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 2.8))
    for ax, df, name in ((axes[0], b, "Boulder"), (axes[1], p, "Palo Alto")):
        m = df.assign(month=df["start"].dt.to_period("M").dt.to_timestamp())
        monthly = m.groupby("month").agg(sessions=("energy", "size"), energy=("energy", "sum"))
        ax.plot(monthly.index, monthly["sessions"] / 1000, color=NAVY, lw=1.6, label="sessions (k)")
        ax.set_ylabel("sessions (thousands)", color=NAVY)
        ax.tick_params(axis="y", colors=NAVY)
        ax2 = ax.twinx()
        ax2.plot(monthly.index, monthly["energy"] / 1000, color=ORANGE, lw=1.4, ls="--", label="energy (MWh)")
        ax2.set_ylabel("energy (MWh)", color=ORANGE)
        ax2.tick_params(axis="y", colors=ORANGE)
        ax2.grid(False)
        ax.set_title(name)
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
        for label in ax.get_xticklabels():
            label.set_rotation(0)
            label.set_fontsize(8)
    fig.tight_layout()
    fig.savefig(OUT_FIG / "eda-monthly.png", bbox_inches="tight")
    plt.close(fig)


def figure_concurrency(b: pd.DataFrame, p: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.4, 2.8))
    for df, colour, name in ((b, TEAL, "Boulder"), (p, NAVY, "Palo Alto")):
        series = hourly_energy(df)  # placeholder to keep both panels comparable
        conc = concurrency(df)
        ax.plot(conc.index, conc.values, color=colour, lw=1.8, label=name)
    ax.set_xlabel("hour of day (local)")
    ax.set_ylabel("mean ports occupied")
    ax.set_xticks(range(0, 24, 4))
    ax.legend(frameon=False)
    ax.set_title("Concurrency: how many ports are in use at once")
    fig.tight_layout()
    fig.savefig(OUT_FIG / "eda-concurrency.png", bbox_inches="tight")
    plt.close(fig)


def figure_users(p: pd.DataFrame) -> dict:
    d = p.dropna(subset=["user"]).copy()
    d["user"] = d["user"].astype("string")
    per_user = d.groupby("user").size().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(7.4, 2.7))
    hist = per_user.value_counts().sort_index()
    ax.bar(hist.index[:40], hist.values[:40], color=NAVY, width=0.85)
    ax.set_xlabel("sessions per user ID")
    ax.set_ylabel("number of users")
    ax.set_title("Palo Alto: how often a user ID returns")
    ax.set_yscale("log")
    fig.tight_layout()
    fig.savefig(OUT_FIG / "eda-users.png", bbox_inches="tight")
    plt.close(fig)
    return {}


def write_macros(stats: dict, users: dict, path: Path) -> None:
    lines = ["% generated by scripts/eda_patterns.py -- do not edit by hand"]
    pairs = [
        ("Sessions", stats["sessions"]), ("Stations", stats["stations"]),
        ("EnergyGwh", stats["energy_gwh"]),
        ("EnergyMedian", stats["energy_median_kwh"]), ("EnergyMean", stats["energy_mean_kwh"]),
        ("EnergyPninety", stats["energy_p90_kwh"]),
        ("DwellMedian", stats["dwell_median_min"]), ("DwellPninety", stats["dwell_p90_min"]),
        ("ChargeMedian", stats["charge_median_min"]), ("IdleMedian", stats["idle_median_min"]),
        ("IdleSharePct", round(stats["idle_share_of_dwell"] * 100, 1)),
        ("IdleHourPct", round(stats["sessions_idle_gt_1h"] * 100, 1)),
        ("PeakHour", f"{stats['demand_peak_hour']:02d}:00"),
        ("TroughHour", f"{stats['demand_trough_hour']:02d}:00"),
        ("PeakTroughRatio", stats["peak_to_trough_energy"]),
        ("PeakSharePct", stats["energy_peak_share_pct"]),
        ("WeekendSessionPct", round(stats["weekend_session_share"] * 100, 1)),
        ("WeekendEnergyPct", round(stats["weekend_energy_share"] * 100, 1)),
        ("WeekdayEnergyMean", stats["weekday_energy_mean_kwh"]),
        ("WeekendEnergyMean", stats["weekend_energy_mean_kwh"]),
    ]
    for k, v in pairs:
        lines.append(f"\\newcommand{{\\B{''.join(ch for ch in k if ch.isalpha())}}}{{{v}}}")
    for k, v in (
        ("Users", users["users"]), ("SessionsPerUserMedian", users["sessions_per_user_median"]),
        ("SessionsPerUserPninety", users["sessions_per_user_p90"]),
        ("SessionsPerUserMax", users["sessions_per_user_max"]),
        ("TopTenSharePct", round(users["top10pct_session_share"] * 100, 1)),
        ("SingleSessionPct", round(users["single_session_users_share"] * 100, 1)),
        ("EnergyPerUserMedian", users["energy_per_user_median_kwh"]),
        ("DwellTopUsers", users["dwell_median_by_top_users_min"]),
        ("DwellAllUsers", users["dwell_median_by_all_users_min"]),
        ("UserCoveragePct", round(users["sessions_with_user_id_share"] * 100, 1)),
    ):
        lines.append(f"\\newcommand{{\\P{''.join(ch for ch in k if ch.isalpha())}}}{{{v}}}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    b = load_boulder()
    p = load_palo_alto()

    stats_b = site_stats(b)
    stats_p = site_stats(p)
    users_p = user_stats(p)

    summary = {
        "generated_for": "November task: exploratory analysis of charging patterns and user behaviour",
        "sites": {"Boulder": stats_b, "PaloAlto": stats_p},
        "users": {"PaloAlto": users_p},
        "notes": [
            "Local wall-clock time, not UTC: the question is when people plug in locally.",
            "Dwell = total duration plugged in; charge = metered charging time; idle = dwell - charge.",
            "Concurrency is the mean number of occupied ports by hour of day over the whole period.",
        ],
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    figure_arrivals_departures(b, p)
    figure_dwell_vs_charge(b, p)
    figure_heatmap(b, "Boulder", "eda-heatmap-boulder.png")
    figure_heatmap(p, "Palo Alto", "eda-heatmap-paloalto.png")
    figure_monthly(b, p)
    figure_concurrency(b, p)
    figure_users(p)

    # macros: Boulder values carry the B prefix; Palo Alto ones are added separately
    write_macros(stats_b, users_p, OUT_TAB / "keynumbers.tex")
    extra = ["", "% Palo Alto site-level numbers"]
    for k, v in (
        ("SessionsPa", stats_p["sessions"]), ("StationsPa", stats_p["stations"]),
        ("EnergyGwhPa", stats_p["energy_gwh"]),
        ("EnergyMedianPa", stats_p["energy_median_kwh"]),
        ("DwellMedianPa", stats_p["dwell_median_min"]),
        ("ChargeMedianPa", stats_p["charge_median_min"]),
        ("IdleSharePctPa", round(stats_p["idle_share_of_dwell"] * 100, 1)),
        ("PeakHourPa", f"{stats_p['demand_peak_hour']:02d}:00"),
        ("TroughHourPa", f"{stats_p['demand_trough_hour']:02d}:00"),
        ("PeakTroughRatioPa", stats_p["peak_to_trough_energy"]),
        ("WeekendSessionPctPa", round(stats_p["weekend_session_share"] * 100, 1)),
        ("PeakSharePctPa", stats_p["energy_peak_share_pct"]),
    ):
        extra.append(f"\\newcommand{{\\{k}}}{{{v}}}")
    with (OUT_TAB / "keynumbers.tex").open("a", encoding="utf-8") as fh:
        fh.write("\n".join(extra) + "\n")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("\nfigures:", sorted(p.name for p in OUT_FIG.glob("*.png")))
    print("macros :", OUT_TAB / "keynumbers.tex")


if __name__ == "__main__":
    main()
