from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.pipeline import run_pipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the NDD capacity planning pipeline")
    parser.add_argument("--config", default=str(ROOT / "config" / "default.json"))
    parser.add_argument("--output", default=str(ROOT / "outputs" / "latest"))
    parser.add_argument(
        "--strategy",
        choices=["lowest_cost", "balanced", "lowest_customer_impact"],
        default="balanced",
    )
    parser.add_argument("--history-days", type=int, default=365)
    parser.add_argument("--forecast-days", type=int, default=14)
    parser.add_argument("--simulation-runs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--solver", choices=["auto", "ortools", "scipy"], default="auto")
    args = parser.parse_args()

    summary = run_pipeline(
        config_path=args.config,
        output_dir=args.output,
        strategy=args.strategy,
        history_days=args.history_days,
        forecast_days=args.forecast_days,
        simulation_runs=args.simulation_runs,
        seed=args.seed,
        solver_preference=args.solver,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
