from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config
from rebuild_ndd_capacity_model.data_generator import generate_synthetic_history


def test_synthetic_daily_hourly_totals_match():
    cfg = load_config(ROOT / "config" / "default.json")
    daily, hourly = generate_synthetic_history("2026-01-01", 20, cfg, seed=7)
    grouped = hourly.groupby("date")["potential_ndd_orders"].sum()
    expected = daily.set_index("date")["potential_ndd_orders"]
    assert grouped.equals(expected)
    assert daily.loc[daily["is_spike"], "ndd_share"].eq(0.10).all()
