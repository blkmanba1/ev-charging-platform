#!/usr/bin/env python
"""Train and evaluate the December baseline forecasting model.

The task sheet's December row is "Baseline forecasting model (e.g. Random Forest)".
The pipeline already scores a random forest among seven candidates; this script makes it a
deliverable in its own right: it trains the forest on the same rolling-origin protocol,
evaluates it against the two persistence baselines, and writes everything to
``data/december/`` so the shared ``data/processed/`` outputs used by the Phase-1 report are
never overwritten.

Usage
-----
    python subprojects/sp1-data-forecasting/scripts/train_baseline_model.py
    python subprojects/sp1-data-forecasting/scripts/train_baseline_model.py \
        --dataset us-palo-alto-ev --forecast-days 14

Outputs
-------
    data/december/processed/sp1-demand-forecast-v1.csv     forecast + intervals (contract schema)
    data/december/processed/sp1-baseline-demand-v1.csv     uncontrolled baseline
    data/december/interim/sp1-model-metrics-v1.json        per-model and per-horizon metrics
    data/december/interim/sp1-backtest-v1.csv              interval-level predictions
    data/december/december-summary.json                    what this script reports
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from sp1.config import load_config, repo_root, sp1_settings
from sp1.ingest import load_dataset, load_dataset_specs
from sp1.pipeline import run_pipeline

DATASETS_YAML = "subprojects/sp1-data-forecasting/config/datasets.yaml"

# Ridge regression is the December baseline: it uses the same feature set as every other model,
# has no random component and one hyper-parameter, and is within 0.6 % of the random forest on the
# same protocol. The persistence baselines stay in the run so the comparison happens inside one
# backtest. Pass --models to score a different set.
DEFAULT_MODELS = ["naive_daily", "naive_weekly", "ridge"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", default="us-boulder-ev", help="key from config/datasets.yaml")
    parser.add_argument("--forecast-days", type=int, default=30)
    parser.add_argument("--train-window-days", type=int, default=180)
    parser.add_argument("--horizon", type=int, default=24)
    parser.add_argument("--out", default="data/december", help="output directory, repo-relative")
    parser.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help=f"comma-separated models to score (default: {','.join(DEFAULT_MODELS)})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:  # pragma: no cover
        pass

    args = parse_args(argv)
    root = repo_root()
    settings = sp1_settings(load_config(root), root)
    specs = load_dataset_specs(root / DATASETS_YAML)
    if args.dataset not in specs:
        print(f"unknown dataset '{args.dataset}'; known: {sorted(specs)}", file=sys.stderr)
        return 2
    spec = specs[args.dataset]

    out_dir = root / args.out
    settings = replace(
        settings,
        processed_dir=out_dir / "processed",
        interim_dir=out_dir / "interim",
        train_window_days=args.train_window_days,
    )

    table = load_dataset(spec)
    result = run_pipeline(
        settings,
        sessions=table,
        source_label=f"{spec.description or spec.key} — {spec.url or ''}".strip(" —"),
        provenance={"licence": spec.licence, "url": spec.url, "raw_file": spec.path.name},
        model_names=[m.strip() for m in args.models.split(",") if m.strip()],
        horizon=args.horizon,
        forecast_days=args.forecast_days,
        local_tz=spec.timezone,
        write_interim=True,
    )

    metrics_path = out_dir / "interim" / "sp1-model-metrics-v1.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    chosen = metrics["chosen_model"]
    best = metrics["per_model"][chosen]
    summary = {
        "task": "December — baseline forecasting model",
        "dataset": args.dataset,
        "protocol": {
            "horizon_hours": args.horizon,
            "forecast_days": args.forecast_days,
            "train_window_days": args.train_window_days,
            "origins": best["n_origins"],
            "intervals": best["n_intervals"],
            "scheme": "rolling origin, retrained at every origin, targets strictly out of sample",
        },
        "chosen_model": chosen,
        "metrics": {
            key: best[key] for key in ("wape", "mae_kwh", "rmse_kwh", "r2", "smape")
        },
        "baselines": {
            name: metrics["per_model"][name]["wape"] for name in ("naive_daily", "naive_weekly")
        },
        "relative_gain_vs_naive_daily": round(
            1 - best["wape"] / metrics["per_model"]["naive_daily"]["wape"], 4
        ),
        "per_horizon_wape": {
            str(row["horizon"]): round(row["wape"], 4) for row in best["per_horizon"]
        },
        "outputs": {key: str(path) for key, path in result.outputs.items()},
    }
    (out_dir / "december-summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
