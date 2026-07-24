from __future__ import annotations

from collections import defaultdict
from datetime import date

import pandas as pd

from .calendar_utils import next_processing_day
from .config import ModelConfig


def processing_weights(order_day: date, config: ModelConfig) -> dict[date, float]:
    """Map an order day to expected SOC processing days.

    Daily optimization aggregates the 35% next-day daytime and 45% close-to-
    deadline shares into the next eligible processing day. Their separate
    hourly shapes are retained in the simulation module.
    """
    drop = config.raw["seller_dropoff"]
    weekday = order_day.weekday()

    if weekday <= 4:  # Monday-Friday
        return {
            order_day: float(drop["weekday_same_day_evening"]),
            next_processing_day(order_day): float(
                drop["weekday_next_day_daytime"] + drop["weekday_close_to_deadline"]
            ),
        }
    if weekday == 5:  # Saturday
        return {
            order_day: float(drop["saturday_voluntary"]),
            next_processing_day(order_day): float(1 - drop["saturday_voluntary"]),
        }
    # Sunday SOC processing is closed; all volume rolls to Monday.
    return {next_processing_day(order_day): 1.0}


def build_kernel(order_dates: list[pd.Timestamp], config: ModelConfig) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for order_ts in pd.to_datetime(order_dates):
        for process_day, weight in processing_weights(order_ts.date(), config).items():
            rows.append(
                {
                    "order_date": order_ts.normalize(),
                    "process_date": pd.Timestamp(process_day),
                    "weight": float(weight),
                }
            )
    return pd.DataFrame(rows)


def map_orders_to_processing(
    accepted_orders: pd.DataFrame,
    config: ModelConfig,
    value_column: str = "accepted_ndd_orders",
) -> pd.DataFrame:
    kernel = build_kernel(accepted_orders["date"].drop_duplicates().tolist(), config)
    merged = accepted_orders.merge(kernel, left_on="date", right_on="order_date", how="left")
    merged["processing_load"] = merged[value_column] * merged["weight"]
    return (
        merged.groupby(["process_date", "region", "soc"], as_index=False)["processing_load"]
        .sum()
        .rename(columns={"process_date": "date"})
    )
