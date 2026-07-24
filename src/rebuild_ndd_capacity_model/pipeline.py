from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pandas as pd

from .config import ModelConfig, load_config
from .data_generator import expand_regions, generate_synthetic_history
from .forecasting import fit_and_forecast
from .optimization import solve_capacity_plan
from .simulation import run_monte_carlo


def run_pipeline(
    config_path: str | Path,
    output_dir: str | Path,
    strategy: str = "balanced",
    history_days: int = 365,
    forecast_days: int = 14,
    simulation_runs: int = 200,
    seed: int = 42,
    solver_preference: str = "auto",
) -> dict[str, Any]:
    config = load_config(config_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    history_start = pd.Timestamp.today().normalize() - pd.Timedelta(days=history_days)
    daily_history, hourly_history = generate_synthetic_history(
        start_date=history_start.date(),
        days=history_days,
        config=config,
        seed=seed,
    )
    forecast_daily, forecast_metrics = fit_and_forecast(
        daily_history, forecast_days=forecast_days, config=config
    )
    forecast_regions = expand_regions(
        forecast_daily.rename(columns={"spx_orders_forecast": "spx_orders"}),
        config,
    )

    plan = solve_capacity_plan(
        forecast_regions,
        config,
        strategy=strategy,
        solver_preference=solver_preference,
    )
    simulation = run_monte_carlo(
        forecast_regions,
        plan.order_plan,
        plan.operations_plan,
        config,
        runs=simulation_runs,
        seed=seed + 1,
    )

    daily_history.to_csv(output / "history_daily.csv", index=False)
    hourly_history.tail(24 * 30).to_csv(output / "history_hourly_last_30_days.csv", index=False)
    forecast_daily.to_csv(output / "forecast_daily.csv", index=False)
    forecast_regions.to_csv(output / "forecast_by_region.csv", index=False)
    plan.order_plan.to_csv(output / "order_plan.csv", index=False)
    plan.operations_plan.to_csv(output / "operations_plan.csv", index=False)
    plan.regional_operations_plan.to_csv(
        output / "regional_operations_plan.csv", index=False
    )
    simulation.runs.to_csv(output / "simulation_runs.csv", index=False)

    summary = {
        "project": config.raw["project"],
        "forecast_metrics": asdict(forecast_metrics),
        "optimization": plan.summary,
        "simulation": simulation.summary,
    }
    with (output / "summary.json").open("w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False, default=float)
    return summary
