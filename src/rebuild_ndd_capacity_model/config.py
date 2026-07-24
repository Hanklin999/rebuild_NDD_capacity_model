from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Region:
    name: str
    soc: str
    share: float
    store_count: int


@dataclass(frozen=True)
class Soc:
    name: str
    base_processing_capacity: int
    docks: int
    inbound_turns: int
    outbound_turns: int
    processing_hours: int
    max_overtime_hours: int
    overtime_cost_per_hour: int

    @property
    def hourly_overtime_capacity(self) -> float:
        return self.base_processing_capacity / self.processing_hours

    @property
    def inbound_route_slots(self) -> int:
        return self.docks * self.inbound_turns

    @property
    def outbound_route_slots(self) -> int:
        return self.docks * self.outbound_turns


@dataclass(frozen=True)
class ModelConfig:
    raw: dict[str, Any]
    regions: tuple[Region, ...]
    socs: dict[str, Soc]

    @property
    def route_parcel_capacity(self) -> float:
        n = self.raw["network"]
        return float(n["boxes_per_truck"] * n["parcels_per_box"])

    @property
    def spike_dates(self) -> set[str]:
        return set(self.raw["demand"]["spike_dates"])

    def strategy(self, name: str) -> dict[str, float]:
        strategies = self.raw["optimization"]["strategies"]
        if name not in strategies:
            raise ValueError(f"Unknown strategy '{name}'. Choose from {sorted(strategies)}")
        return strategies[name]


def load_config(path: str | Path) -> ModelConfig:
    path = Path(path)
    with path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    shares = [float(r["share"]) for r in raw["regions"]]
    if abs(sum(shares) - 1.0) > 1e-9:
        raise ValueError("Region shares must sum to 1.0")

    total_stores = int(raw["network"]["total_stores"])
    store_counts = [round(total_stores * share) for share in shares]
    store_counts[-1] += total_stores - sum(store_counts)

    regions = tuple(
        Region(
            name=item["name"],
            soc=item["soc"],
            share=float(item["share"]),
            store_count=stores,
        )
        for item, stores in zip(raw["regions"], store_counts, strict=True)
    )

    socs = {
        name: Soc(name=name, **values)
        for name, values in raw["socs"].items()
    }
    unknown = {r.soc for r in regions} - set(socs)
    if unknown:
        raise ValueError(f"Regions reference unknown SOCs: {sorted(unknown)}")

    drop = raw["seller_dropoff"]
    weekday_total = (
        drop["weekday_same_day_evening"]
        + drop["weekday_next_day_daytime"]
        + drop["weekday_close_to_deadline"]
    )
    if abs(weekday_total - 1.0) > 1e-9:
        raise ValueError("Weekday seller drop-off shares must sum to 1.0")

    network = raw["network"]
    if network["stores_per_route_min"] > network["stores_per_route_max"]:
        raise ValueError("stores_per_route_min cannot exceed stores_per_route_max")

    return ModelConfig(raw=raw, regions=regions, socs=socs)
