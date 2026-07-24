import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config
from rebuild_ndd_capacity_model.data_generator import generate_synthetic_history


def test_configurable_shipping_fee_calendar(tmp_path):
    raw = json.loads((ROOT / "config" / "default.json").read_text(encoding="utf-8"))
    raw["demand"]["shipping_fee_weekdays"] = [0]
    raw["demand"]["shipping_fee_dates"] = ["01-03"]
    config_path = tmp_path / "scenario.json"
    config_path.write_text(json.dumps(raw), encoding="utf-8")
    cfg = load_config(config_path)

    daily, _ = generate_synthetic_history("2027-01-01", 4, cfg, seed=3)
    flags = daily.set_index(daily["date"].dt.strftime("%m-%d"))["is_shipping_fee_day"].to_dict()
    assert flags["01-03"] is True
    # 2027-01-04 is Monday.
    assert flags["01-04"] is True
