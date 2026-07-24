from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from .config import ModelConfig
from .data_generator import _date_features


@dataclass(frozen=True)
class ForecastMetrics:
    selected_model: str
    validation_mae: float
    validation_wape: float
    seasonal_naive_mae: float
    ml_mae: float


def _feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    result = pd.DataFrame(index=frame.index)
    result["day_of_week"] = frame["day_of_week"]
    result["month_sin"] = np.sin(2 * np.pi * frame["month"] / 12)
    result["month_cos"] = np.cos(2 * np.pi * frame["month"] / 12)
    result["day_sin"] = np.sin(2 * np.pi * frame["day_of_month"] / 31)
    result["day_cos"] = np.cos(2 * np.pi * frame["day_of_month"] / 31)
    result["is_weekend"] = frame["is_weekend"].astype(int)
    result["is_shipping_fee_day"] = frame["is_shipping_fee_day"].astype(int)
    result["is_spike"] = frame["is_spike"].astype(int)
    return result


def fit_and_forecast(
    history: pd.DataFrame,
    forecast_days: int,
    config: ModelConfig,
) -> tuple[pd.DataFrame, ForecastMetrics]:
    """Hybrid forecast: calendar ML for normal days and a spike override.

    A seasonal-naive benchmark is evaluated beside HistGradientBoosting.
    Future spike days use the historical median spike volume because event size
    is a scenario input rather than something calendar features can identify.
    """
    if len(history) < 45:
        raise ValueError("At least 45 daily observations are required")

    ordered = history.sort_values("date").reset_index(drop=True).copy()
    validation_days = min(30, max(14, len(ordered) // 5))
    train = ordered.iloc[:-validation_days]
    valid = ordered.iloc[-validation_days:]

    model = HistGradientBoostingRegressor(
        loss="squared_error",
        max_depth=4,
        learning_rate=0.07,
        max_iter=250,
        random_state=int(config.raw["project"]["random_seed"]),
    )
    model.fit(_feature_frame(train), train["spx_orders"])
    ml_pred = model.predict(_feature_frame(valid))

    naive_map = ordered.set_index("date")["spx_orders"]
    naive_pred = []
    fallback = float(train["spx_orders"].median())
    for ts in valid["date"]:
        naive_pred.append(float(naive_map.get(ts - pd.Timedelta(days=7), fallback)))
    naive_pred_arr = np.asarray(naive_pred)

    ml_mae = float(mean_absolute_error(valid["spx_orders"], ml_pred))
    naive_mae = float(mean_absolute_error(valid["spx_orders"], naive_pred_arr))
    selected = "hist_gradient_boosting" if ml_mae <= naive_mae else "seasonal_naive"
    selected_valid = ml_pred if selected == "hist_gradient_boosting" else naive_pred_arr
    wape = float(
        np.abs(valid["spx_orders"].to_numpy() - selected_valid).sum()
        / valid["spx_orders"].sum()
    )

    # Refit on all history.
    model.fit(_feature_frame(ordered), ordered["spx_orders"])
    future_dates = pd.date_range(
        start=ordered["date"].max() + pd.Timedelta(days=1),
        periods=forecast_days,
        freq="D",
    )
    future = _date_features(future_dates, config)

    if selected == "hist_gradient_boosting":
        predicted = model.predict(_feature_frame(future))
    else:
        predicted = []
        values = ordered.set_index("date")["spx_orders"]
        median = float(ordered["spx_orders"].median())
        for ts in future["date"]:
            predicted.append(float(values.get(ts - pd.Timedelta(days=7), median)))
        predicted = np.asarray(predicted)

    spike_history = ordered.loc[ordered["is_spike"], "spx_orders"]
    demand_cfg = config.raw["demand"]
    spike_override = (
        float(spike_history.median())
        if len(spike_history) >= 2
        else (demand_cfg["spike_order_min"] + demand_cfg["spike_order_max"]) / 2
    )
    predicted = np.maximum(predicted, 1.0)
    predicted = np.where(future["is_spike"], spike_override, predicted)

    future["spx_orders_forecast"] = np.rint(predicted).astype(int)
    future["ndd_share"] = np.where(
        future["is_spike"],
        demand_cfg["spike_ndd_share"],
        demand_cfg["normal_ndd_share"],
    )
    future["potential_ndd_orders"] = np.rint(
        future["spx_orders_forecast"] * future["ndd_share"]
    ).astype(int)

    # Reuse historical calendar-specific post-10 shares, falling back to 59%.
    post10_by_dow = ordered.groupby("day_of_week")["post10_share"].median().to_dict()
    future["post10_share"] = future["day_of_week"].map(post10_by_dow).fillna(0.59)
    future["potential_ndd_after_10"] = np.rint(
        future["potential_ndd_orders"] * future["post10_share"]
    ).astype(int)

    metrics = ForecastMetrics(
        selected_model=selected,
        validation_mae=float(mean_absolute_error(valid["spx_orders"], selected_valid)),
        validation_wape=wape,
        seasonal_naive_mae=naive_mae,
        ml_mae=ml_mae,
    )
    return future, metrics
