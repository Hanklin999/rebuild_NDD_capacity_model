from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.pipeline import run_pipeline


def test_pipeline_smoke(tmp_path):
    summary = run_pipeline(
        config_path=ROOT / "config" / "default.json",
        output_dir=tmp_path,
        history_days=90,
        forecast_days=7,
        simulation_runs=5,
        solver_preference="scipy",
    )
    assert "optimization" in summary
    assert (tmp_path / "summary.json").exists()
    assert (tmp_path / "regional_operations_plan.csv").exists()
