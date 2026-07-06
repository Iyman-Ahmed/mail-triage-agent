"""LLM parse: turn a natural-language scheduling request into structured intent.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

Both return the same JSON shape so the UI is provider-agnostic. The core
function never raises: failures come back as SchedulingIntent.error.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, timedelta

TIMES_OF_DAY = ["morning", "afternoon", "evening", "any"]

_SYSTEM = (
    "You are a calendar scheduling assistant. You read one natural-language "
    "scheduling request and respond with a single JSON object and nothing else."
)


@dataclass
class SchedulingIntent:
    title: str
    duration_min: int
    earliest_date: str  # ISO date, YYYY-MM-DD
    latest_date: str  # ISO date, YYYY-MM-DD
    time_of_day: str  # one of TIMES_OF_DAY
    error: str | None = None


def _build_prompt(request: str, today: date) -> str:
    weekday = today.strftime("%A")
    horizon = (today + timedelta(days=30)).isoformat()
    return f"""Parse the scheduling request below into a JSON object.

Today is {today.isoformat()} ({weekday}). Resolve relative dates
("next Tuesday", "Friday", "tomorrow") against that. If no date is implied,
use a window from today ({today.isoformat()}) to {horizon}.

Return ONLY a JSON object with these exact keys:
- "title": a short event title (e.g. "Meeting with Sarah", "Deep work")
- "duration_min": integer number of minutes (default 30 if unspecified)
- "earliest_date": earliest acceptable date, ISO "YYYY-MM-DD"
- "latest_date": latest acceptable date, ISO "YYYY-MM-DD" (>= earliest_date)
- "time_of_day": one of {TIMES_OF_DAY}

Do not wrap the JSON in markdown. Do not add commentary.

REQUEST:
{request[:2000]}
"""


def _parse_json(text: str) -> dict:
    """Extract a JSON object from a model response, tolerating code fences/prose."""
    text = text.strip()
    # Strip ```json ... ``` fences if present.
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        # Otherwise grab the first {...} block.
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        if brace:
            text = brace.group(0)
    return json.loads(text)


def _coerce_date(value, fallback: date) -> date:
    """Best-effort parse of an ISO date string; fall back on failure."""
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10])
        except (ValueError, TypeError):
            pass
    return fallback


def _coerce_duration(value, fallback: int = 30) -> int:
    try:
        minutes = int(float(value))
    except (ValueError, TypeError):
        return fallback
    # Keep it sane: at least 5 minutes, at most a full working day.
    return max(5, min(minutes, 8 * 60))


def _normalize(data: dict, today: date) -> SchedulingIntent:
    title = str(data.get("title", "") or "").strip() or "New event"

    duration_min = _coerce_duration(data.get("duration_min"))

    earliest = _coerce_date(data.get("earliest_date"), today)
    default_latest = earliest + timedelta(days=30)
    latest = _coerce_date(data.get("latest_date"), default_latest)
    if latest < earliest:
        latest = earliest

    tod = str(data.get("time_of_day", "any") or "any").strip().lower()
    if tod not in TIMES_OF_DAY:
        tod = next((t for t in TIMES_OF_DAY if t in tod), "any")

    return SchedulingIntent(
        title=title,
        duration_min=duration_min,
        earliest_date=earliest.isoformat(),
        latest_date=latest.isoformat(),
        time_of_day=tod,
    )


def _call_claude(prompt: str, model: str, api_key: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=512,
        system=_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def _call_openai(prompt: str, model: str, api_key: str, base_url: str | None) -> str:
    from openai import OpenAI

    # LM Studio / Ollama accept any non-empty key; OpenAI needs the real one.
    client = OpenAI(api_key=api_key or "not-needed", base_url=base_url or None)
    resp = client.chat.completions.create(
        model=model,
        max_tokens=512,
        temperature=0.1,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def parse_request(
    request: str,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    today: date | None = None,
) -> SchedulingIntent:
    """Parse a scheduling request into intent. Never raises: errors come back
    as SchedulingIntent.error with a safe default intent."""
    today = today or date.today()
    prompt = _build_prompt(request, today)
    try:
        if provider == "claude":
            raw = _call_claude(prompt, model, api_key)
        else:
            raw = _call_openai(prompt, model, api_key, base_url)
        return _normalize(_parse_json(raw), today)
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        fallback = SchedulingIntent(
            title="New event",
            duration_min=30,
            earliest_date=today.isoformat(),
            latest_date=(today + timedelta(days=30)).isoformat(),
            time_of_day="any",
            error=str(exc),
        )
        return fallback
