"""Unit tests — no network or real keys needed."""
import sys
from datetime import date, datetime, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
from agent import _build_prompt, _normalize, _parse_json, parse_request  # noqa: E402
from calendar_store import (  # noqa: E402
    add_event,
    export_ics,
    list_upcoming,
    load_events,
    save_events,
)
from scheduler import Interval, find_slot  # noqa: E402


# ---------------------------------------------------------------- agent: JSON parsing
def test_parse_plain_json():
    data = _parse_json('{"title":"Sync","duration_min":30,"earliest_date":"2026-07-06",'
                       '"latest_date":"2026-07-10","time_of_day":"afternoon"}')
    assert data["title"] == "Sync"


def test_parse_json_with_code_fence():
    text = '```json\n{"title":"X","duration_min":15,"earliest_date":"2026-07-06",' \
           '"latest_date":"2026-07-06","time_of_day":"morning"}\n```'
    assert _parse_json(text)["time_of_day"] == "morning"


def test_parse_json_with_prose():
    text = 'Sure! Here you go:\n{"title":"Y","duration_min":60,"earliest_date":"2026-07-06",' \
           '"latest_date":"2026-07-06","time_of_day":"any"}\nHope that helps.'
    assert _parse_json(text)["duration_min"] == 60


# ---------------------------------------------------------------- agent: normalization
def test_normalize_defaults_and_clamps():
    res = _normalize({}, today=date(2026, 7, 6))
    assert res.title == "New event"
    assert res.duration_min == 30
    assert res.earliest_date == "2026-07-06"
    assert res.time_of_day == "any"


def test_normalize_invalid_time_of_day_defaults_to_any():
    res = _normalize({"time_of_day": "midnight"}, today=date(2026, 7, 6))
    assert res.time_of_day == "any"


def test_normalize_loose_time_of_day_match():
    res = _normalize({"time_of_day": "late in the afternoon"}, today=date(2026, 7, 6))
    assert res.time_of_day == "afternoon"


def test_normalize_latest_before_earliest_is_fixed():
    res = _normalize({"earliest_date": "2026-07-10", "latest_date": "2026-07-01"},
                     today=date(2026, 7, 6))
    assert res.latest_date >= res.earliest_date


def test_normalize_duration_clamped():
    assert _normalize({"duration_min": 1}, today=date(2026, 7, 6)).duration_min == 5
    assert _normalize({"duration_min": 9999}, today=date(2026, 7, 6)).duration_min == 8 * 60


def test_build_prompt_includes_request_and_date():
    p = _build_prompt("meet Sarah Tuesday", today=date(2026, 7, 6))
    assert "meet Sarah Tuesday" in p and "2026-07-06" in p


# ---------------------------------------------------------------- agent: mocked LLM path
def test_parse_request_mocked_model(monkeypatch):
    """The LLM call is mocked; we verify the full parse path end-to-end."""
    fake = ('{"title":"Meeting with Sarah","duration_min":30,'
            '"earliest_date":"2026-07-07","latest_date":"2026-07-07",'
            '"time_of_day":"afternoon"}')
    monkeypatch.setattr(agent, "_call_openai", lambda *a, **k: fake)

    res = parse_request("schedule 30 min with Sarah next Tuesday afternoon",
                        provider="openai", model="m", api_key="", base_url="http://x",
                        today=date(2026, 7, 6))
    assert res.error is None
    assert res.title == "Meeting with Sarah"
    assert res.duration_min == 30
    assert res.time_of_day == "afternoon"


def test_parse_request_never_raises_on_llm_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(agent, "_call_openai", boom)
    res = parse_request("anything", provider="openai", model="m", api_key="",
                        base_url="http://x", today=date(2026, 7, 6))
    assert res.error is not None
    assert res.title == "New event"  # safe default


def test_parse_request_tolerates_garbage_json(monkeypatch):
    monkeypatch.setattr(agent, "_call_openai", lambda *a, **k: "not json at all")
    res = parse_request("x", provider="openai", model="m", api_key="",
                        base_url="http://x", today=date(2026, 7, 6))
    assert res.error is not None  # parse failed, but returned a default intent


# ---------------------------------------------------------------- scheduler: core logic
def _ev(start: str, end: str) -> dict:
    return {"id": "x", "title": "busy", "start": start, "end": end}


def test_find_slot_empty_calendar_returns_start_of_window():
    slot = find_slot([], 60, date(2026, 7, 6), date(2026, 7, 6), "any")
    assert slot == Interval(datetime(2026, 7, 6, 9, 0), datetime(2026, 7, 6, 10, 0))


def test_find_slot_avoids_overlap():
    events = [_ev("2026-07-06T09:00", "2026-07-06T10:00")]
    slot = find_slot(events, 30, date(2026, 7, 6), date(2026, 7, 6), "any")
    assert slot.start == datetime(2026, 7, 6, 10, 0)


def test_find_slot_fits_between_two_events():
    events = [
        _ev("2026-07-06T09:00", "2026-07-06T10:00"),
        _ev("2026-07-06T10:30", "2026-07-06T11:30"),
    ]
    slot = find_slot(events, 30, date(2026, 7, 6), date(2026, 7, 6), "any")
    # 10:00-10:30 is the earliest 30-min gap.
    assert slot == Interval(datetime(2026, 7, 6, 10, 0), datetime(2026, 7, 6, 10, 30))


def test_find_slot_touching_edges_do_not_overlap():
    events = [_ev("2026-07-06T09:00", "2026-07-06T09:30")]
    slot = find_slot(events, 30, date(2026, 7, 6), date(2026, 7, 6), "any")
    # A slot starting exactly at 09:30 abuts the busy block but does not overlap.
    assert slot.start == datetime(2026, 7, 6, 9, 30)


def test_find_slot_morning_window():
    slot = find_slot([], 60, date(2026, 7, 6), date(2026, 7, 6), "morning")
    assert slot.start.hour == 9
    assert slot.end <= datetime(2026, 7, 6, 12, 0)


def test_find_slot_afternoon_window():
    slot = find_slot([], 60, date(2026, 7, 6), date(2026, 7, 6), "afternoon")
    assert slot.start == datetime(2026, 7, 6, 12, 0)


def test_find_slot_evening_window_respects_working_hours():
    # Evening TOD is 17:00-21:00 but default work_end is 18:00 -> only 17-18 usable.
    slot = find_slot([], 30, date(2026, 7, 6), date(2026, 7, 6), "evening")
    assert slot.start == datetime(2026, 7, 6, 17, 0)
    assert slot.end <= datetime(2026, 7, 6, 18, 0)


def test_find_slot_respects_custom_working_hours():
    slot = find_slot([], 30, date(2026, 7, 6), date(2026, 7, 6), "any",
                     work_start=time(13, 0), work_end=time(14, 0))
    assert slot.start == datetime(2026, 7, 6, 13, 0)


def test_find_slot_rolls_to_next_day_when_full():
    # Fill the entire working day on day 1.
    events = [_ev("2026-07-06T09:00", "2026-07-06T18:00")]
    slot = find_slot(events, 60, date(2026, 7, 6), date(2026, 7, 7), "any")
    assert slot.start.date() == date(2026, 7, 7)


def test_find_slot_no_availability_returns_none():
    events = [_ev("2026-07-06T09:00", "2026-07-06T18:00")]
    slot = find_slot(events, 60, date(2026, 7, 6), date(2026, 7, 6), "any")
    assert slot is None


def test_find_slot_duration_too_long_for_window_returns_none():
    # Morning window is 9-12 (3h); a 4h block cannot fit.
    slot = find_slot([], 240, date(2026, 7, 6), date(2026, 7, 6), "morning")
    assert slot is None


def test_find_slot_invalid_window_returns_none():
    assert find_slot([], 30, date(2026, 7, 10), date(2026, 7, 6), "any") is None
    assert find_slot([], 0, date(2026, 7, 6), date(2026, 7, 6), "any") is None


def test_find_slot_ignores_malformed_events():
    events = [{"id": "x", "title": "bad", "start": "not-a-date", "end": "nope"}]
    slot = find_slot(events, 30, date(2026, 7, 6), date(2026, 7, 6), "any")
    assert slot.start == datetime(2026, 7, 6, 9, 0)


# ---------------------------------------------------------------- calendar store
def test_export_ics_produces_valid_vevent():
    ics = export_ics({"id": "abc", "title": "Deep work",
                      "start": "2026-07-06T09:00", "end": "2026-07-06T11:00"})
    assert "BEGIN:VCALENDAR" in ics
    assert "BEGIN:VEVENT" in ics and "END:VEVENT" in ics
    assert "END:VCALENDAR" in ics
    assert "DTSTART:20260706T090000" in ics
    assert "DTEND:20260706T110000" in ics
    assert "SUMMARY:Deep work" in ics
    assert "UID:abc@calendar-scheduling-agent" in ics
    assert ics.endswith("\r\n")  # RFC 5545 CRLF endings


def test_export_ics_escapes_special_chars():
    ics = export_ics({"id": "a", "title": "Lunch; with, Bob",
                      "start": "2026-07-06T12:00", "end": "2026-07-06T13:00"})
    assert "SUMMARY:Lunch\\; with\\, Bob" in ics


def test_load_save_add_roundtrip(tmp_path):
    path = tmp_path / "events.json"
    assert load_events(path, seed=False) == []

    add_event("Meeting", "2026-07-06T10:00", "2026-07-06T10:30", path)
    events = load_events(path, seed=False)
    assert len(events) == 1
    assert events[0]["title"] == "Meeting"
    assert "id" in events[0]


def test_load_seeds_on_first_run(tmp_path):
    path = tmp_path / "events.json"
    events = load_events(path, seed=True)
    assert len(events) >= 1
    assert path.exists()


def test_load_tolerates_corrupt_file(tmp_path):
    path = tmp_path / "events.json"
    path.write_text("{not valid json")
    assert load_events(path, seed=False) == []


def test_list_upcoming_filters_and_sorts():
    events = [
        {"id": "1", "title": "past", "start": "2020-01-01T09:00", "end": "2020-01-01T10:00"},
        {"id": "2", "title": "later", "start": "2999-01-02T09:00", "end": "2999-01-02T10:00"},
        {"id": "3", "title": "sooner", "start": "2999-01-01T09:00", "end": "2999-01-01T10:00"},
    ]
    upcoming = list_upcoming(events, now=datetime(2026, 7, 6, 0, 0))
    titles = [e["title"] for e in upcoming]
    assert titles == ["sooner", "later"]  # past dropped, sorted by start


def test_save_events_writes_json(tmp_path):
    path = tmp_path / "events.json"
    save_events([{"id": "1", "title": "T", "start": "2026-07-06T09:00",
                  "end": "2026-07-06T09:30"}], path)
    assert '"title": "T"' in path.read_text()
