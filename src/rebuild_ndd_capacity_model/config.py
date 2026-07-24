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
    available_trucks: int
    routes_per_truck_per_day: int
    max_routes_per_day: int

    @property
    def hourly_overtime_capacity(self) -> float:
        return self.base_processing_capacity / self.processing_hours

    @property
    def inbound_route_slots(self) -> int:
        return self.docks * self.inbound_turns

    @property
    def outbound_route_slots(self) -> int:
        return self.docks * self.outbound_turns

    @property
    def truck_route_slots(self) -> int:
        return self.available_trucks * self.routes_per_truck_per_day

    @property
    def route_slot_limit(self) -> int:
        """Daily route limit after dock, truck, and planning caps."""
        return min(
            self.inbound_route_slots,
            self.outbound_route_slots,
            self.truck_route_slots,
            self.max_routes_per_day,
        )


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
        return set(self.raw["demand"].get("spike_dates", []))

    @property
    def shipping_fee_dates(self) -> set[str]:
        return set(self.raw["demand"].get("shipping_fee_dates", []))

    @property
    def shipping_fee_weekdays(self) -> set[int]:
        return {int(day) for day in self.raw["demand"].get("shipping_fee_weekdays", [2, 5])}

    def strategy(self, name: str) -> dict[str, float]:
        strategies = self.raw["optimization"]["strategies"]
        if name not in strategies:
            raise ValueError(f"Unknown strategy '{name}'. Choose from {sorted(strategies)}")
        return strategies[name]


def _as_positive_int(value: Any, label: str, *, allow_zero: bool = False) -> int:
    result = int(value)
    floor = 0 if allow_zero else 1
    if result < floor:
        comparator = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{label} must be {comparator}")
    return result


def load_config(path: str | Path) -> ModelConfig:
    path = Path(path)
    with path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    if not raw.get("regions"):
        raise ValueError("At least one region is required")

    region_names = [str(r["name"]).strip() for r in raw["regions"]]
    if any(not name for name in region_names):
        raise ValueError("Region names cannot be blank")
    if len(region_names) != len(set(region_names)):
        raise ValueError("Region names must be unique")

    shares = [float(r["share"]) for r in raw["regions"]]
    if any(share < 0 for share in shares):
        raise ValueError("Region shares cannot be negative")
    if abs(sum(shares) - 1.0) > 1e-6:
        raise ValueError("Region shares must sum to 1.0")

    total_stores = _as_positive_int(raw["network"]["total_stores"], "total_stores")
    store_counts = [round(total_stores * share) for share in shares]
    store_counts[-1] += total_stores - sum(store_counts)

    socs: dict[str, Soc] = {}
    for name, values in raw["socs"].items():
        docks = _as_positive_int(values["docks"], f"{name}.docks")
        inbound_turns = _as_positive_int(values["inbound_turns"], f"{name}.inbound_turns")
        outbound_turns = _as_positive_int(values["outbound_turns"], f"{name}.outbound_turns")
        legacy_route_limit = min(docks * inbound_turns, docks * outbound_turns)
        available_trucks = _as_positive_int(
            values.get("available_trucks", legacy_route_limit),
            f"{name}.available_trucks",
        )
        routes_per_truck = _as_positive_int(
            values.get("routes_per_truck_per_day", 1),
            f"{name}.routes_per_truck_per_day",
        )
        max_routes = _as_positive_int(
            values.get("max_routes_per_day", legacy_route_limit),
            f"{name}.max_routes_per_day",
        )
        socs[name] = Soc(
            name=name,
            base_processing_capacity=_as_positive_int(
                values["base_processing_capacity"], f"{name}.base_processing_capacity"
            ),
            docks=docks,
            inbound_turns=inbound_turns,
            outbound_turns=outbound_turns,
            processing_hours=_as_positive_int(values["processing_hours"], f"{name}.processing_hours"),
            max_overtime_hours=_as_positive_int(
                values["max_overtime_hours"], f"{name}.max_overtime_hours", allow_zero=True
            ),
            overtime_cost_per_hour=_as_positive_int(
                values["overtime_cost_per_hour"], f"{name}.overtime_cost_per_hour", allow_zero=True
            ),
            available_trucks=available_trucks,
            routes_per_truck_per_day=routes_per_truck,
            max_routes_per_day=max_routes,
        )

    regions = tuple(
        Region(
            name=name,
            soc=str(item["soc"]),
            share=float(item["share"]),
            store_count=stores,
        )
        for name, item, stores in zip(region_names, raw["regions"], store_counts, strict=True)
    )

    unknown = {r.soc for r in regions} - set(socs)
    if unknown:
        raise ValueError(f"Regions reference unknown SOCs: {sorted(unknown)}")

    drop = raw["seller_dropoff"]
    weekday_total = (
        float(drop["weekday_same_day_evening"])
        + float(drop["weekday_next_day_daytime"])
        + float(drop["weekday_close_to_deadline"])
    )
    if abs(weekday_total - 1.0) > 1e-6:
        raise ValueError("Weekday seller drop-off shares must sum to 1.0")

    network = raw["network"]
    if int(network["stores_per_route_min"]) > int(network["stores_per_route_max"]):
        raise ValueError("stores_per_route_min cannot exceed stores_per_route_max")
    if float(network["parcels_per_box"]) <= 0 or int(network["boxes_per_truck"]) <= 0:
        raise ValueError("Truck and box capacities must be positive")

    weekdays = raw["demand"].get("shipping_fee_weekdays", [2, 5])
    if any(int(day) not in range(7) for day in weekdays):
        raise ValueError("shipping_fee_weekdays must use integers 0-6")

    return ModelConfig(raw=raw, regions=regions, socs=socs)
