from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import ModelConfig
from .flow_mapping import map_orders_to_processing


@dataclass(frozen=True)
class SimulationResult:
    runs: pd.DataFrame
    summary: dict[str, float]


def _batch_queue_backlog(
    load: float,
    capacity: float,
    overtime_hours: int,
    config: ModelConfig,
    rng: np.random.Generator,
) -> float:
    """Simplified batch-event queue for one SOC-day.

    The six-hour arrival shape is derived from the configurable weekday seller
    drop-off shares. Overtime adds service time but no new planned arrivals.
    """
    if load <= 0:
        return 0.0
    hours = 6 + overtime_hours
    service_per_hour = capacity / max(hours, 1)
    drop = config.raw["seller_dropoff"]
    daytime = float(drop["weekday_next_day_daytime"])
    evening = float(drop["weekday_same_day_evening"])
    deadline = float(drop["weekday_close_to_deadline"])
    arrival_weights = np.array(
        [
            daytime * 0.40,
            daytime * 0.60,
            evening * 0.45,
            evening * 0.55,
            deadline * 0.40,
            deadline * 0.60,
        ],
        dtype=float,
    )
    if hours > 6:
        arrival_weights = np.pad(arrival_weights, (0, hours - 6), constant_values=0.0)
    arrival_weights = arrival_weights[:hours]
    arrival_weights /= arrival_weights.sum()
    noisy_weights = rng.dirichlet(arrival_weights * 60 + 1)

    queue = 0.0
    for arrival in load * noisy_weights:
        queue += arrival
        queue = max(0.0, queue - service_per_hour)
    return queue


def run_monte_carlo(
    forecast_regions: pd.DataFrame,
    order_plan: pd.DataFrame,
    operations_plan: pd.DataFrame,
    config: ModelConfig,
    runs: int = 200,
    seed: int | None = None,
) -> SimulationResult:
    seed = config.raw["project"]["random_seed"] if seed is None else seed
    rng = np.random.default_rng(seed)
    sim_cfg = config.raw["simulation"]

    base = forecast_regions.merge(
        order_plan[["date", "region", "accepted_ndd_orders", "ranking_action"]],
        on=["date", "region"],
        how="left",
    )
    base["planned_acceptance_rate"] = (
        base["accepted_ndd_orders"] / base["potential_ndd_orders"].replace(0, np.nan)
    ).fillna(0.0)

    op_lookup = operations_plan.set_index(["date", "soc"])
    rows: list[dict[str, float]] = []
    for run_id in range(runs):
        scenario = base.copy()
        cv = np.where(
            scenario["is_spike"],
            sim_cfg["spike_demand_cv"],
            sim_cfg["normal_demand_cv"],
        )
        multipliers = rng.lognormal(mean=-0.5 * cv**2, sigma=cv)
        scenario["actual_potential"] = scenario["potential_ndd_orders"] * multipliers
        scenario["actual_accepted"] = np.minimum(
            scenario["accepted_ndd_orders"],
            scenario["actual_potential"],
        )
        actual_orders = scenario[["date", "region", "soc"]].copy()
        actual_orders["accepted_ndd_orders"] = scenario["actual_accepted"].to_numpy()
        process = map_orders_to_processing(actual_orders, config)
        process = (
            process.groupby(["date", "soc"], as_index=False)["processing_load"]
            .sum()
        )

        any_processing_breach = False
        any_dock_breach = False
        total_backlog = 0.0
        max_utilization = 0.0
        for item in process.itertuples(index=False):
            key = (pd.Timestamp(item.date), item.soc)
            if key not in op_lookup.index:
                continue
            planned = op_lookup.loc[key]
            capacity_noise = rng.normal(1.0, sim_cfg["processing_capacity_cv"])
            actual_capacity = max(0.0, float(planned.processing_capacity) * capacity_noise)
            route_capacity_noise = rng.normal(1.0, sim_cfg["route_capacity_cv"])
            route_capacity = (
                float(planned.routes) * config.route_parcel_capacity * route_capacity_noise
            )
            load = float(item.processing_load)
            utilization = 0.0 if actual_capacity <= 0 else load / actual_capacity
            max_utilization = max(max_utilization, utilization)
            any_processing_breach |= load > actual_capacity + 1e-6
            any_dock_breach |= load > route_capacity + 1e-6
            total_backlog += _batch_queue_backlog(
                load,
                actual_capacity,
                int(planned.overtime_hours),
                config,
                rng,
            )

        actual_potential = float(scenario["actual_potential"].sum())
        actual_accepted = float(scenario["actual_accepted"].sum())
        rows.append(
            {
                "run": run_id,
                "affected_demand_rate": 0.0 if actual_potential == 0 else 1 - actual_accepted / actual_potential,
                "processing_breach": float(any_processing_breach),
                "dock_or_route_breach": float(any_dock_breach),
                "end_backlog": total_backlog,
                "max_utilization": max_utilization,
            }
        )

    result = pd.DataFrame(rows)
    summary = {
        "simulation_runs": float(runs),
        "processing_breach_probability": float(result["processing_breach"].mean()),
        "dock_or_route_breach_probability": float(result["dock_or_route_breach"].mean()),
        "mean_affected_demand_rate": float(result["affected_demand_rate"].mean()),
        "mean_end_backlog": float(result["end_backlog"].mean()),
        "p95_end_backlog": float(result["end_backlog"].quantile(0.95)),
        "p95_max_utilization": float(result["max_utilization"].quantile(0.95)),
    }
    return SimulationResult(runs=result, summary=summary)
