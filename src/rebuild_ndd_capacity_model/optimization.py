from __future__ import annotations

import importlib.util
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from .config import ModelConfig
from .flow_mapping import build_kernel


@dataclass(frozen=True)
class OptimizationResult:
    order_plan: pd.DataFrame
    operations_plan: pd.DataFrame
    regional_operations_plan: pd.DataFrame
    summary: dict[str, Any]


def _prepare(forecast_regions: pd.DataFrame, config: ModelConfig) -> dict[str, Any]:
    frame = forecast_regions.copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    frame = frame.sort_values(["date", "region"]).reset_index(drop=True)
    dates = list(frame["date"].drop_duplicates())
    regions = [r.name for r in config.regions]
    soc_by_region = {r.name: r.soc for r in config.regions}
    store_by_region = {r.name: r.store_count for r in config.regions}
    kernel = build_kernel(dates, config)
    process_dates = sorted(kernel["process_date"].drop_duplicates())

    demand = frame.set_index(["date", "region"])["potential_ndd_orders"].to_dict()
    post10 = frame.set_index(["date", "region"])["potential_ndd_after_10"].to_dict()
    is_spike = frame.set_index(["date", "region"])["is_spike"].to_dict()
    kernel_map = kernel.set_index(["order_date", "process_date"])["weight"].to_dict()

    active_rate = float(config.raw["network"]["active_store_rate"])
    max_stores_route = int(config.raw["network"]["stores_per_route_max"])
    min_routes: dict[tuple[pd.Timestamp, str], int] = {}
    for p in process_dates:
        is_sunday = pd.Timestamp(p).weekday() == 6
        for region in regions:
            min_routes[(p, region)] = 0 if is_sunday else math.ceil(
                store_by_region[region] * active_rate / max_stores_route
            )

    return {
        "frame": frame,
        "dates": dates,
        "regions": regions,
        "process_dates": process_dates,
        "demand": demand,
        "post10": post10,
        "is_spike": is_spike,
        "soc_by_region": soc_by_region,
        "kernel": kernel_map,
        "min_routes": min_routes,
    }


def solve_capacity_plan(
    forecast_regions: pd.DataFrame,
    config: ModelConfig,
    strategy: str = "balanced",
    solver_preference: str = "auto",
) -> OptimizationResult:
    prepared = _prepare(forecast_regions, config)
    has_ortools = importlib.util.find_spec("ortools") is not None
    if solver_preference == "ortools" and not has_ortools:
        raise RuntimeError("OR-Tools is not installed. Run: python -m pip install ortools")
    if solver_preference in ("auto", "ortools") and has_ortools:
        return _solve_ortools(prepared, config, strategy)
    return _solve_scipy(prepared, config, strategy)


def _objective_weights(config: ModelConfig, strategy: str) -> tuple[float, float]:
    selected = config.strategy(strategy)
    return float(selected["closure_weight"]), float(selected["ranking_weight"])


def _solve_scipy(data: dict[str, Any], config: ModelConfig, strategy: str) -> OptimizationResult:
    dates = data["dates"]
    regions = data["regions"]
    process_dates = data["process_dates"]
    soc_names = list(config.socs)
    demand = data["demand"]
    post10 = data["post10"]
    kernel = data["kernel"]
    soc_by_region = data["soc_by_region"]

    indices: dict[tuple[Any, ...], int] = {}
    cursor = 0
    for d in dates:
        for r in regions:
            indices[("x", d, r)] = cursor
            cursor += 1
    for d in dates:
        indices[("z", d)] = cursor
        cursor += 1
    for p in process_dates:
        for s in soc_names:
            indices[("o", p, s)] = cursor
            cursor += 1
    for p in process_dates:
        for r in regions:
            indices[("route", p, r)] = cursor
            cursor += 1

    n = cursor
    c = np.zeros(n)
    lower = np.zeros(n)
    upper = np.full(n, np.inf)
    integrality = np.zeros(n, dtype=int)

    network = config.raw["network"]
    demand_cfg = config.raw["demand"]
    restriction_cost = float(network["service_restriction_cost_per_order"])
    ranking_action_cost = float(network["ranking_action_cost"])
    closure_weight, ranking_weight = _objective_weights(config, strategy)
    reduction_rate = float(demand_cfg["ranking_reduction_rate"])

    for d in dates:
        for r in regions:
            idx = indices[("x", d, r)]
            upper[idx] = demand[(d, r)]
            c[idx] = -(restriction_cost + closure_weight)
        z = indices[("z", d)]
        integrality[z] = 1
        if pd.Timestamp(d).weekday() >= 5:
            upper[z] = 0
        else:
            upper[z] = 1
        ranking_volume = sum(post10[(d, r)] for r in regions) * reduction_rate
        c[z] = ranking_action_cost + ranking_volume * (ranking_weight - closure_weight)

    for p in process_dates:
        is_sunday = pd.Timestamp(p).weekday() == 6
        for s in soc_names:
            idx = indices[("o", p, s)]
            integrality[idx] = 1
            upper[idx] = 0 if is_sunday else config.socs[s].max_overtime_hours
            c[idx] = config.socs[s].overtime_cost_per_hour
        for r in regions:
            idx = indices[("route", p, r)]
            integrality[idx] = 1
            upper[idx] = config.socs[soc_by_region[r]].route_slot_limit
            c[idx] = network["route_cost"]

    rows: list[tuple[dict[int, float], float, float]] = []

    # Accepted demand after optional global ranking intervention.
    for d in dates:
        for r in regions:
            coeff = {
                indices[("x", d, r)]: 1.0,
                indices[("z", d)]: reduction_rate * post10[(d, r)],
            }
            rows.append((coeff, -np.inf, demand[(d, r)]))

    # Process capacity by SOC and route capacity by region.
    route_capacity = float(config.route_parcel_capacity)
    for p in process_dates:
        for s in soc_names:
            coeff: dict[int, float] = {}
            for d in dates:
                weight = kernel.get((d, p), 0.0)
                if weight == 0:
                    continue
                for r in regions:
                    if soc_by_region[r] == s:
                        coeff[indices[("x", d, r)]] = coeff.get(indices[("x", d, r)], 0.0) + weight
            overtime_idx = indices[("o", p, s)]
            coeff[overtime_idx] = -config.socs[s].hourly_overtime_capacity
            base = 0 if pd.Timestamp(p).weekday() == 6 else config.socs[s].base_processing_capacity
            rows.append((coeff, -np.inf, base))

        for r in regions:
            coeff = {}
            for d in dates:
                weight = kernel.get((d, p), 0.0)
                if weight:
                    coeff[indices[("x", d, r)]] = coeff.get(indices[("x", d, r)], 0.0) + weight
            coeff[indices[("route", p, r)]] = -route_capacity
            rows.append((coeff, -np.inf, 0.0))
            # Route coverage constraint.
            rows.append((
                {indices[("route", p, r)]: -1.0},
                -np.inf,
                -data["min_routes"][(p, r)],
            ))

        # Separate inbound and outbound windows have equal route-slot limits.
        for s in soc_names:
            coeff = {
                indices[("route", p, r)]: 1.0
                for r in regions
                if soc_by_region[r] == s
            }
            slot_limit = config.socs[s].route_slot_limit
            rows.append((coeff, -np.inf, slot_limit))

    A = lil_matrix((len(rows), n), dtype=float)
    lb = np.empty(len(rows))
    ub = np.empty(len(rows))
    for i, (coeffs, low, high) in enumerate(rows):
        for idx, value in coeffs.items():
            A[i, idx] = value
        lb[i] = low
        ub[i] = high

    result = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lower, upper),
        constraints=LinearConstraint(A.tocsr(), lb, ub),
        options={"time_limit": 60.0},
    )
    if not result.success or result.x is None:
        raise RuntimeError(f"Optimization failed: {result.message}")

    return _format_solution(result.x, indices, data, config, strategy, "scipy.milp")


def _solve_ortools(data: dict[str, Any], config: ModelConfig, strategy: str) -> OptimizationResult:
    from ortools.linear_solver import pywraplp

    solver = pywraplp.Solver.CreateSolver("CBC_MIXED_INTEGER_PROGRAMMING")
    if solver is None:
        raise RuntimeError("CBC solver is unavailable in this OR-Tools installation")

    dates = data["dates"]
    regions = data["regions"]
    process_dates = data["process_dates"]
    soc_names = list(config.socs)
    demand = data["demand"]
    post10 = data["post10"]
    kernel = data["kernel"]
    soc_by_region = data["soc_by_region"]
    network = config.raw["network"]
    demand_cfg = config.raw["demand"]
    reduction_rate = float(demand_cfg["ranking_reduction_rate"])

    x = {
        (d, r): solver.NumVar(0, demand[(d, r)], f"accepted_{d.date()}_{r}")
        for d in dates for r in regions
    }
    z = {}
    for d in dates:
        if pd.Timestamp(d).weekday() < 5:
            z[d] = solver.BoolVar(f"ranking_{d.date()}")
        else:
            z[d] = solver.IntVar(0, 0, f"ranking_{d.date()}")
    overtime = {
        (p, s): solver.IntVar(
            0,
            0 if pd.Timestamp(p).weekday() == 6 else config.socs[s].max_overtime_hours,
            f"overtime_{p.date()}_{s}",
        )
        for p in process_dates for s in soc_names
    }
    routes = {
        (p, r): solver.IntVar(
            0,
            config.socs[soc_by_region[r]].route_slot_limit,
            f"routes_{p.date()}_{r}",
        )
        for p in process_dates for r in regions
    }

    for d in dates:
        for r in regions:
            solver.Add(x[(d, r)] + reduction_rate * post10[(d, r)] * z[d] <= demand[(d, r)])

    route_capacity = float(config.route_parcel_capacity)
    for p in process_dates:
        for s in soc_names:
            load = solver.Sum(
                kernel.get((d, p), 0.0) * x[(d, r)]
                for d in dates for r in regions if soc_by_region[r] == s
            )
            base = 0 if pd.Timestamp(p).weekday() == 6 else config.socs[s].base_processing_capacity
            solver.Add(load <= base + config.socs[s].hourly_overtime_capacity * overtime[(p, s)])
        for r in regions:
            load = solver.Sum(kernel.get((d, p), 0.0) * x[(d, r)] for d in dates)
            solver.Add(load <= route_capacity * routes[(p, r)])
            solver.Add(routes[(p, r)] >= data["min_routes"][(p, r)])
        for s in soc_names:
            slot_limit = config.socs[s].route_slot_limit
            solver.Add(solver.Sum(routes[(p, r)] for r in regions if soc_by_region[r] == s) <= slot_limit)

    objective = solver.Objective()
    restriction_cost = float(network["service_restriction_cost_per_order"])
    ranking_action_cost = float(network["ranking_action_cost"])
    closure_weight, ranking_weight = _objective_weights(config, strategy)
    for d in dates:
        for r in regions:
            objective.SetCoefficient(x[(d, r)], -(restriction_cost + closure_weight))
        ranking_volume = sum(post10[(d, r)] for r in regions) * reduction_rate
        objective.SetCoefficient(z[d], ranking_action_cost + ranking_volume * (ranking_weight - closure_weight))
    for p in process_dates:
        for s in soc_names:
            objective.SetCoefficient(overtime[(p, s)], config.socs[s].overtime_cost_per_hour)
        for r in regions:
            objective.SetCoefficient(routes[(p, r)], network["route_cost"])
    objective.SetMinimization()

    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise RuntimeError(f"OR-Tools optimization failed with status {status}")

    # Reuse formatter with a dense vector-like accessor.
    indices: dict[tuple[Any, ...], int] = {}
    values: list[float] = []
    for d in dates:
        for r in regions:
            indices[("x", d, r)] = len(values); values.append(x[(d, r)].solution_value())
    for d in dates:
        indices[("z", d)] = len(values); values.append(z[d].solution_value())
    for p in process_dates:
        for s in soc_names:
            indices[("o", p, s)] = len(values); values.append(overtime[(p, s)].solution_value())
    for p in process_dates:
        for r in regions:
            indices[("route", p, r)] = len(values); values.append(routes[(p, r)].solution_value())

    return _format_solution(np.asarray(values), indices, data, config, strategy, "ortools-cbc")


def _format_solution(
    values: np.ndarray,
    indices: dict[tuple[Any, ...], int],
    data: dict[str, Any],
    config: ModelConfig,
    strategy: str,
    solver_name: str,
) -> OptimizationResult:
    dates = data["dates"]
    regions = data["regions"]
    process_dates = data["process_dates"]
    demand = data["demand"]
    post10 = data["post10"]
    kernel = data["kernel"]
    soc_by_region = data["soc_by_region"]
    reduction_rate = float(config.raw["demand"]["ranking_reduction_rate"])

    order_rows: list[dict[str, Any]] = []
    for d in dates:
        rank = int(round(values[indices[("z", d)]]))
        for r in regions:
            accepted = max(0.0, values[indices[("x", d, r)]])
            ranking_affected = rank * reduction_rate * post10[(d, r)]
            effective = demand[(d, r)] - ranking_affected
            closure_affected = max(0.0, effective - accepted)
            order_rows.append(
                {
                    "date": d,
                    "region": r,
                    "soc": soc_by_region[r],
                    "potential_ndd_orders": round(demand[(d, r)]),
                    "ranking_action": rank,
                    "ranking_affected_orders": round(ranking_affected),
                    "store_cap_affected_orders": round(closure_affected),
                    "accepted_ndd_orders": round(accepted),
                    "total_affected_orders": round(demand[(d, r)] - accepted),
                }
            )
    order_plan = pd.DataFrame(order_rows)

    regional_operations_rows: list[dict[str, Any]] = []
    route_capacity = float(config.route_parcel_capacity)
    for p in process_dates:
        for r in regions:
            load = sum(
                kernel.get((d, p), 0.0) * values[indices[("x", d, r)]]
                for d in dates
            )
            route_count = int(round(values[indices[("route", p, r)]]))
            minimum_routes = int(data["min_routes"][(p, r)])
            volume_required_routes = 0 if load <= 0 else math.ceil(load / route_capacity)
            available_route_capacity = route_count * route_capacity
            if minimum_routes > volume_required_routes:
                binding_constraint = "store_coverage"
            elif volume_required_routes > minimum_routes:
                binding_constraint = "parcel_volume"
            else:
                binding_constraint = "both"
            regional_operations_rows.append(
                {
                    "date": p,
                    "region": r,
                    "soc": soc_by_region[r],
                    "processing_load": round(load),
                    "routes": route_count,
                    "minimum_routes": minimum_routes,
                    "volume_required_routes": volume_required_routes,
                    "binding_route_constraint": binding_constraint,
                    "route_capacity": round(available_route_capacity),
                    "route_utilization": (
                        0.0 if available_route_capacity <= 0 else load / available_route_capacity
                    ),
                    "average_parcels_per_route": (
                        0.0 if route_count <= 0 else load / route_count
                    ),
                }
            )
    regional_operations_plan = pd.DataFrame(regional_operations_rows)

    operations_rows: list[dict[str, Any]] = []
    for p in process_dates:
        for s, soc in config.socs.items():
            soc_regions = regional_operations_plan[
                (regional_operations_plan["date"] == p)
                & (regional_operations_plan["soc"] == s)
            ]
            load = float(soc_regions["processing_load"].sum())
            overtime = int(round(values[indices[("o", p, s)]]))
            capacity = 0 if pd.Timestamp(p).weekday() == 6 else (
                soc.base_processing_capacity + soc.hourly_overtime_capacity * overtime
            )
            route_count = int(soc_regions["routes"].sum())
            route_capacity_total = route_count * route_capacity
            operations_rows.append(
                {
                    "date": p,
                    "soc": s,
                    "processing_load": round(load),
                    "processing_capacity": round(capacity),
                    "utilization": 0.0 if capacity == 0 else load / capacity,
                    "overtime_hours": overtime,
                    "routes": route_count,
                    "route_capacity": round(route_capacity_total),
                    "route_utilization": (
                        0.0 if route_capacity_total <= 0 else load / route_capacity_total
                    ),
                    "route_constraint_limit": soc.route_slot_limit,
                    "dock_route_limit": min(soc.inbound_route_slots, soc.outbound_route_slots),
                    "truck_route_limit": soc.truck_route_slots,
                    "configured_route_limit": soc.max_routes_per_day,
                    "capacity_buffer": round(capacity - load),
                }
            )
    operations_plan = pd.DataFrame(operations_rows)

    total_potential = float(order_plan["potential_ndd_orders"].sum())
    total_affected = float(order_plan["total_affected_orders"].sum())
    route_cost = float(operations_plan["routes"].sum() * config.raw["network"]["route_cost"])
    overtime_cost = float(sum(
        row.overtime_hours * config.socs[row.soc].overtime_cost_per_hour
        for row in operations_plan.itertuples(index=False)
    ))
    restriction_cost = float(
        total_affected * config.raw["network"]["service_restriction_cost_per_order"]
    )
    total_cost = route_cost + overtime_cost + restriction_cost

    # Equivalent service-closure hours; this is not a literal schedule.
    equivalent_unavailability_hours = float(
        order_plan.groupby("date")["store_cap_affected_orders"].sum().div(
            order_plan.groupby("date")["potential_ndd_orders"].sum().replace(0, np.nan)
        ).fillna(0).mul(24).sum()
    )

    summary = {
        "strategy": strategy,
        "solver": solver_name,
        "total_potential_ndd_orders": round(total_potential),
        "total_accepted_ndd_orders": int(order_plan["accepted_ndd_orders"].sum()),
        "total_affected_orders": round(total_affected),
        "affected_demand_rate": 0.0 if total_potential == 0 else total_affected / total_potential,
        "equivalent_ndd_unavailability_hours": equivalent_unavailability_hours,
        "route_cost": route_cost,
        "overtime_cost": overtime_cost,
        "service_restriction_cost_proxy": restriction_cost,
        "total_cost": total_cost,
        "ranking_action_days": int(order_plan.groupby("date")["ranking_action"].max().sum()),
        "max_soc_utilization": float(operations_plan["utilization"].max()),
    }
    return OptimizationResult(
        order_plan=order_plan,
        operations_plan=operations_plan,
        regional_operations_plan=regional_operations_plan,
        summary=summary,
    )
