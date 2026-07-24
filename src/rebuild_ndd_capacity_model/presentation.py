from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


RISK_ORDER = {"低": 0, "中": 1, "高": 2, "極高": 3}
WEEKDAY_ZH = {0: "一", 1: "二", 2: "三", 3: "四", 4: "五", 5: "六", 6: "日"}
SOC_ZH = {"north": "N SOC（北倉）", "south": "S SOC（南倉）"}


@dataclass(frozen=True)
class WeeklyViews:
    daily: pd.DataFrame
    soc: pd.DataFrame
    region: pd.DataFrame
    start_date: pd.Timestamp
    end_date: pd.Timestamp


def _normalize_dates(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result["date"] = pd.to_datetime(result["date"]).dt.normalize()
    return result


def _date_label(value: pd.Timestamp) -> str:
    ts = pd.Timestamp(value)
    return f"{ts:%m/%d}（{WEEKDAY_ZH[ts.weekday()]}）"


def _soc_risk(row: pd.Series) -> str:
    date = pd.Timestamp(row["date"])
    if date.weekday() == 6:
        return "中"
    capacity = float(row.get("processing_capacity", 0))
    utilization = float(row.get("utilization", 0))
    route_utilization = float(row.get("route_utilization", 0))
    buffer = float(row.get("capacity_buffer", 0))
    overtime = float(row.get("overtime_hours", 0))
    if capacity <= 0 and float(row.get("processing_load", 0)) > 0:
        return "極高"
    if utilization >= 0.98 or route_utilization >= 0.98 or buffer < 0:
        return "極高"
    if utilization >= 0.90 or route_utilization >= 0.90:
        return "高"
    if utilization >= 0.80 or route_utilization >= 0.80 or overtime > 0:
        return "中"
    return "低"


def _soc_action(row: pd.Series) -> str:
    date = pd.Timestamp(row["date"])
    capacity = float(row.get("processing_capacity", 0))
    utilization = float(row.get("utilization", 0))
    route_utilization = float(row.get("route_utilization", 0))
    overtime = int(row.get("overtime_hours", 0))
    if date.weekday() == 6 and capacity <= 0:
        return "週日不處理；確認包裹順延至下一工作日"
    actions: list[str] = []
    if overtime > 0:
        actions.append(f"安排 OT {overtime} 小時")
    if utilization >= 0.98:
        actions.append("立即啟動 NDD 限量／確認 Ranking 調整")
    elif utilization >= 0.90:
        actions.append("預先確認人力與分貨產能")
    if route_utilization >= 0.95:
        actions.append("確認 LH 車源與裝載率")
    elif route_utilization >= 0.85:
        actions.append("監控 LH 趟次")
    return "；".join(actions) if actions else "維持基準配置，例行監控"


def _region_risk(row: pd.Series) -> str:
    if pd.Timestamp(row["date"]).weekday() == 6:
        return "中"
    utilization = float(row.get("route_utilization", 0))
    if utilization >= 0.98:
        return "極高"
    if utilization >= 0.90:
        return "高"
    if utilization >= 0.80:
        return "中"
    return "低"


def _region_action(row: pd.Series) -> str:
    date = pd.Timestamp(row["date"])
    routes = int(row.get("routes", 0))
    minimum = int(row.get("minimum_routes", 0))
    utilization = float(row.get("route_utilization", 0))
    if date.weekday() == 6 and routes == 0:
        return "無 LH；包裹順延"
    if utilization >= 0.98:
        return "優先增加／確認 LH；必要時下修該區 NDD cap"
    if utilization >= 0.90:
        return "確認車輛到位與裝載；保留臨時限量方案"
    if routes <= minimum:
        return "維持最低覆蓋趟次，監控到倉量"
    return "維持模型建議 LH Count"


def _daily_risk(row: pd.Series) -> str:
    affected_rate = float(row.get("affected_demand_rate", 0))
    max_utilization = float(row.get("max_soc_utilization", 0))
    if affected_rate >= 0.10 or max_utilization >= 0.98:
        return "極高"
    if affected_rate >= 0.05 or max_utilization >= 0.90:
        return "高"
    if affected_rate > 0 or max_utilization >= 0.80 or float(row.get("overtime_hours", 0)) > 0:
        return "中"
    return "低"


def _daily_action(row: pd.Series) -> str:
    actions: list[str] = []
    if pd.Timestamp(row["date"]).weekday() == 6:
        actions.append("週日 SOC 不處理；確認週一 backlog 與預先限量")
    if int(row.get("ranking_action", 0)) == 1:
        actions.append("全平台 NDD 排名調至第二順位")
    affected_rate = float(row.get("affected_demand_rate", 0))
    if affected_rate >= 0.05:
        actions.append("分區設定 NDD cap")
    elif affected_rate > 0:
        actions.append("小幅分區限量")
    if float(row.get("overtime_hours", 0)) > 0:
        actions.append("安排 SOC 加班")
    if float(row.get("max_soc_utilization", 0)) >= 0.90:
        actions.append("高頻監控到倉量與 LH")
    return "；".join(actions) if actions else "維持正常服務"


def build_weekly_views(
    order_plan: pd.DataFrame,
    operations_plan: pd.DataFrame,
    regional_operations_plan: pd.DataFrame,
    *,
    start_date: str | pd.Timestamp | None = None,
) -> WeeklyViews:
    orders = _normalize_dates(order_plan)
    operations = _normalize_dates(operations_plan)
    regional = _normalize_dates(regional_operations_plan)

    all_dates = pd.concat(
        [orders[["date"]], operations[["date"]], regional[["date"]]], ignore_index=True
    )["date"].dropna()
    if all_dates.empty:
        raise ValueError("No planning dates are available")
    start = pd.Timestamp(start_date).normalize() if start_date is not None else all_dates.min()
    end = start + pd.Timedelta(days=6)

    orders_week = orders[(orders["date"] >= start) & (orders["date"] <= end)]
    ops_week = operations[(operations["date"] >= start) & (operations["date"] <= end)]
    region_week = regional[(regional["date"] >= start) & (regional["date"] <= end)]

    daily = (
        orders_week.groupby("date", as_index=False)
        .agg(
            potential_ndd_orders=("potential_ndd_orders", "sum"),
            accepted_ndd_orders=("accepted_ndd_orders", "sum"),
            affected_orders=("total_affected_orders", "sum"),
            ranking_action=("ranking_action", "max"),
        )
    )
    daily["affected_demand_rate"] = (
        daily["affected_orders"] / daily["potential_ndd_orders"].replace(0, pd.NA)
    ).fillna(0.0)
    if not ops_week.empty:
        ops_daily = (
            ops_week.groupby("date", as_index=False)
            .agg(
                max_soc_utilization=("utilization", "max"),
                overtime_hours=("overtime_hours", "sum"),
                lh_count=("routes", "sum"),
            )
        )
        daily = daily.merge(ops_daily, on="date", how="left")
    for col in ["max_soc_utilization", "overtime_hours", "lh_count"]:
        if col not in daily:
            daily[col] = 0
        daily[col] = daily[col].fillna(0)
    daily["risk"] = daily.apply(_daily_risk, axis=1)
    daily["expected_action"] = daily.apply(_daily_action, axis=1)
    daily["day"] = daily["date"].map(_date_label)

    week_dates = pd.date_range(start, end, freq="D")

    soc = ops_week.copy()
    soc_names = sorted(operations["soc"].dropna().unique())
    soc_grid = pd.MultiIndex.from_product([week_dates, soc_names], names=["date", "soc"]).to_frame(index=False)
    soc = soc_grid.merge(soc, on=["date", "soc"], how="left")
    soc_numeric_defaults = {
        "processing_load": 0,
        "processing_capacity": 0,
        "utilization": 0.0,
        "overtime_hours": 0,
        "routes": 0,
        "route_capacity": 0,
        "route_utilization": 0.0,
        "route_constraint_limit": 0,
        "dock_route_limit": 0,
        "truck_route_limit": 0,
        "configured_route_limit": 0,
        "capacity_buffer": 0,
    }
    for col, default in soc_numeric_defaults.items():
        soc[col] = soc[col].fillna(default)
    soc["risk"] = soc.apply(_soc_risk, axis=1)
    soc["expected_action"] = soc.apply(_soc_action, axis=1)
    soc["day"] = soc["date"].map(_date_label)
    soc["soc_display"] = soc["soc"].map(SOC_ZH).fillna(soc["soc"])

    region = region_week.copy()
    region_keys = regional[["region", "soc"]].drop_duplicates()
    region_grid = pd.MultiIndex.from_product(
        [week_dates, region_keys["region"].tolist()], names=["date", "region"]
    ).to_frame(index=False)
    region_grid = region_grid.merge(region_keys, on="region", how="left")
    region = region_grid.merge(region, on=["date", "region", "soc"], how="left")
    region_numeric_defaults = {
        "processing_load": 0,
        "routes": 0,
        "minimum_routes": 0,
        "volume_required_routes": 0,
        "route_capacity": 0,
        "route_utilization": 0.0,
        "average_parcels_per_route": 0.0,
    }
    for col, default in region_numeric_defaults.items():
        region[col] = region[col].fillna(default)
    region["binding_route_constraint"] = region["binding_route_constraint"].fillna("none")
    region["risk"] = region.apply(_region_risk, axis=1)
    region["expected_action"] = region.apply(_region_action, axis=1)
    region["day"] = region["date"].map(_date_label)
    region["soc_display"] = region["soc"].map(SOC_ZH).fillna(region["soc"])

    return WeeklyViews(daily=daily, soc=soc, region=region, start_date=start, end_date=end)
