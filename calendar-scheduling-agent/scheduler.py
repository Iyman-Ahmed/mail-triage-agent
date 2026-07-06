"""Pure, deterministic free-slot finder. No I/O, no LLM, no network.

Given existing events, working hours, a duration, a date window, and a
time-of-day preference, find the earliest free slot that does not overlap any
existing event. Heavily unit-tested.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

# Working hours default to 09:00-18:00 (a 9-to-6 day).
DEFAULT_WORK_START = time(9, 0)
DEFAULT_WORK_END = time(18, 0)

# Time-of-day windows, expressed as (start_hour, end_hour) on a 24h clock.
# These are intersected with the working-hours window.
TIME_OF_DAY_WINDOWS: dict[str, tuple[time, time]] = {
    "morning": (time(9, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(17, 0)),
    "evening": (time(17, 0), time(21, 0)),
    "any": (time(0, 0), time(23, 59)),
}

# Granularity at which we probe for a free slot (minutes).
SLOT_STEP_MIN = 15


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime

    def overlaps(self, other: "Interval") -> bool:
        # Touching edges (end == start) do NOT count as an overlap.
        return self.start < other.end and other.start < self.end


def _parse_iso(value: str) -> datetime:
    """Parse an ISO datetime, tolerating a trailing 'Z'."""
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)


def events_to_intervals(events: list[dict]) -> list[Interval]:
    """Convert stored events ({start, end} ISO strings) to Interval objects,
    skipping any that are malformed."""
    intervals: list[Interval] = []
    for ev in events:
        try:
            start = _parse_iso(ev["start"])
            end = _parse_iso(ev["end"])
        except (KeyError, ValueError, TypeError):
            continue
        if end > start:
            intervals.append(Interval(start, end))
    return intervals


def _day_window(
    day: date,
    work_start: time,
    work_end: time,
    time_of_day: str,
) -> tuple[datetime, datetime] | None:
    """Compute the [start, end) datetime window for a given day, intersecting
    working hours with the time-of-day preference. Returns None if empty."""
    tod_start, tod_end = TIME_OF_DAY_WINDOWS.get(time_of_day, TIME_OF_DAY_WINDOWS["any"])
    lo = max(work_start, tod_start)
    hi = min(work_end, tod_end)
    if lo >= hi:
        return None
    return datetime.combine(day, lo), datetime.combine(day, hi)


def find_slot(
    events: list[dict],
    duration_min: int,
    earliest_date: date,
    latest_date: date,
    time_of_day: str = "any",
    *,
    work_start: time = DEFAULT_WORK_START,
    work_end: time = DEFAULT_WORK_END,
    step_min: int = SLOT_STEP_MIN,
) -> Interval | None:
    """Return the earliest free Interval of `duration_min` minutes within the
    [earliest_date, latest_date] window (inclusive) that:
      - fits inside working hours,
      - fits inside the time-of-day window,
      - does not overlap any existing event.

    Returns None when no such slot exists.
    """
    if duration_min <= 0 or latest_date < earliest_date:
        return None

    busy = events_to_intervals(events)
    duration = timedelta(minutes=duration_min)
    step = timedelta(minutes=max(1, step_min))

    day = earliest_date
    while day <= latest_date:
        window = _day_window(day, work_start, work_end, time_of_day)
        if window is None:
            day += timedelta(days=1)
            continue
        window_start, window_end = window

        cursor = window_start
        while cursor + duration <= window_end:
            candidate = Interval(cursor, cursor + duration)
            conflict = next((b for b in busy if candidate.overlaps(b)), None)
            if conflict is None:
                return candidate
            # Jump the cursor to the end of the conflicting event (aligned to the
            # step grid) so we don't re-probe inside a busy block.
            cursor = _next_cursor(conflict.end, window_start, step)
        day += timedelta(days=1)

    return None


def _next_cursor(after: datetime, window_start: datetime, step: timedelta) -> datetime:
    """Advance the cursor to `after`, snapped up to the next step-grid point
    relative to window_start (keeps probing on a clean grid)."""
    if after <= window_start:
        return window_start + step
    elapsed = after - window_start
    steps = (elapsed + step - timedelta(microseconds=1)) // step
    return window_start + steps * step
