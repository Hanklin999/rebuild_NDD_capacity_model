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
from rebuild_ndd_capacity_model.presentation import build_weekly_views  # noqa: E402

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
    page_title="NDD Capacity Decision Support v1.1.0",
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
            pd.read_csv(output / "regional_operations_plan.csv", parse_dates=["date"]),
            pd.read_csv(output / "simulation_runs.csv"),
            pd.read_csv(output / "history_daily.csv", parse_dates=["date"]),
        )


def region_defaults_frame(defaults: dict[str, Any]) -> pd.DataFrame:
    zh_names = {
        "Taipei-Keelung-Taoyuan": "雙北基桃",
        "Hsinchu-Miaoli": "竹竹苗",
        "Taichung-Changhua-Nantou": "中彰投",
        "Yunlin-Chiayi-Tainan": "雲嘉南",
        "Kaohsiung-Pingtung": "高高屏",
        "Yilan": "宜蘭",
    }
    return pd.DataFrame(
        [
            {
                "region": zh_names.get(item["name"], item["name"]),
                "soc": item["soc"],
                "order_share_pct": float(item["share"]) * 100,
            }
            for item in defaults["regions"]
        ]
    )


def reset_inputs() -> None:
    for key in list(st.session_state):
        if key.startswith("cfg_") or key in {
            "model_result",
            "active_config_json",
            "selected_week_start",
        }:
            del st.session_state[key]


def frame_to_csv(frame: pd.DataFrame) -> bytes:
    return frame.to_csv(index=False).encode("utf-8-sig")


def mmdd_editor(default_values: list[str], *, key: str, label: str) -> list[str]:
    st.markdown(f"**{label}**")

    # An empty Python list becomes a float64 pandas column by default. Streamlit's
    # TextColumn rejects that dtype, so explicitly create a string column even
    # when there are no preset dates (for example, additional free-shipping days).
    editor_frame = pd.DataFrame(
        {
            "日期（MM-DD）": pd.Series(
                [str(value) for value in default_values],
                dtype="string",
            )
        }
    )

    edited = st.data_editor(
        editor_frame,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        key=key,
        column_config={
            "日期（MM-DD）": st.column_config.TextColumn(
                "日期（MM-DD）",
                help="例如 11-11。按表格底部的＋可以新增日期。",
                default="",
            )
        },
    )
    values = edited["日期（MM-DD）"].dropna().astype(str).str.strip().tolist()
    return [value for value in values if value]


def input_caption(container: Any, text: str) -> None:
    container.caption(text)


def soc_parameter_panel(name: str, values: dict[str, Any], *, prefix: str) -> dict[str, Any]:
    title = "N SOC（北倉）" if name == "north" else "S SOC（南倉）"
    st.markdown(f"### {title}")
    c1, c2, c3 = st.columns(3)
    processing = c1.number_input(
        "每日基礎處理量",
        min_value=1,
        value=int(values["base_processing_capacity"]),
        step=5000,
        key=f"cfg_{prefix}_processing",
        help="不加班時，該 SOC 一天最多可處理的 NDD 包裹量。",
    )
    docks = c2.number_input(
        "Dock 數量",
        min_value=1,
        value=int(values["docks"]),
        step=1,
        key=f"cfg_{prefix}_docks",
        help="可同時讓貨車進行裝卸的碼頭數。",
    )
    trucks = c3.number_input(
        "可用貨車數",
        min_value=1,
        value=int(values["available_trucks"]),
        step=5,
        key=f"cfg_{prefix}_trucks",
        help="當日可調度的車輛總數；它會限制最多 LH 趟次。",
    )
    input_caption(c1, "模型以此數字判斷 SOC 是否會超量。")
    input_caption(c2, "Dock × 進出輪次會形成車趟上限。")
    input_caption(c3, "實際 LH Count 是模型輸出，這裡設定可用上限。")

    c4, c5, c6 = st.columns(3)
    inbound_turns = c4.number_input(
        "每日 IB 輪次",
        min_value=1,
        value=int(values["inbound_turns"]),
        step=1,
        key=f"cfg_{prefix}_ib_turns",
        help="IB = Inbound；每個 Dock 在 first-mile 收貨時段可使用幾輪。",
    )
    outbound_turns = c5.number_input(
        "每日 OB 輪次",
        min_value=1,
        value=int(values["outbound_turns"]),
        step=1,
        key=f"cfg_{prefix}_ob_turns",
        help="OB = Outbound；每個 Dock 在 last-mile 出貨時段可使用幾輪。",
    )
    routes_per_truck = c6.number_input(
        "每車每日可跑 LH 趟數",
        min_value=1,
        value=int(values["routes_per_truck_per_day"]),
        step=1,
        key=f"cfg_{prefix}_routes_per_truck",
        help="一台車一天最多能完成幾條 route。",
    )

    c7, c8, c9 = st.columns(3)
    max_routes = c7.number_input(
        "規劃 LH Count 上限",
        min_value=1,
        value=int(values["max_routes_per_day"]),
        step=5,
        key=f"cfg_{prefix}_max_routes",
        help="管理上願意開出的每日最大 route 數；模型不得超過。",
    )
    processing_hours = c8.number_input(
        "基礎分貨工時",
        min_value=1,
        value=int(values["processing_hours"]),
        step=1,
        key=f"cfg_{prefix}_processing_hours",
        help="用來換算每增加 1 小時 OT 可以增加多少處理量。",
    )
    max_overtime = c9.number_input(
        "每日最大 OT（小時）",
        min_value=0,
        value=int(values["max_overtime_hours"]),
        step=1,
        key=f"cfg_{prefix}_max_ot",
        help="模型可選擇的最大加班時數。",
    )
    overtime_cost = st.number_input(
        f"{title} 每小時 OT 成本（NT$）",
        min_value=0,
        value=int(values["overtime_cost_per_hour"]),
        step=10000,
        key=f"cfg_{prefix}_ot_cost",
        help="模型會比較加班成本與限制 NDD 的成本。",
    )

    ib_slots = int(docks * inbound_turns)
    ob_slots = int(docks * outbound_turns)
    truck_slots = int(trucks * routes_per_truck)
    effective_routes = min(ib_slots, ob_slots, truck_slots, int(max_routes))
    hourly_ot = float(processing) / float(processing_hours)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("IB 車趟上限", f"{ib_slots:,}")
    m2.metric("OB 車趟上限", f"{ob_slots:,}")
    m3.metric("貨車車趟上限", f"{truck_slots:,}")
    m4.metric("有效 LH 上限", f"{effective_routes:,}")
    st.caption(
        f"有效 LH 上限取 IB、OB、貨車與規劃上限的最小值；每增加 1 小時 OT，約增加 {hourly_ot:,.0f} 件處理量。"
    )
    return {
        "soc": name,
        "base_processing_capacity": processing,
        "docks": docks,
        "inbound_turns": inbound_turns,
        "outbound_turns": outbound_turns,
        "available_trucks": trucks,
        "routes_per_truck_per_day": routes_per_truck,
        "max_routes_per_day": max_routes,
        "processing_hours": processing_hours,
        "max_overtime_hours": max_overtime,
        "overtime_cost_per_hour": overtime_cost,
    }


def risk_badge(value: str) -> str:
    icons = {"低": "🟢 低", "中": "🟡 中", "高": "🟠 高", "極高": "🔴 極高"}
    return icons.get(str(value), str(value))


def format_daily_table(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    result = frame.copy()
    return pd.DataFrame(
        {
            "日期": result["day"],
            "潛在 NDD": result["potential_ndd_orders"].round().astype(int),
            "可承接 NDD": result["accepted_ndd_orders"].round().astype(int),
            "受影響訂單": result["affected_orders"].round().astype(int),
            "Affected rate": result["affected_demand_rate"].map(lambda x: f"{x:.1%}"),
            "全網 LH Count": result["lh_count"].round().astype(int),
            "SOC OT": result["overtime_hours"].round().astype(int),
            "風險": result["risk"].map(risk_badge),
            "Expected actions": result["expected_action"],
        }
    )


def format_soc_table(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    result = frame.copy()
    return pd.DataFrame(
        {
            "日期": result["day"],
            "SOC": result["soc_display"],
            "Expected parcel / threshold": result.apply(
                lambda x: f"{x.processing_load:,.0f} / {x.processing_capacity:,.0f}", axis=1
            ),
            "處理使用率": result["utilization"].map(lambda x: f"{x:.1%}"),
            "Capacity buffer": result["capacity_buffer"].round().astype(int),
            "LH Count / 上限": result.apply(
                lambda x: f"{int(x.routes)} / {int(x.route_constraint_limit)}", axis=1
            ),
            "LH 使用率": result["route_utilization"].map(lambda x: f"{x:.1%}"),
            "OT": result["overtime_hours"].round().astype(int),
            "風險": result["risk"].map(risk_badge),
            "Expected actions": result["expected_action"],
        }
    )


def format_region_table(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame
    result = frame.copy()
    return pd.DataFrame(
        {
            "日期": result["day"],
            "地區": result["region"],
            "SOC": result["soc_display"],
            "Expected parcel / LH capacity": result.apply(
                lambda x: f"{x.processing_load:,.0f} / {x.route_capacity:,.0f}", axis=1
            ),
            "LH Count": result["routes"].round().astype(int),
            "門市覆蓋最低 LH": result["minimum_routes"].round().astype(int),
            "包裹量最低 LH": result["volume_required_routes"].round().astype(int),
            "主要限制": result["binding_route_constraint"].map(
                {"store_coverage": "門市覆蓋", "parcel_volume": "包裹量", "both": "兩者相同", "none": "無作業"}
            ),
            "每趟平均包裹": result["average_parcels_per_route"].round().astype(int),
            "LH 使用率": result["route_utilization"].map(lambda x: f"{x:.1%}"),
            "風險": result["risk"].map(risk_badge),
            "Expected actions": result["expected_action"],
        }
    )


def main() -> None:
    defaults = load_default_config()
    demand_defaults = defaults["demand"]
    drop_defaults = defaults["seller_dropoff"]
    network_defaults = defaults["network"]
    sim_defaults = defaults["simulation"]

    st.title("🚚 NDD Capacity Decision Support")
    st.caption(
        "v1.1.1｜用 Forecasting、OR-Tools 與 Monte Carlo，把 NDD 需求轉成每日 SOC 與各地區 LH 行動建議。所有資料皆為合成或匿名重建。"
    )
    with st.expander("第一次使用？先看這三件事", expanded=False):
        st.markdown(
            """
1. **先調需求**：一般日訂單、Spike day 與 NDD 占比，決定潛在包裹量。  
2. **再調供給**：N/S SOC 的處理量、Dock、貨車與 LH 上限，決定可承接量。  
3. **最後看一週行動表**：比較 Expected parcel、threshold、LH Count、風險與建議動作。
            """
        )

    strategy_labels = {
        "lowest_cost": "最低成本",
        "balanced": "平衡方案",
        "lowest_customer_impact": "最低顧客影響",
    }
    with st.sidebar:
        st.header("執行設定")
        strategy_label = st.selectbox(
            "規劃策略",
            list(strategy_labels.values()),
            index=1,
            key="cfg_strategy_label",
            help="決定模型在成本與 NDD 可用性之間偏向哪一邊。",
        )
        strategy = next(key for key, value in strategy_labels.items() if value == strategy_label)
        st.caption("最低成本會更願意限量；最低顧客影響會更願意開 OT 與 LH。")
        forecast_days = st.slider(
            "規劃天數", 7, 28, 7, step=7, key="cfg_forecast_days",
            help="模型會預測並規劃未來幾天；結果頁以每 7 天為一週顯示。",
        )
        simulation_runs = st.slider(
            "Monte Carlo 次數", 50, 500, 200, step=50, key="cfg_simulation_runs",
            help="重複加入需求與產能波動，估計計畫失敗風險。",
        )
        with st.expander("進階：可重現設定"):
            seed = st.number_input(
                "Random seed",
                min_value=1,
                value=int(defaults["project"]["random_seed"]),
                step=1,
                key="cfg_seed",
                help="同一個 seed 會產生相同的 synthetic history，方便重現。",
            )
        run_clicked = st.button("▶ 執行規劃模型", type="primary", use_container_width=True)
        st.button("重設所有參數", use_container_width=True, on_click=reset_inputs)
        st.info("前端輸入的是限制與假設；實際 NDD 接單量、OT 與 LH Count 由最佳化模型決定。")

    demand_tab, network_tab, region_tab, cost_tab = st.tabs(
        ["① 需求與日曆", "② SOC、貨車與 LH", "③ 各地區占比", "④ 成本與風險"]
    )

    with demand_tab:
        st.subheader("一般日與 Spike day")
        c1, c2, c3 = st.columns(3)
        normal_spx_orders = c1.number_input(
            "一般日 SPX 訂單量",
            min_value=1,
            value=int(demand_defaults["normal_spx_orders"]),
            step=10000,
            key="cfg_normal_orders",
            help="SPX Normal 與 NDD 訂單合計；預設 80 萬。",
        )
        normal_ndd_share_pct = c2.slider(
            "一般日 NDD 占比（%）",
            0.0,
            100.0,
            float(demand_defaults["normal_ndd_share"]) * 100,
            1.0,
            key="cfg_normal_ndd_share",
            help="一般日有多少 SPX 訂單會選擇 NDD。",
        )
        spike_ndd_share_pct = c3.slider(
            "Spike day NDD 占比（%）",
            0.0,
            100.0,
            float(demand_defaults["spike_ndd_share"]) * 100,
            1.0,
            key="cfg_spike_ndd_share",
            help="Spike day 因其他 channel 補助，NDD 占比通常較低。",
        )
        input_caption(c1, "所有 NDD demand 都從這個量乘上 NDD 占比而來。")
        input_caption(c2, f"目前代表一般日約 {normal_spx_orders * normal_ndd_share_pct / 100:,.0f} 件潛在 NDD。")
        input_caption(c3, "此占比與 Spike 訂單量一起決定 Mega campaign 的 NDD 壓力。")

        c4, c5 = st.columns(2)
        spike_order_min = c4.number_input(
            "Spike day SPX 訂單下限",
            min_value=1,
            value=int(demand_defaults["spike_order_min"]),
            step=100000,
            key="cfg_spike_min",
            help="固定 Spike 日期會在這個範圍內抽取訂單量。",
        )
        spike_order_max = c5.number_input(
            "Spike day SPX 訂單上限",
            min_value=1,
            value=int(demand_defaults["spike_order_max"]),
            step=100000,
            key="cfg_spike_max",
            help="用來模擬 11.11、12.12 等 Mega spike。",
        )

        st.subheader("活動日曆")
        ca, cb = st.columns(2)
        with ca:
            spike_dates = mmdd_editor(
                demand_defaults["spike_dates"],
                key="cfg_spike_dates_table",
                label="Spike day 清單",
            )
            st.caption("這些日期會直接使用 Spike demand 分布，不是模型自行猜測。")
        with cb:
            weekday_zh = {"週一": 0, "週二": 1, "週三": 2, "週四": 3, "週五": 4, "週六": 5, "週日": 6}
            default_weekdays = [
                label for label, number in weekday_zh.items()
                if number in demand_defaults.get("shipping_fee_weekdays", [2, 5])
            ]
            selected_shipping_weekdays = st.multiselect(
                "固定免運活動星期",
                options=list(weekday_zh),
                default=default_weekdays,
                key="cfg_shipping_weekdays_zh",
                help="預設每週三與週六；活動日會放大一般日訂單。",
            )
            shipping_dates = mmdd_editor(
                demand_defaults.get("shipping_fee_dates", []),
                key="cfg_shipping_dates_table",
                label="額外免運日期（可留空）",
            )
            shipping_weekday_labels = [
                list(WEEKDAY_LABELS)[number] for number in [weekday_zh[label] for label in selected_shipping_weekdays]
            ]

        c6, c7, c8 = st.columns(3)
        shipping_multiplier = c6.number_input(
            "免運日訂單倍率",
            min_value=0.1,
            value=float(demand_defaults["shipping_fee_day_multiplier"]),
            step=0.05,
            key="cfg_shipping_multiplier",
            help="1.15 代表一般日訂單增加 15%；與 Spike day 不重複相乘。",
        )
        friday_multiplier = c7.number_input(
            "週五 14–23 時訂單倍率",
            min_value=0.0,
            value=float(demand_defaults["friday_14_23_multiplier"]),
            step=0.05,
            key="cfg_friday_multiplier",
            help="0.8 代表週五同時段只有平日同時段的 80%。",
        )
        ranking_reduction_pct = c8.slider(
            "Ranking 調整後 NDD 降幅（%）",
            0.0,
            100.0,
            float(demand_defaults["ranking_reduction_rate"]) * 100,
            5.0,
            key="cfg_ranking_reduction",
            help="全平台將 NDD 排到第二順位後，後續潛在 NDD 減少的比例。",
        )
        ranking_effective_hour = st.slider(
            "Ranking 生效時間",
            0,
            23,
            int(demand_defaults["ranking_effective_hour"]),
            1,
            key="cfg_ranking_hour",
            help="假設操作後一小時生效；模型以這個小時切分可被影響的訂單。",
        )

        st.subheader("賣家寄件時點")
        d1, d2, d3 = st.columns(3)
        weekday_same_day_pct = d1.slider(
            "同日晚間寄件（%）", 0.0, 100.0,
            float(drop_defaults["weekday_same_day_evening"]) * 100, 5.0,
            key="cfg_drop_same_day",
            help="訂單成立當日晚間就進入 first-mile 的比例。",
        )
        weekday_next_day_pct = d2.slider(
            "隔日日間寄件（%）", 0.0, 100.0,
            float(drop_defaults["weekday_next_day_daytime"]) * 100, 5.0,
            key="cfg_drop_next_day",
            help="隔天白天才進入 first-mile 的比例。",
        )
        weekday_deadline_pct = d3.slider(
            "接近 Deadline 才寄件（%）", 0.0, 100.0,
            float(drop_defaults["weekday_close_to_deadline"]) * 100, 5.0,
            key="cfg_drop_deadline",
            help="較晚進入物流網路、容易形成跨日 backlog 的比例。",
        )
        drop_total = weekday_same_day_pct + weekday_next_day_pct + weekday_deadline_pct
        st.progress(min(drop_total / 100.0, 1.0), text=f"平日寄件比例合計：{drop_total:.1f}%（必須為 100%）")
        d4, d5 = st.columns(2)
        saturday_voluntary_pct = d4.slider(
            "週六自主寄件（%）", 0.0, 100.0,
            float(drop_defaults["saturday_voluntary"]) * 100, 5.0,
            key="cfg_drop_sat",
            help="週六收到的 eligible parcels 中，週六晚間就寄出的比例。",
        )
        sunday_voluntary_pct = d5.slider(
            "週日自主寄件（%）", 0.0, 100.0,
            float(drop_defaults["sunday_voluntary"]) * 100, 5.0,
            key="cfg_drop_sun",
            help="週日自主寄件比例；週日 SOC 不處理，負載會順延。",
        )

    with network_tab:
        st.subheader("包裹、門市與單趟容量")
        n1, n2, n3 = st.columns(3)
        parcels_per_box = n1.number_input(
            "每物流箱平均包裹數",
            min_value=0.1,
            value=float(network_defaults["parcels_per_box"]),
            step=0.1,
            key="cfg_parcels_box",
            help="用來換算一台車可裝多少包裹。",
        )
        boxes_per_truck = n2.number_input(
            "每台車物流箱數",
            min_value=1,
            value=int(network_defaults["boxes_per_truck"]),
            step=8,
            key="cfg_boxes_truck",
            help="每趟車可裝的物流箱上限。",
        )
        active_store_rate_pct = n3.slider(
            "每日 Active store 比例（%）",
            1.0,
            100.0,
            float(network_defaults["active_store_rate"]) * 100,
            1.0,
            key="cfg_active_store_rate",
            help="當天實際有 NDD 包裹、需要被 route 覆蓋的門市比例。",
        )
        route_parcels = parcels_per_box * boxes_per_truck
        st.metric("每趟 LH 理論包裹容量", f"{route_parcels:,.0f} 件")
        st.caption("計算方式：每箱平均包裹數 × 每車物流箱數。實際可用容量會在 Monte Carlo 中加入波動。")

        n4, n5, n6 = st.columns(3)
        total_stores = n4.number_input(
            "門市總數",
            min_value=1,
            value=int(network_defaults["total_stores"]),
            step=100,
            key="cfg_total_stores",
            help="會依各區訂單占比分配門市數，並換算最低 route 覆蓋需求。",
        )
        stores_per_route_min = n5.number_input(
            "每條 route 門市數下限",
            min_value=1,
            value=int(network_defaults["stores_per_route_min"]),
            step=1,
            key="cfg_route_store_min",
            help="用於描述 route 密度；目前最佳化主要使用上限換算最低趟次。",
        )
        stores_per_route_max = n6.number_input(
            "每條 route 門市數上限",
            min_value=1,
            value=int(network_defaults["stores_per_route_max"]),
            step=1,
            key="cfg_route_store_max",
            help="門市越少，為覆蓋全部 active stores 所需的最低 LH Count 越高。",
        )

        with st.expander("進階：門市格口與取件速度"):
            s1, s2, s3 = st.columns(3)
            average_store_slots = s1.number_input(
                "平均格口／包裹空間",
                min_value=1,
                value=int(network_defaults["average_store_slots"]),
                step=50,
                key="cfg_store_slots",
            )
            average_daily_pickup = s2.number_input(
                "每店每日取件量",
                min_value=1,
                value=int(network_defaults["average_daily_pickup"]),
                step=25,
                key="cfg_daily_pickup",
            )
            average_pickup_days = s3.number_input(
                "平均取件天數",
                min_value=0.1,
                value=float(network_defaults["average_pickup_days"]),
                step=0.05,
                key="cfg_pickup_days",
            )
            implied_occupancy = average_daily_pickup * average_pickup_days / max(average_store_slots, 1)
            st.caption(
                f"依 Little's Law，平均占用約為 {average_daily_pickup * average_pickup_days:,.0f} 件，格口使用率約 {implied_occupancy:.1%}。此版本尚未把格口做成 hard constraint。"
            )

        north_tab, south_tab = st.tabs(["N SOC（北倉）", "S SOC（南倉）"])
        with north_tab:
            north_row = soc_parameter_panel("north", defaults["socs"]["north"], prefix="north")
        with south_tab:
            south_row = soc_parameter_panel("south", defaults["socs"]["south"], prefix="south")
        soc_table = pd.DataFrame([north_row, south_row])

    with region_tab:
        st.subheader("County / Region category 與訂單占比")
        st.write("每個地區要指定由 N SOC 或 S SOC 處理，且所有地區的訂單占比必須合計 100%。")
        region_table = st.data_editor(
            region_defaults_frame(defaults),
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            key="cfg_region_table",
            column_config={
                "region": st.column_config.TextColumn("地區名稱", help="例如雙北基桃、雲嘉南。"),
                "soc": st.column_config.SelectboxColumn(
                    "SOC",
                    options=["north", "south"],
                    required=True,
                    help="north = N SOC（北倉）；south = S SOC（南倉）。",
                ),
                "order_share_pct": st.column_config.NumberColumn(
                    "訂單占比（%）",
                    min_value=0.0,
                    max_value=100.0,
                    step=1.0,
                    help="同時作為 synthetic 訂單與門市分布占比。",
                ),
            },
        )
        valid_region_rows = region_table.dropna(subset=["region", "soc", "order_share_pct"])
        region_share_sum = float(valid_region_rows["order_share_pct"].sum()) if not valid_region_rows.empty else 0.0
        if abs(region_share_sum - 100.0) <= 0.01:
            st.success(f"地區占比合計：{region_share_sum:.1f}%")
        else:
            st.error(f"地區占比合計：{region_share_sum:.1f}%（必須調整為 100%）")
        if not valid_region_rows.empty:
            preview = valid_region_rows.copy()
            preview["推估門市數"] = (preview["order_share_pct"] / 100 * total_stores).round().astype(int)
            preview["推估一般日 NDD"] = (
                preview["order_share_pct"] / 100 * normal_spx_orders * normal_ndd_share_pct / 100
            ).round().astype(int)
            st.caption("以下是依目前參數即時計算的簡單預覽；正式結果仍需執行 Forecasting 與 Optimization。")
            st.dataframe(
                preview.rename(
                    columns={"region": "地區", "soc": "SOC", "order_share_pct": "訂單占比（%）"}
                ),
                use_container_width=True,
                hide_index=True,
            )

    with cost_tab:
        st.subheader("成本假設")
        k1, k2, k3 = st.columns(3)
        route_cost = k1.number_input(
            "每條 LH route 成本（NT$）",
            min_value=0,
            value=int(network_defaults["route_cost"]),
            step=500,
            key="cfg_route_cost",
            help="模型每多開一條 route，就增加這筆成本。",
        )
        restriction_cost = k2.number_input(
            "每張受影響 NDD 訂單成本（NT$）",
            min_value=0,
            value=int(network_defaults["service_restriction_cost_per_order"]),
            step=5,
            key="cfg_restriction_cost",
            help="這是 UX／服務限制的成本 proxy，不代表真實 SLA 賠償。",
        )
        ranking_action_cost = k3.number_input(
            "Ranking action 固定成本／日（NT$）",
            min_value=0,
            value=int(network_defaults["ranking_action_cost"]),
            step=500,
            key="cfg_ranking_cost",
            help="用來避免模型毫無代價地每天調整全平台 ranking。",
        )

        st.subheader("不確定性假設")
        u1, u2 = st.columns(2)
        normal_demand_cv_pct = u1.slider(
            "一般日需求 CV（%）", 0.0, 50.0,
            float(sim_defaults["normal_demand_cv"]) * 100, 1.0,
            key="cfg_normal_cv",
            help="CV 越高，代表一般日需求波動越大。",
        )
        spike_demand_cv_pct = u2.slider(
            "Spike demand CV（%）", 0.0, 50.0,
            float(sim_defaults["spike_demand_cv"]) * 100, 1.0,
            key="cfg_spike_cv",
            help="活動日通常更難預測，因此預設波動較高。",
        )
        u3, u4 = st.columns(2)
        processing_capacity_cv_pct = u3.slider(
            "SOC 處理能力 CV（%）", 0.0, 30.0,
            float(sim_defaults["processing_capacity_cv"]) * 100, 1.0,
            key="cfg_process_cv",
            help="模擬設備、人力或到貨節奏造成的處理量波動。",
        )
        route_capacity_cv_pct = u4.slider(
            "LH 單趟容量 CV（%）", 0.0, 30.0,
            float(sim_defaults["route_capacity_cv"]) * 100, 1.0,
            key="cfg_route_cv",
            help="模擬每趟車實際裝載量不完全相同。",
        )

    spike_dates_text = ", ".join(spike_dates)
    shipping_dates_text = ", ".join(shipping_dates)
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
    h1, h2 = st.columns([4, 1])
    h1.header("一週規劃結果")
    h1.caption("先看每日簡表，再下鑽到 N/S SOC 與各地區 LH Count。")
    if active_config is not None:
        h2.download_button(
            "下載情境 JSON",
            data=config_json.encode("utf-8"),
            file_name="ndd_scenario_v1.1.0.json",
            mime="application/json",
            use_container_width=True,
        )

    if validation_error:
        st.error(f"請先修正參數：{validation_error}")
    elif run_clicked or "model_result" not in st.session_state:
        try:
            with st.spinner("正在預測需求、求解每日 Capacity Plan，並執行風險模擬…"):
                st.session_state.model_result = execute(
                    config_json, strategy, forecast_days, simulation_runs, int(seed)
                )
                st.session_state.active_config_json = config_json
        except Exception as exc:
            st.exception(exc)
            st.stop()

    if "model_result" not in st.session_state:
        st.info("調整參數後，按左側 **執行規劃模型**。")
        return
    if not run_clicked and st.session_state.get("active_config_json") != config_json:
        st.warning("參數已改變；請重新執行模型，否則下方仍是上一個情境的結果。")

    (
        summary,
        forecast,
        forecast_regions,
        order_plan,
        operations,
        regional_operations,
        simulations,
        history,
    ) = st.session_state.model_result
    opt = summary["optimization"]
    sim = summary["simulation"]

    metric_cols = st.columns(6)
    metric_cols[0].metric("Affected rate", f"{opt['affected_demand_rate']:.1%}")
    metric_cols[1].metric("可承接 NDD", f"{opt['total_accepted_ndd_orders']:,.0f}")
    metric_cols[2].metric("總成本", f"NT${opt['total_cost']:,.0f}")
    metric_cols[3].metric("處理超量風險", f"{sim['processing_breach_probability']:.1%}")
    metric_cols[4].metric("P95 backlog", f"{sim['p95_end_backlog']:,.0f}")
    metric_cols[5].metric("Solver", str(opt["solver"]))

    available_dates = sorted(
        set(pd.to_datetime(order_plan["date"]).dt.normalize())
        | set(pd.to_datetime(operations["date"]).dt.normalize())
    )
    week_starts = sorted(set(date - pd.Timedelta(days=(date - min(available_dates)).days % 7) for date in available_dates))
    selected_week = st.selectbox(
        "顯示哪一週",
        options=week_starts,
        format_func=lambda x: f"{pd.Timestamp(x):%Y/%m/%d}–{(pd.Timestamp(x) + pd.Timedelta(days=6)):%m/%d}",
        key="selected_week_start",
    )
    weekly = build_weekly_views(
        order_plan,
        operations,
        regional_operations,
        start_date=selected_week,
    )

    daily_tab, soc_tab, region_result_tab, chart_tab, simulation_tab, download_tab = st.tabs(
        ["每日行動簡表", "N / S SOC", "各地區 LH Count", "趨勢圖", "風險模擬", "下載"]
    )

    with daily_tab:
        st.subheader("每日決策摘要")
        st.caption("Affected rate = 潛在 NDD 中，因 Ranking 或分區上限而未被承接的比例。")
        st.dataframe(format_daily_table(weekly.daily), use_container_width=True, hide_index=True)

    with soc_tab:
        st.subheader("N SOC / S SOC 每日 Capacity Plan")
        st.caption(
            "Expected parcel / threshold 比較預估處理量與當日可用處理門檻；LH Count / 上限比較模型建議趟次與 Dock、貨車及規劃共同限制。"
        )
        st.dataframe(format_soc_table(weekly.soc), use_container_width=True, hide_index=True)

    with region_result_tab:
        st.subheader("各地區 LH Count")
        st.caption(
            "LH Count = 當日該地區需要的 route 趟數。Expected parcel / LH capacity 用來確認安排的車趟是否有足夠裝載空間。"
        )
        st.dataframe(format_region_table(weekly.region), use_container_width=True, hide_index=True)

    with chart_tab:
        left, right = st.columns(2)
        with left:
            st.subheader("每日潛在 NDD")
            st.line_chart(forecast.set_index("date")[["potential_ndd_orders"]])
            st.subheader("各 SOC 處理使用率")
            utilization = operations.pivot(index="date", columns="soc", values="utilization")
            st.line_chart(utilization)
        with right:
            st.subheader("各地區需求組成")
            region_pivot = forecast_regions.pivot(index="date", columns="region", values="potential_ndd_orders")
            st.area_chart(region_pivot)
            st.subheader("各地區 LH Count")
            lh_pivot = regional_operations.pivot(index="date", columns="region", values="routes")
            st.line_chart(lh_pivot)

    with simulation_tab:
        st.subheader("Monte Carlo 壓力測試")
        st.caption("這不是新的最佳化結果，而是把需求與產能隨機擾動後，檢查目前計畫有多容易失敗。")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("P95 ending backlog", f"{sim['p95_end_backlog']:,.0f}")
        c2.metric("LH／Dock 超量風險", f"{sim['dock_or_route_breach_probability']:.1%}")
        c3.metric("P95 最大使用率", f"{sim['p95_max_utilization']:.1%}")
        c4.metric("平均 Affected rate", f"{sim['mean_affected_demand_rate']:.1%}")
        st.line_chart(simulations[["affected_demand_rate", "max_utilization"]].head(200))
        with st.expander("查看模擬明細"):
            st.dataframe(simulations, use_container_width=True, hide_index=True)

    with download_tab:
        st.write("可下載完整結果，進一步做 sensitivity analysis、作品集截圖或面試案例。")
        downloads = {
            "forecast_daily.csv": forecast,
            "forecast_by_region.csv": forecast_regions,
            "order_plan.csv": order_plan,
            "operations_plan.csv": operations,
            "regional_operations_plan.csv": regional_operations,
            "simulation_runs.csv": simulations,
            "history_daily.csv": history,
            "weekly_daily_actions.csv": format_daily_table(weekly.daily),
            "weekly_soc_plan.csv": format_soc_table(weekly.soc),
            "weekly_region_lh_plan.csv": format_region_table(weekly.region),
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

    with st.expander("目前情境的硬限制與模型邊界"):
        if validated is not None:
            route_limits = {
                name: {
                    "IB dock slots": soc.inbound_route_slots,
                    "OB dock slots": soc.outbound_route_slots,
                    "truck route slots": soc.truck_route_slots,
                    "configured max routes": soc.max_routes_per_day,
                    "effective LH limit": soc.route_slot_limit,
                }
                for name, soc in validated.socs.items()
            }
            st.json(route_limits)
        st.markdown(
            """
- Processing、Dock、Truck、Route capacity 都是 hard constraints，模型不允許超過。  
- Mid-mile、SLA、個別 2,400 門市 routing、免運門檻最佳化仍不在此版本範圍。  
- Expected actions 是依最佳化結果與使用率規則產生的決策提示，不是自動執行指令。  
- 所有資料、成本與規則皆為合成、匿名或重建值，不代表任何公司的正式營運數據。
            """
        )


if __name__ == "__main__":
    main()
