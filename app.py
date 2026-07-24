from __future__ import annotations

import copy
import json
import math
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from rebuild_ndd_capacity_model.config import load_config  # noqa: E402
from rebuild_ndd_capacity_model.pipeline import run_pipeline  # noqa: E402

DEFAULT_CONFIG_PATH = ROOT / "config" / "default.json"
WEEKDAY_LABELS = {
    "Monday": 0,
    "Tuesday": 1,
    "Wednesday": 2,
    "Thursday": 3,
    "Friday": 4,
    "Saturday": 5,
    "Sunday": 6,
}
DATE_PATTERN = re.compile(r"^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$")

st.set_page_config(
    page_title="NDD Capacity Decision Support v1.1",
    page_icon="🚚",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_default_config() -> dict[str, Any]:
    return json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))


def parse_mmdd_list(value: str, label: str) -> list[str]:
    items = [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()]
    invalid = [item for item in items if not DATE_PATTERN.fullmatch(item)]
    if invalid:
        raise ValueError(f"{label} must use MM-DD format. Invalid: {', '.join(invalid)}")
    return list(dict.fromkeys(items))


def pct(value: float) -> float:
    return float(value) / 100.0


def int_value(value: Any) -> int:
    return int(round(float(value)))


def float_value(value: Any) -> float:
    return float(value)


def build_config(
    defaults: dict[str, Any],
    *,
    normal_spx_orders: int,
    normal_ndd_share_pct: float,
    spike_ndd_share_pct: float,
    spike_order_min: int,
    spike_order_max: int,
    shipping_multiplier: float,
    friday_multiplier: float,
    ranking_reduction_pct: float,
    ranking_effective_hour: int,
    spike_dates_text: str,
    shipping_weekday_labels: list[str],
    shipping_dates_text: str,
    weekday_same_day_pct: float,
    weekday_next_day_pct: float,
    weekday_deadline_pct: float,
    saturday_voluntary_pct: float,
    sunday_voluntary_pct: float,
    total_stores: int,
    average_store_slots: int,
    average_daily_pickup: int,
    average_pickup_days: float,
    parcels_per_box: float,
    boxes_per_truck: int,
    stores_per_route_min: int,
    stores_per_route_max: int,
    active_store_rate_pct: float,
    route_cost: int,
    restriction_cost: int,
    ranking_action_cost: int,
    soc_table: pd.DataFrame,
    region_table: pd.DataFrame,
    normal_demand_cv_pct: float,
    spike_demand_cv_pct: float,
    processing_capacity_cv_pct: float,
    route_capacity_cv_pct: float,
    seed: int,
) -> dict[str, Any]:
    config = copy.deepcopy(defaults)
    config["project"]["version"] = "1.1.0"
    config["project"]["random_seed"] = int(seed)

    if spike_order_min > spike_order_max:
        raise ValueError("Spike order minimum cannot exceed maximum")
    if stores_per_route_min > stores_per_route_max:
        raise ValueError("Minimum stores per route cannot exceed maximum")

    spike_dates = parse_mmdd_list(spike_dates_text, "Spike dates")
    shipping_dates = parse_mmdd_list(shipping_dates_text, "Additional free-shipping dates")
    config["demand"].update(
        {
            "normal_spx_orders": int(normal_spx_orders),
            "normal_ndd_share": pct(normal_ndd_share_pct),
            "spike_ndd_share": pct(spike_ndd_share_pct),
            "spike_order_min": int(spike_order_min),
            "spike_order_max": int(spike_order_max),
            "shipping_fee_day_multiplier": float(shipping_multiplier),
            "friday_14_23_multiplier": float(friday_multiplier),
            "ranking_reduction_rate": pct(ranking_reduction_pct),
            "ranking_effective_hour": int(ranking_effective_hour),
            "spike_dates": spike_dates,
            "shipping_fee_weekdays": [WEEKDAY_LABELS[label] for label in shipping_weekday_labels],
            "shipping_fee_dates": shipping_dates,
        }
    )

    dropoff_values = [weekday_same_day_pct, weekday_next_day_pct, weekday_deadline_pct]
    if abs(sum(dropoff_values) - 100.0) > 0.01:
        raise ValueError("The three weekday seller drop-off shares must sum to 100%")
    config["seller_dropoff"].update(
        {
            "weekday_same_day_evening": pct(weekday_same_day_pct),
            "weekday_next_day_daytime": pct(weekday_next_day_pct),
            "weekday_close_to_deadline": pct(weekday_deadline_pct),
            "saturday_voluntary": pct(saturday_voluntary_pct),
            "sunday_voluntary": pct(sunday_voluntary_pct),
        }
    )

    config["network"].update(
        {
            "total_stores": int(total_stores),
            "average_store_slots": int(average_store_slots),
            "average_daily_pickup": int(average_daily_pickup),
            "average_pickup_days": float(average_pickup_days),
            "parcels_per_box": float(parcels_per_box),
            "boxes_per_truck": int(boxes_per_truck),
            "stores_per_route_min": int(stores_per_route_min),
            "stores_per_route_max": int(stores_per_route_max),
            "active_store_rate": pct(active_store_rate_pct),
            "route_cost": int(route_cost),
            "service_restriction_cost_per_order": int(restriction_cost),
            "ranking_action_cost": int(ranking_action_cost),
        }
    )

    expected_soc_columns = {
        "soc",
        "base_processing_capacity",
        "docks",
        "inbound_turns",
        "outbound_turns",
        "available_trucks",
        "routes_per_truck_per_day",
        "max_routes_per_day",
        "processing_hours",
        "max_overtime_hours",
        "overtime_cost_per_hour",
    }
    if not expected_soc_columns.issubset(soc_table.columns):
        raise ValueError("SOC parameter table is missing required columns")

    socs: dict[str, dict[str, Any]] = {}
    for row in soc_table.to_dict("records"):
        name = str(row["soc"]).strip()
        if not name:
            raise ValueError("SOC name cannot be blank")
        socs[name] = {
            "base_processing_capacity": int_value(row["base_processing_capacity"]),
            "docks": int_value(row["docks"]),
            "inbound_turns": int_value(row["inbound_turns"]),
            "outbound_turns": int_value(row["outbound_turns"]),
            "processing_hours": int_value(row["processing_hours"]),
            "max_overtime_hours": int_value(row["max_overtime_hours"]),
            "overtime_cost_per_hour": int_value(row["overtime_cost_per_hour"]),
            "available_trucks": int_value(row["available_trucks"]),
            "routes_per_truck_per_day": int_value(row["routes_per_truck_per_day"]),
            "max_routes_per_day": int_value(row["max_routes_per_day"]),
        }
    if set(socs) != {"north", "south"}:
        raise ValueError("v1.1 expects exactly two SOCs named north and south")
    config["socs"] = socs

    expected_region_columns = {"region", "soc", "order_share_pct"}
    if not expected_region_columns.issubset(region_table.columns):
        raise ValueError("Region table is missing required columns")
    clean_regions = region_table.dropna(subset=["region", "soc", "order_share_pct"]).copy()
    clean_regions["region"] = clean_regions["region"].astype(str).str.strip()
    clean_regions = clean_regions[clean_regions["region"] != ""]
    if clean_regions.empty:
        raise ValueError("At least one county/region category is required")
    if clean_regions["region"].duplicated().any():
        raise ValueError("County/region category names must be unique")
    if not set(clean_regions["soc"]).issubset(socs):
        raise ValueError("Every county/region category must map to north or south")
    share_sum = float(clean_regions["order_share_pct"].astype(float).sum())
    if abs(share_sum - 100.0) > 0.01:
        raise ValueError(f"County/region order shares must sum to 100%; current total is {share_sum:.2f}%")
    config["regions"] = [
        {
            "name": str(row["region"]),
            "soc": str(row["soc"]),
            "share": pct(float_value(row["order_share_pct"])),
        }
        for row in clean_regions.to_dict("records")
    ]

    # Fail early with a useful message when route coverage alone makes a scenario infeasible.
    route_limits = {}
    for soc_name, values in socs.items():
        route_limits[soc_name] = min(
            values["docks"] * values["inbound_turns"],
            values["docks"] * values["outbound_turns"],
            values["available_trucks"] * values["routes_per_truck_per_day"],
            values["max_routes_per_day"],
        )
    required_routes = {name: 0 for name in socs}
    for item in config["regions"]:
        region_stores = round(total_stores * item["share"])
        required_routes[item["soc"]] += math.ceil(
            region_stores * pct(active_store_rate_pct) / stores_per_route_max
        )
    infeasible = {
        name: (required_routes[name], route_limits[name])
        for name in socs
        if required_routes[name] > route_limits[name]
    }
    if infeasible:
        detail = "; ".join(
            f"{name}: requires at least {needed} routes but limit is {limit}"
            for name, (needed, limit) in infeasible.items()
        )
        raise ValueError(f"Route coverage is infeasible — {detail}")

    config["simulation"].update(
        {
            "normal_demand_cv": pct(normal_demand_cv_pct),
            "spike_demand_cv": pct(spike_demand_cv_pct),
            "processing_capacity_cv": pct(processing_capacity_cv_pct),
            "route_capacity_cv": pct(route_capacity_cv_pct),
        }
    )
    return config


@st.cache_data(show_spinner=False)
def execute(
    config_json: str,
    strategy: str,
    forecast_days: int,
    simulation_runs: int,
    seed: int,
):
    with tempfile.TemporaryDirectory(prefix="ndd_capacity_") as tmp:
        output = Path(tmp) / "outputs"
        config_path = Path(tmp) / "scenario.json"
        config_path.write_text(config_json, encoding="utf-8")
        summary = run_pipeline(
            config_path=config_path,
            output_dir=output,
            strategy=strategy,
            history_days=365,
            forecast_days=forecast_days,
            simulation_runs=simulation_runs,
            seed=seed,
        )
        return (
            summary,
            pd.read_csv(output / "forecast_daily.csv", parse_dates=["date"]),
            pd.read_csv(output / "forecast_by_region.csv", parse_dates=["date"]),
            pd.read_csv(output / "order_plan.csv", parse_dates=["date"]),
            pd.read_csv(output / "operations_plan.csv", parse_dates=["date"]),
            pd.read_csv(output / "simulation_runs.csv"),
            pd.read_csv(output / "history_daily.csv", parse_dates=["date"]),
        )


def soc_defaults_frame(defaults: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for name, values in defaults["socs"].items():
        rows.append({"soc": name, **values})
    return pd.DataFrame(rows)


def region_defaults_frame(defaults: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "region": item["name"],
                "soc": item["soc"],
                "order_share_pct": float(item["share"]) * 100,
            }
            for item in defaults["regions"]
        ]
    )


def reset_inputs() -> None:
    for key in list(st.session_state):
        if key.startswith("cfg_") or key in {"model_result", "active_config_json"}:
            del st.session_state[key]


def frame_to_csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8-sig")


def main() -> None:
    defaults = load_default_config()

    st.title("🚚 Next-Day Delivery Capacity Decision Support")
    st.caption(
        "v1.1 · Forecasting → OR-Tools optimization → Monte Carlo validation · synthetic and anonymized data"
    )

    with st.sidebar:
        st.header("Run settings")
        strategy = st.selectbox(
            "Planning strategy",
            ["lowest_cost", "balanced", "lowest_customer_impact"],
            index=1,
            key="cfg_strategy",
            help="Changes the relative priority of cost versus NDD availability.",
        )
        forecast_days = st.slider(
            "Planning horizon (days)", 7, 28, 14, key="cfg_forecast_days"
        )
        simulation_runs = st.slider(
            "Monte Carlo runs", 50, 500, 200, step=50, key="cfg_simulation_runs"
        )
        seed = st.number_input(
            "Random seed", min_value=1, value=int(defaults["project"]["random_seed"]), step=1, key="cfg_seed"
        )
        run_clicked = st.button(
            "Run planning model", type="primary", use_container_width=True
        )
        st.button("Reset all parameters", use_container_width=True, on_click=reset_inputs)
        st.info("Actual route count is an optimization output. The parameter panel sets its maximum feasible limits.")

    demand_tab, network_tab, regions_tab, risk_tab = st.tabs(
        ["Demand & calendar", "Network & SOC", "County / region mix", "Costs & uncertainty"]
    )

    demand_defaults = defaults["demand"]
    drop_defaults = defaults["seller_dropoff"]
    network_defaults = defaults["network"]
    sim_defaults = defaults["simulation"]

    with demand_tab:
        st.subheader("Demand assumptions")
        c1, c2, c3 = st.columns(3)
        normal_spx_orders = c1.number_input(
            "Normal-day SPX orders",
            min_value=1,
            value=int(demand_defaults["normal_spx_orders"]),
            step=10000,
            key="cfg_normal_orders",
        )
        normal_ndd_share_pct = c2.number_input(
            "Normal-day NDD share (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(demand_defaults["normal_ndd_share"]) * 100,
            step=1.0,
            key="cfg_normal_ndd_share",
        )
        spike_ndd_share_pct = c3.number_input(
            "Spike-day NDD share (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(demand_defaults["spike_ndd_share"]) * 100,
            step=1.0,
            key="cfg_spike_ndd_share",
        )
        c4, c5, c6 = st.columns(3)
        spike_order_min = c4.number_input(
            "Spike-day SPX orders: minimum",
            min_value=1,
            value=int(demand_defaults["spike_order_min"]),
            step=100000,
            key="cfg_spike_min",
        )
        spike_order_max = c5.number_input(
            "Spike-day SPX orders: maximum",
            min_value=1,
            value=int(demand_defaults["spike_order_max"]),
            step=100000,
            key="cfg_spike_max",
        )
        shipping_multiplier = c6.number_input(
            "Free-shipping-day order multiplier",
            min_value=0.1,
            value=float(demand_defaults["shipping_fee_day_multiplier"]),
            step=0.05,
            key="cfg_shipping_multiplier",
            help="Does not stack on spike days.",
        )
        c7, c8, c9 = st.columns(3)
        friday_multiplier = c7.number_input(
            "Friday 14:00–23:00 multiplier",
            min_value=0.0,
            value=float(demand_defaults["friday_14_23_multiplier"]),
            step=0.05,
            key="cfg_friday_multiplier",
        )
        ranking_reduction_pct = c8.number_input(
            "Ranking action NDD reduction (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(demand_defaults["ranking_reduction_rate"]) * 100,
            step=5.0,
            key="cfg_ranking_reduction",
        )
        ranking_effective_hour = c9.number_input(
            "Ranking effective hour",
            min_value=0,
            max_value=23,
            value=int(demand_defaults["ranking_effective_hour"]),
            step=1,
            key="cfg_ranking_hour",
        )

        st.subheader("Calendar controls")
        col_a, col_b = st.columns(2)
        spike_dates_text = col_a.text_area(
            "Spike-day list (MM-DD, comma separated)",
            value=", ".join(demand_defaults["spike_dates"]),
            height=110,
            key="cfg_spike_dates",
        )
        default_weekday_labels = [
            name for name, number in WEEKDAY_LABELS.items()
            if number in demand_defaults.get("shipping_fee_weekdays", [2, 5])
        ]
        shipping_weekday_labels = col_b.multiselect(
            "Recurring free-shipping weekdays",
            options=list(WEEKDAY_LABELS),
            default=default_weekday_labels,
            key="cfg_shipping_weekdays",
        )
        shipping_dates_text = col_b.text_area(
            "Additional free-shipping dates (MM-DD, optional)",
            value=", ".join(demand_defaults.get("shipping_fee_dates", [])),
            height=70,
            key="cfg_shipping_dates",
        )

        st.subheader("Seller drop-off behavior")
        d1, d2, d3 = st.columns(3)
        weekday_same_day_pct = d1.number_input(
            "Same-day evening (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(drop_defaults["weekday_same_day_evening"]) * 100,
            step=5.0,
            key="cfg_drop_same_day",
        )
        weekday_next_day_pct = d2.number_input(
            "Next-day daytime (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(drop_defaults["weekday_next_day_daytime"]) * 100,
            step=5.0,
            key="cfg_drop_next_day",
        )
        weekday_deadline_pct = d3.number_input(
            "Close to deadline (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(drop_defaults["weekday_close_to_deadline"]) * 100,
            step=5.0,
            key="cfg_drop_deadline",
        )
        d4, d5 = st.columns(2)
        saturday_voluntary_pct = d4.number_input(
            "Saturday voluntary drop-off (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(drop_defaults["saturday_voluntary"]) * 100,
            step=5.0,
            key="cfg_drop_sat",
        )
        sunday_voluntary_pct = d5.number_input(
            "Sunday voluntary drop-off (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(drop_defaults["sunday_voluntary"]) * 100,
            step=5.0,
            key="cfg_drop_sun",
        )
        st.caption(
            f"Weekday drop-off total: {weekday_same_day_pct + weekday_next_day_pct + weekday_deadline_pct:.1f}%"
        )

    with network_tab:
        st.subheader("Store and truck assumptions")
        n1, n2, n3, n4 = st.columns(4)
        total_stores = n1.number_input(
            "Total stores", min_value=1, value=int(network_defaults["total_stores"]), step=100, key="cfg_total_stores"
        )
        average_store_slots = n2.number_input(
            "Average parcel slots/store", min_value=1, value=int(network_defaults["average_store_slots"]), step=50, key="cfg_store_slots"
        )
        average_daily_pickup = n3.number_input(
            "Average daily pickup/store", min_value=1, value=int(network_defaults["average_daily_pickup"]), step=25, key="cfg_daily_pickup"
        )
        average_pickup_days = n4.number_input(
            "Average pickup days", min_value=0.1, value=float(network_defaults["average_pickup_days"]), step=0.05, key="cfg_pickup_days"
        )
        n5, n6, n7, n8 = st.columns(4)
        parcels_per_box = n5.number_input(
            "Parcels per logistics box", min_value=0.1, value=float(network_defaults["parcels_per_box"]), step=0.1, key="cfg_parcels_box"
        )
        boxes_per_truck = n6.number_input(
            "Boxes per truck", min_value=1, value=int(network_defaults["boxes_per_truck"]), step=8, key="cfg_boxes_truck"
        )
        stores_per_route_min = n7.number_input(
            "Stores per route: minimum", min_value=1, value=int(network_defaults["stores_per_route_min"]), step=1, key="cfg_route_store_min"
        )
        stores_per_route_max = n8.number_input(
            "Stores per route: maximum", min_value=1, value=int(network_defaults["stores_per_route_max"]), step=1, key="cfg_route_store_max"
        )
        active_store_rate_pct = st.slider(
            "Active store rate (%)",
            1.0,
            100.0,
            float(network_defaults["active_store_rate"]) * 100,
            1.0,
            key="cfg_active_store_rate",
        )
        implied_occupancy = average_daily_pickup * average_pickup_days / max(average_store_slots, 1)
        st.caption(
            f"Truck parcel capacity: {boxes_per_truck * parcels_per_box:,.0f} · Implied average store occupancy: {implied_occupancy:.1%}"
        )

        st.subheader("SOC capacity, dock, truck, and route limits")
        st.write(
            "`available_trucks × routes_per_truck_per_day` and `max_routes_per_day` are both enforced. "
            "The effective route limit is the minimum of inbound dock slots, outbound dock slots, truck slots, and the configured route cap."
        )
        soc_table = st.data_editor(
            soc_defaults_frame(defaults),
            key="cfg_soc_table",
            use_container_width=True,
            hide_index=True,
            disabled=["soc"],
            num_rows="fixed",
            column_config={
                "soc": st.column_config.TextColumn("SOC"),
                "base_processing_capacity": st.column_config.NumberColumn("Base processing capacity", min_value=1, step=1000),
                "docks": st.column_config.NumberColumn("Dock count", min_value=1, step=1),
                "inbound_turns": st.column_config.NumberColumn("Inbound turns", min_value=1, step=1),
                "outbound_turns": st.column_config.NumberColumn("Outbound turns", min_value=1, step=1),
                "available_trucks": st.column_config.NumberColumn("Truck count", min_value=1, step=1),
                "routes_per_truck_per_day": st.column_config.NumberColumn("Routes/truck/day", min_value=1, step=1),
                "max_routes_per_day": st.column_config.NumberColumn("Max routes/day", min_value=1, step=1),
                "processing_hours": st.column_config.NumberColumn("Processing hours", min_value=1, step=1),
                "max_overtime_hours": st.column_config.NumberColumn("Max overtime hours", min_value=0, step=1),
                "overtime_cost_per_hour": st.column_config.NumberColumn("OT cost/hour (NT$)", min_value=0, step=10000),
            },
        )
        limit_preview = soc_table.copy()
        limit_preview["inbound_dock_slots"] = limit_preview["docks"] * limit_preview["inbound_turns"]
        limit_preview["outbound_dock_slots"] = limit_preview["docks"] * limit_preview["outbound_turns"]
        limit_preview["truck_route_slots"] = limit_preview["available_trucks"] * limit_preview["routes_per_truck_per_day"]
        limit_preview["effective_route_limit"] = limit_preview[
            ["inbound_dock_slots", "outbound_dock_slots", "truck_route_slots", "max_routes_per_day"]
        ].min(axis=1)
        st.dataframe(
            limit_preview[["soc", "inbound_dock_slots", "outbound_dock_slots", "truck_route_slots", "max_routes_per_day", "effective_route_limit"]],
            use_container_width=True,
            hide_index=True,
        )

    with regions_tab:
        st.subheader("County / region category and order share")
        st.write(
            "Edit the category name, North/South SOC mapping, and share of NDD orders. "
            "In v1.1 the same share is also used to allocate store counts. Total order share must equal 100%."
        )
        region_table = st.data_editor(
            region_defaults_frame(defaults),
            key="cfg_region_table",
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            column_config={
                "region": st.column_config.TextColumn("County / region category", required=True),
                "soc": st.column_config.SelectboxColumn("SOC", options=["north", "south"], required=True),
                "order_share_pct": st.column_config.NumberColumn("Order share (%)", min_value=0.0, max_value=100.0, step=1.0, required=True),
            },
        )
        current_share = pd.to_numeric(region_table.get("order_share_pct", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()
        st.metric("Current order-share total", f"{current_share:.2f}%", delta=f"{current_share - 100:.2f}% vs required")

    with risk_tab:
        st.subheader("Cost assumptions")
        k1, k2, k3 = st.columns(3)
        route_cost = k1.number_input(
            "Truck fixed cost per route (NT$)", min_value=0, value=int(network_defaults["route_cost"]), step=500, key="cfg_route_cost"
        )
        restriction_cost = k2.number_input(
            "Service-restriction cost proxy/order (NT$)", min_value=0, value=int(network_defaults["service_restriction_cost_per_order"]), step=5, key="cfg_restriction_cost"
        )
        ranking_action_cost = k3.number_input(
            "Ranking action fixed cost/day (NT$)", min_value=0, value=int(network_defaults["ranking_action_cost"]), step=500, key="cfg_ranking_cost"
        )

        st.subheader("Uncertainty assumptions")
        u1, u2, u3, u4 = st.columns(4)
        normal_demand_cv_pct = u1.number_input(
            "Normal demand CV (%)", min_value=0.0, value=float(sim_defaults["normal_demand_cv"]) * 100, step=1.0, key="cfg_normal_cv"
        )
        spike_demand_cv_pct = u2.number_input(
            "Spike demand CV (%)", min_value=0.0, value=float(sim_defaults["spike_demand_cv"]) * 100, step=1.0, key="cfg_spike_cv"
        )
        processing_capacity_cv_pct = u3.number_input(
            "Processing capacity CV (%)", min_value=0.0, value=float(sim_defaults["processing_capacity_cv"]) * 100, step=1.0, key="cfg_process_cv"
        )
        route_capacity_cv_pct = u4.number_input(
            "Route capacity CV (%)", min_value=0.0, value=float(sim_defaults["route_capacity_cv"]) * 100, step=1.0, key="cfg_route_cv"
        )

    try:
        active_config = build_config(
            defaults,
            normal_spx_orders=int(normal_spx_orders),
            normal_ndd_share_pct=float(normal_ndd_share_pct),
            spike_ndd_share_pct=float(spike_ndd_share_pct),
            spike_order_min=int(spike_order_min),
            spike_order_max=int(spike_order_max),
            shipping_multiplier=float(shipping_multiplier),
            friday_multiplier=float(friday_multiplier),
            ranking_reduction_pct=float(ranking_reduction_pct),
            ranking_effective_hour=int(ranking_effective_hour),
            spike_dates_text=spike_dates_text,
            shipping_weekday_labels=shipping_weekday_labels,
            shipping_dates_text=shipping_dates_text,
            weekday_same_day_pct=float(weekday_same_day_pct),
            weekday_next_day_pct=float(weekday_next_day_pct),
            weekday_deadline_pct=float(weekday_deadline_pct),
            saturday_voluntary_pct=float(saturday_voluntary_pct),
            sunday_voluntary_pct=float(sunday_voluntary_pct),
            total_stores=int(total_stores),
            average_store_slots=int(average_store_slots),
            average_daily_pickup=int(average_daily_pickup),
            average_pickup_days=float(average_pickup_days),
            parcels_per_box=float(parcels_per_box),
            boxes_per_truck=int(boxes_per_truck),
            stores_per_route_min=int(stores_per_route_min),
            stores_per_route_max=int(stores_per_route_max),
            active_store_rate_pct=float(active_store_rate_pct),
            route_cost=int(route_cost),
            restriction_cost=int(restriction_cost),
            ranking_action_cost=int(ranking_action_cost),
            soc_table=soc_table,
            region_table=region_table,
            normal_demand_cv_pct=float(normal_demand_cv_pct),
            spike_demand_cv_pct=float(spike_demand_cv_pct),
            processing_capacity_cv_pct=float(processing_capacity_cv_pct),
            route_capacity_cv_pct=float(route_capacity_cv_pct),
            seed=int(seed),
        )
        config_json = json.dumps(active_config, ensure_ascii=False, sort_keys=True, indent=2)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as check_file:
            check_file.write(config_json)
            check_path = check_file.name
        try:
            validated = load_config(check_path)
        finally:
            Path(check_path).unlink(missing_ok=True)
        validation_error = None
    except (ValueError, TypeError) as exc:
        active_config = None
        config_json = ""
        validated = None
        validation_error = str(exc)

    st.divider()
    result_header, config_download_col = st.columns([4, 1])
    result_header.subheader("Planning results")
    if active_config is not None:
        config_download_col.download_button(
            "Download scenario JSON",
            data=config_json.encode("utf-8"),
            file_name="ndd_scenario_v1.1.json",
            mime="application/json",
            use_container_width=True,
        )

    if validation_error:
        st.error(f"Fix the parameter configuration before running: {validation_error}")
    elif run_clicked or "model_result" not in st.session_state:
        try:
            with st.spinner("Forecasting demand, solving the capacity plan, and running uncertainty simulation..."):
                st.session_state.model_result = execute(
                    config_json,
                    strategy,
                    forecast_days,
                    simulation_runs,
                    int(seed),
                )
                st.session_state.active_config_json = config_json
        except Exception as exc:  # Streamlit should surface a useful model failure instead of a blank page.
            st.exception(exc)
            st.stop()

    if "model_result" not in st.session_state:
        st.info("Configure the scenario and click **Run planning model**.")
        return

    if not run_clicked and st.session_state.get("active_config_json") != config_json:
        st.warning("Parameters have changed. Click **Run planning model** to refresh the results below.")

    summary, forecast, forecast_regions, order_plan, operations, simulations, history = st.session_state.model_result
    opt = summary["optimization"]
    sim = summary["simulation"]

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Affected-demand rate", f"{opt['affected_demand_rate']:.1%}")
    m2.metric("Accepted NDD orders", f"{opt['total_accepted_ndd_orders']:,.0f}")
    m3.metric("Modeled cost", f"NT${opt['total_cost']:,.0f}")
    m4.metric("Processing breach risk", f"{sim['processing_breach_probability']:.1%}")
    m5.metric("Solver", str(opt["solver"]))

    overview_tab, plan_tab, simulation_tab, downloads_tab = st.tabs(
        ["Overview", "Decision plan", "Simulation", "Downloads"]
    )

    with overview_tab:
        st.subheader("Demand forecast")
        st.line_chart(forecast.set_index("date")[["potential_ndd_orders"]])
        left, right = st.columns(2)
        with left:
            st.subheader("SOC utilization")
            utilization = operations.pivot(index="date", columns="soc", values="utilization")
            st.line_chart(utilization)
        with right:
            st.subheader("Regional forecast mix")
            region_pivot = forecast_regions.pivot(index="date", columns="region", values="potential_ndd_orders")
            st.area_chart(region_pivot)

        st.subheader("Capacity and route plan")
        capacity_columns = [
            "date",
            "soc",
            "processing_load",
            "processing_capacity",
            "utilization",
            "overtime_hours",
            "routes",
            "route_constraint_limit",
            "capacity_buffer",
        ]
        st.dataframe(operations[capacity_columns], use_container_width=True, hide_index=True)

    with plan_tab:
        st.subheader("Regional decision plan")
        st.dataframe(order_plan, use_container_width=True, hide_index=True)
        p1, p2, p3 = st.columns(3)
        p1.metric("Equivalent NDD unavailability hours", f"{opt['equivalent_ndd_unavailability_hours']:.1f}")
        p2.metric("Ranking-action days", f"{opt['ranking_action_days']}")
        p3.metric("Maximum SOC utilization", f"{opt['max_soc_utilization']:.1%}")

    with simulation_tab:
        st.subheader("Monte Carlo validation")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("P95 ending backlog", f"{sim['p95_end_backlog']:,.0f}")
        c2.metric("Route/dock breach risk", f"{sim['dock_or_route_breach_probability']:.1%}")
        c3.metric("P95 max utilization", f"{sim['p95_max_utilization']:.1%}")
        c4.metric("Mean affected-demand rate", f"{sim['mean_affected_demand_rate']:.1%}")
        chart_data = simulations[["affected_demand_rate", "max_utilization"]].head(200)
        st.line_chart(chart_data)
        st.dataframe(simulations, use_container_width=True, hide_index=True)

    with downloads_tab:
        st.write("Download model outputs for analysis or portfolio documentation.")
        downloads = {
            "forecast_daily.csv": forecast,
            "forecast_by_region.csv": forecast_regions,
            "order_plan.csv": order_plan,
            "operations_plan.csv": operations,
            "simulation_runs.csv": simulations,
            "history_daily.csv": history,
        }
        cols = st.columns(3)
        for idx, (filename, frame) in enumerate(downloads.items()):
            cols[idx % 3].download_button(
                filename,
                data=frame_to_csv(frame),
                file_name=filename,
                mime="text/csv",
                use_container_width=True,
            )

    with st.expander("Active scenario and model notes"):
        if validated is not None:
            route_limits = {
                name: {
                    "inbound_dock_slots": soc.inbound_route_slots,
                    "outbound_dock_slots": soc.outbound_route_slots,
                    "truck_route_slots": soc.truck_route_slots,
                    "configured_max_routes": soc.max_routes_per_day,
                    "effective_route_limit": soc.route_slot_limit,
                }
                for name, soc in validated.socs.items()
            }
            st.json(route_limits)
        st.markdown(
            """
- All values are synthetic, reconstructed, or anonymized.
- Mid-mile, SLA, and free-shipping-threshold optimization remain outside scope.
- Spike-day and free-shipping-day effects do not stack.
- Global ranking adjustment is available on weekdays and affects orders after the configured effective hour.
- Actual route count is decided by the mixed-integer optimizer; frontend route inputs define hard upper limits.
            """
        )


if __name__ == "__main__":
    main()
