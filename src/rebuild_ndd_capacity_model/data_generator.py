from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

import numpy as np
import pandas as pd

from .config import ModelConfig


# A simple e-commerce hourly profile. It is normalized after calendar effects.
_HOURLY_WEIGHTS = np.array([
    0.018, 0.012, 0.009, 0.007, 0.006, 0.008,
    0.014, 0.024, 0.035, 0.045, 0.052, 0.055,
    0.057, 0.058, 0.061, 0.064, 0.066, 0.069,
    0.071, 0.073, 0.071, 0.060, 0.043, 0.022,
], dtype=float)
_HOURLY_WEIGHTS /= _HOURLY_WEIGHTS.sum()


def _date_features(days: Iterable[pd.Timestamp], config: ModelConfig) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for ts in pd.to_datetime(list(days)):
        mmdd = ts.strftime("%m-%d")
        is_spike = mmdd in config.spike_dates
        is_shipping_fee = (
            ts.weekday() in config.shipping_fee_weekdays
            or mmdd in config.shipping_fee_dates
        )
        rows.append(
            {
                "date": ts.normalize(),
                "day_of_week": ts.weekday(),
                "month": ts.month,
                "day_of_month": ts.day,
                "is_weekend": ts.weekday() >= 5,
                "is_sunday": ts.weekday() == 6,
                "is_spike": is_spike,
                "is_shipping_fee_day": is_shipping_fee,
            }
        )
    return pd.DataFrame(rows)


def generate_synthetic_history(
    start_date: str | date,
    days: int,
    config: ModelConfig,
    seed: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate reproducible daily and hourly SPX/NDD demand.

    The dataset is synthetic. Spike dates use a 1.2M-3.0M range and a 10%
    NDD ratio. Other dates use an 800K baseline and 25% NDD ratio.
    Shipping-fee multipliers do not stack on spike dates.
    """
    seed = config.raw["project"]["random_seed"] if seed is None else seed
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start=start_date, periods=days, freq="D")
    daily = _date_features(dates, config)

    demand_cfg = config.raw["demand"]
    daily_orders: list[int] = []
    ndd_shares: list[float] = []

    for row in daily.itertuples(index=False):
        if row.is_spike:
            orders = rng.uniform(
                demand_cfg["spike_order_min"], demand_cfg["spike_order_max"]
            )
            ndd_share = demand_cfg["spike_ndd_share"]
        else:
            weekday_factor = {
                0: 1.07,
                1: 1.00,
                2: 1.02,
                3: 1.00,
                4: 0.96,
                5: 0.92,
                6: 0.88,
            }[row.day_of_week]
            orders = demand_cfg["normal_spx_orders"] * weekday_factor
            if row.is_shipping_fee_day:
                orders *= demand_cfg["shipping_fee_day_multiplier"]
            orders *= rng.lognormal(mean=0.0, sigma=0.055)
            ndd_share = demand_cfg["normal_ndd_share"]

        daily_orders.append(int(round(orders)))
        ndd_shares.append(float(ndd_share))

    daily["spx_orders"] = daily_orders
    daily["ndd_share"] = ndd_shares
    daily["potential_ndd_orders"] = (
        daily["spx_orders"] * daily["ndd_share"]
    ).round().astype(int)

    hourly_rows: list[dict[str, object]] = []
    friday_multiplier = demand_cfg["friday_14_23_multiplier"]
    for row in daily.itertuples(index=False):
        weights = _HOURLY_WEIGHTS.copy()
        if row.day_of_week == 4:  # Friday
            weights[14:24] *= friday_multiplier
        weights /= weights.sum()

        # Multinomial preserves each day's exact total.
        hourly_orders = rng.multinomial(row.spx_orders, weights)
        hourly_ndd = rng.multinomial(row.potential_ndd_orders, weights)
        for hour in range(24):
            hourly_rows.append(
                {
                    "date": row.date,
                    "hour": hour,
                    "spx_orders": int(hourly_orders[hour]),
                    "potential_ndd_orders": int(hourly_ndd[hour]),
                    "is_spike": bool(row.is_spike),
                    "is_shipping_fee_day": bool(row.is_shipping_fee_day),
                }
            )

    hourly = pd.DataFrame(hourly_rows)
    post_hour = int(demand_cfg["ranking_effective_hour"])
    post10 = (
        hourly.loc[hourly["hour"] >= post_hour]
        .groupby("date", as_index=False)["potential_ndd_orders"]
        .sum()
        .rename(columns={"potential_ndd_orders": "potential_ndd_after_10"})
    )
    daily = daily.merge(post10, on="date", how="left")
    daily["post10_share"] = (
        daily["potential_ndd_after_10"] / daily["potential_ndd_orders"]
    ).fillna(0.0)

    return daily, hourly


def expand_regions(daily: pd.DataFrame, config: ModelConfig) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for day in daily.itertuples(index=False):
        remaining = int(day.potential_ndd_orders)
        remaining_post10 = int(day.potential_ndd_after_10)
        for idx, region in enumerate(config.regions):
            if idx == len(config.regions) - 1:
                potential = remaining
                post10 = remaining_post10
            else:
                potential = int(round(day.potential_ndd_orders * region.share))
                post10 = int(round(day.potential_ndd_after_10 * region.share))
                remaining -= potential
                remaining_post10 -= post10
            rows.append(
                {
                    "date": day.date,
                    "region": region.name,
                    "soc": region.soc,
                    "store_count": region.store_count,
                    "potential_ndd_orders": potential,
                    "potential_ndd_after_10": post10,
                    "is_spike": bool(day.is_spike),
                    "is_sunday": bool(day.is_sunday),
                    "is_shipping_fee_day": bool(day.is_shipping_fee_day),
                }
            )
    return pd.DataFrame(rows)
