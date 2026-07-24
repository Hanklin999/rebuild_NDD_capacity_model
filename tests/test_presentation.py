from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config
from rebuild_ndd_capacity_model.data_generator import expand_regions, generate_synthetic_history
from rebuild_ndd_capacity_model.optimization import solve_capacity_plan
from rebuild_ndd_capacity_model.presentation import build_weekly_views


def test_weekly_views_include_actions_and_risks():
    cfg = load_config(ROOT / "config" / "default.json")
    daily, _ = generate_synthetic_history("2026-07-01", 10, cfg, seed=9)
    regional = expand_regions(daily, cfg)
    result = solve_capacity_plan(regional, cfg, strategy="balanced", solver_preference="scipy")
    views = build_weekly_views(
        result.order_plan,
        result.operations_plan,
        result.regional_operations_plan,
    )
    assert len(views.daily) <= 7
    assert {"risk", "expected_action"}.issubset(views.daily.columns)
    assert {"risk", "expected_action", "soc_display"}.issubset(views.soc.columns)
    assert {"routes", "route_capacity", "risk", "expected_action"}.issubset(
        views.region.columns
    )
