"""LLM assembly: compose a friendly morning briefing in markdown.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

The core `build_briefing` function is provider-agnostic and NEVER raises:
failures come back as a markdown string containing an error note, so the UI
always has something to render.
"""
from __future__ import annotations

import weather as weather_mod
import news as news_mod

_SYSTEM = (
    "You are a warm, concise personal assistant that writes a daily morning "
    "briefing. You output clean, well-organized GitHub-flavored Markdown and "
    "nothing else — no preamble, no code fences around the whole thing."
)


def _build_prompt(weather_summary: str, events: str, tasks: str, headlines_summary: str) -> str:
    events = (events or "").strip() or "(none provided)"
    tasks = (tasks or "").strip() or "(none provided)"
    return f"""Write my morning briefing as friendly, well-structured Markdown.

Use these sections, in this order, each as a `##` heading:
1. "Good morning" — one warm sentence, then the weather in plain language with
   a practical tip (umbrella, jacket, etc.) if relevant.
2. "Today's schedule" — a tidy bullet list of my events. If none, say the day is open.
3. "Priorities" — reorder my tasks into a sensible priority order as a numbered
   list, putting the most important/time-sensitive first. Add a one-line note on
   what to tackle first.
4. "In the news" — group the headlines under a bold sub-label per interest, as a
   short bullet list. Keep only the most relevant; do not invent headlines.
Finish with a single upbeat closing line.

Keep it skimmable and encouraging. Do not add sections I didn't ask for.

--- WEATHER ---
{weather_summary}

--- TODAY'S EVENTS / CALENDAR ---
{events}

--- MY TASKS / TODOS ---
{tasks}

--- TOP HEADLINES (by interest) ---
{headlines_summary}
"""


def _strip_outer_fence(text: str) -> str:
    """If the model wrapped the whole answer in a ```markdown fence, unwrap it."""
    t = text.strip()
    if t.startswith("```"):
        # Drop the opening fence line and a trailing fence if present.
        lines = t.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        t = "\n".join(lines).strip()
    return t


def _call_claude(prompt: str, model: str, api_key: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=1500,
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
        max_tokens=1500,
        temperature=0.5,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def build_briefing(
    weather: dict | None,
    events: str,
    tasks: str,
    headlines: dict | None,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
) -> str:
    """Compose a markdown daily briefing. Never raises.

    On any failure, returns a small markdown block noting the error so the UI
    can still render something useful.
    """
    weather_summary = weather_mod.summarize(weather)
    headlines_summary = news_mod.summarize(headlines or {})
    prompt = _build_prompt(weather_summary, events, tasks, headlines_summary)
    try:
        if provider == "claude":
            raw = _call_claude(prompt, model, api_key)
        else:
            raw = _call_openai(prompt, model, api_key, base_url)
        text = _strip_outer_fence(raw)
        return text or "_The model returned an empty briefing._"
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI, never crashes
        return (
            "## Daily briefing unavailable\n\n"
            f"The AI model could not be reached: `{exc}`\n\n"
            "Here is your raw data so the morning isn't a total loss:\n\n"
            f"**Weather** — {weather_summary}\n\n"
            f"**Events** — {(events or '').strip() or '(none)'}\n\n"
            f"**Tasks** — {(tasks or '').strip() or '(none)'}\n\n"
            f"**Headlines**\n\n{headlines_summary}\n"
        )
