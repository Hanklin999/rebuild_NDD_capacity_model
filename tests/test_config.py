from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config


def test_config_and_capacity_math():
    cfg = load_config(ROOT / "config" / "default.json")
    assert abs(sum(r.share for r in cfg.regions) - 1.0) < 1e-9
    assert sum(r.store_count for r in cfg.regions) == 2400
    assert cfg.route_parcel_capacity == 1408
    assert round(cfg.socs["north"].hourly_overtime_capacity) == 23333
    assert round(cfg.socs["south"].hourly_overtime_capacity) == 8333
    assert cfg.socs["north"].route_slot_limit == 100
    assert cfg.socs["south"].route_slot_limit == 50
    assert cfg.shipping_fee_weekdays == {2, 5}
