from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config
from rebuild_ndd_capacity_model.data_generator import expand_regions, generate_synthetic_history
from rebuild_ndd_capacity_model.optimization import solve_capacity_plan


def test_plan_respects_capacity_and_route_constraints():
    cfg = load_config(ROOT / "config" / "default.json")
    daily, _ = generate_synthetic_history("2026-07-01", 7, cfg, seed=4)
    regional = expand_regions(daily, cfg)
    result = solve_capacity_plan(regional, cfg, strategy="balanced", solver_preference="scipy")
    ops = result.operations_plan
    assert (ops["processing_load"] <= ops["processing_capacity"] + 1).all()
    assert (ops["routes"] <= ops["route_constraint_limit"]).all()
    assert (ops["route_constraint_limit"] <= ops["dock_route_limit"]).all()
    assert (ops["route_constraint_limit"] <= ops["truck_route_limit"]).all()
    assert result.summary["affected_demand_rate"] >= 0
    regional_ops = result.regional_operations_plan
    assert (regional_ops["processing_load"] <= regional_ops["route_capacity"] + 1).all()
    assert (regional_ops["routes"] >= regional_ops["minimum_routes"]).all()
