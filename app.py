from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.pipeline import run_pipeline  # noqa: E402

st.set_page_config(page_title="NDD Capacity Decision Support", layout="wide")
st.title("Next-Day Delivery Capacity Decision Support")
st.caption("Synthetic planning model: forecast → optimization → uncertainty simulation")

with st.sidebar:
    st.header("Scenario")
    strategy = st.selectbox(
        "Planning strategy",
        ["lowest_cost", "balanced", "lowest_customer_impact"],
        index=1,
    )
    forecast_days = st.slider("Planning horizon (days)", 7, 28, 14)
    simulation_runs = st.slider("Monte Carlo runs", 50, 500, 200, step=50)
    seed = st.number_input("Random seed", min_value=1, value=42, step=1)
    run = st.button("Run planning model", type="primary", use_container_width=True)

@st.cache_data(show_spinner=False)
def execute(strategy: str, forecast_days: int, simulation_runs: int, seed: int):
    tmp = tempfile.mkdtemp(prefix="ndd_capacity_")
    summary = run_pipeline(
        config_path=ROOT / "config" / "default.json",
        output_dir=tmp,
        strategy=strategy,
        history_days=365,
        forecast_days=forecast_days,
        simulation_runs=simulation_runs,
        seed=seed,
    )
    output = Path(tmp)
    return (
        summary,
        pd.read_csv(output / "forecast_daily.csv", parse_dates=["date"]),
        pd.read_csv(output / "order_plan.csv", parse_dates=["date"]),
        pd.read_csv(output / "operations_plan.csv", parse_dates=["date"]),
        pd.read_csv(output / "simulation_runs.csv"),
    )

if run or "model_result" not in st.session_state:
    with st.spinner("Forecasting demand and solving the capacity plan..."):
        st.session_state.model_result = execute(strategy, forecast_days, simulation_runs, int(seed))

summary, forecast, order_plan, operations, simulations = st.session_state.model_result
opt = summary["optimization"]
sim = summary["simulation"]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Affected-demand rate", f"{opt['affected_demand_rate']:.1%}")
m2.metric("Accepted NDD orders", f"{opt['total_accepted_ndd_orders']:,.0f}")
m3.metric("Total modeled cost", f"NT${opt['total_cost']:,.0f}")
m4.metric("Processing breach risk", f"{sim['processing_breach_probability']:.1%}")

st.subheader("Demand forecast")
st.line_chart(forecast.set_index("date")[["potential_ndd_orders"]])

left, right = st.columns(2)
with left:
    st.subheader("SOC utilization")
    utilization = operations.pivot(index="date", columns="soc", values="utilization")
    st.line_chart(utilization)
with right:
    st.subheader("Operating plan")
    st.dataframe(
        operations[["date", "soc", "processing_load", "processing_capacity", "overtime_hours", "routes", "capacity_buffer"]],
        use_container_width=True,
        hide_index=True,
    )

st.subheader("Regional decision plan")
st.dataframe(order_plan, use_container_width=True, hide_index=True)

st.subheader("Monte Carlo validation")
c1, c2, c3 = st.columns(3)
c1.metric("P95 ending backlog", f"{sim['p95_end_backlog']:,.0f}")
c2.metric("Route/dock breach risk", f"{sim['dock_or_route_breach_probability']:.1%}")
c3.metric("P95 max utilization", f"{sim['p95_max_utilization']:.1%}")
st.bar_chart(simulations[["affected_demand_rate", "max_utilization"]].head(100))

with st.expander("Model notes"):
    st.markdown(
        """
- Synthetic and anonymized data only.
- Mid-mile and SLA are outside v1.0 scope.
- NDD ranking adjustment is global, available on weekdays, effective after one hour.
- The app uses OR-Tools when installed and a SciPy MILP fallback for local validation.
        """
    )
