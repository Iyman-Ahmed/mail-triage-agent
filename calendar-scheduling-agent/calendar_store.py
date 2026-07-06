"""Local calendar persistence (events.json) + RFC-5545 .ics export.

Kept dependency-free on purpose so the app stays downloadable and testable.
No Google/Outlook OAuth: the user exports a .ics invite and imports it
themselves. Nothing is ever sent anywhere.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path

EVENTS_PATH = Path(__file__).parent / "events.json"


def _seed_events() -> list[dict]:
    """A couple of example events, anchored relative to 'now' so the calendar
    always looks populated on first run."""
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    tomorrow_10 = (now + timedelta(days=1)).replace(hour=10)
    in_two_days_14 = (now + timedelta(days=2)).replace(hour=14)
    return [
        {
            "id": uuid.uuid4().hex,
            "title": "Team standup",
            "start": tomorrow_10.isoformat(timespec="minutes"),
            "end": (tomorrow_10 + timedelta(minutes=30)).isoformat(timespec="minutes"),
        },
        {
            "id": uuid.uuid4().hex,
            "title": "1:1 with manager",
            "start": in_two_days_14.isoformat(timespec="minutes"),
            "end": (in_two_days_14 + timedelta(hours=1)).isoformat(timespec="minutes"),
        },
    ]


def load_events(path: Path = EVENTS_PATH, *, seed: bool = True) -> list[dict]:
    """Load events from events.json. Seeds the file on first run when seed=True.
    Never raises on a malformed/empty file — returns [] instead."""
    if not path.exists():
        if seed:
            events = _seed_events()
            save_events(events, path)
            return events
        return []
    try:
        data = json.loads(path.read_text() or "[]")
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    return [e for e in data if isinstance(e, dict)]


def save_events(events: list[dict], path: Path = EVENTS_PATH) -> None:
    path.write_text(json.dumps(events, indent=2, ensure_ascii=False) + "\n")


def add_event(
    title: str,
    start: str,
    end: str,
    path: Path = EVENTS_PATH,
) -> dict:
    """Append a new event and persist. Returns the created event dict."""
    event = {
        "id": uuid.uuid4().hex,
        "title": title,
        "start": start,
        "end": end,
    }
    events = load_events(path, seed=False)
    events.append(event)
    save_events(events, path)
    return event


def list_upcoming(events: list[dict], *, now: datetime | None = None) -> list[dict]:
    """Return events ending at or after `now`, sorted by start time."""
    now = now or datetime.now()

    def _end(ev: dict) -> datetime:
        try:
            return datetime.fromisoformat(ev["end"])
        except (KeyError, ValueError, TypeError):
            return datetime.max

    def _start_key(ev: dict) -> str:
        return str(ev.get("start", ""))

    upcoming = [e for e in events if _end(e) >= now]
    return sorted(upcoming, key=_start_key)


def _ics_dt(value: str) -> str:
    """Format an ISO datetime as a floating (no-TZ) iCalendar timestamp."""
    dt = datetime.fromisoformat(value)
    return dt.strftime("%Y%m%dT%H%M%S")


def _escape_text(value: str) -> str:
    """Escape special characters per RFC 5545 section 3.3.11."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def export_ics(event: dict) -> str:
    """Render a single event as an RFC-5545 VCALENDAR/VEVENT string suitable
    for importing into Google Calendar / Outlook / Apple Calendar."""
    uid = event.get("id") or uuid.uuid4().hex
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//calendar-scheduling-agent//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid}@calendar-scheduling-agent",
        f"DTSTAMP:{stamp}",
        f"DTSTART:{_ics_dt(event['start'])}",
        f"DTEND:{_ics_dt(event['end'])}",
        f"SUMMARY:{_escape_text(str(event.get('title', 'Event')))}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    # RFC 5545 requires CRLF line endings.
    return "\r\n".join(lines) + "\r\n"
