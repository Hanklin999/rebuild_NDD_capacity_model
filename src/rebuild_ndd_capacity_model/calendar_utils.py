from __future__ import annotations

from datetime import date, timedelta


def is_business_day(day: date, holidays: set[date] | None = None) -> bool:
    holidays = holidays or set()
    return day.weekday() < 5 and day not in holidays


def next_business_day(day: date, holidays: set[date] | None = None) -> date:
    holidays = holidays or set()
    candidate = day + timedelta(days=1)
    while not is_business_day(candidate, holidays):
        candidate += timedelta(days=1)
    return candidate


def next_processing_day(day: date, holidays: set[date] | None = None) -> date:
    """NDD SOCs operate Monday-Saturday; Sunday and holidays roll forward."""
    holidays = holidays or set()
    candidate = day + timedelta(days=1)
    while candidate.weekday() == 6 or candidate in holidays:
        candidate += timedelta(days=1)
    return candidate
