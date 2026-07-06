"""LLM meeting-notes extraction: transcript -> structured notes.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

Both return the same dict shape so the UI is provider-agnostic:
  {
    "summary": "...",
    "decisions": ["...", ...],
    "action_items": [{"owner": "...", "task": "...", "due": "..."}, ...],
    "open_questions": ["...", ...],
    "error": None | "message",
  }
"""
from __future__ import annotations

import json
import re

_SYSTEM = (
    "You are a meeting-notes assistant. You read a raw meeting transcript and "
    "respond with a single JSON object and nothing else."
)


def _build_prompt(transcript: str) -> str:
    return f"""Read the meeting transcript below and produce structured notes.

Return ONLY a JSON object with these exact keys:
- "summary": a concise TL;DR of the meeting (2-4 sentences).
- "decisions": an array of strings, each a concrete decision that was made.
- "action_items": an array of objects, each with:
    - "owner": the person responsible (or "" if not stated),
    - "task": what needs to be done,
    - "due": the due date/timeframe if mentioned (or "" if none).
- "open_questions": an array of strings, each an unresolved question or open item.

Use [] for any section with nothing to report. Do not invent owners or dates
that were not mentioned. Do not wrap the JSON in markdown. Do not add commentary.

TRANSCRIPT:
{transcript[:16000]}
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


def _as_str_list(value) -> list[str]:
    """Coerce a model value into a clean list of non-empty strings."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, dict):
            # Sometimes models nest {"decision": "..."} — take the first value.
            item = next(iter(item.values()), "")
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _normalize_action_items(value) -> list[dict]:
    """Coerce action items into [{owner, task, due}] dicts, dropping empties."""
    if not isinstance(value, list):
        return []
    items: list[dict] = []
    for raw in value:
        if isinstance(raw, str):
            items.append({"owner": "", "task": raw.strip(), "due": ""})
            continue
        if not isinstance(raw, dict):
            continue
        task = str(raw.get("task", raw.get("action", ""))).strip()
        if not task:
            continue
        items.append(
            {
                "owner": str(raw.get("owner", raw.get("assignee", "") or "")).strip(),
                "task": task,
                "due": str(raw.get("due", raw.get("due_date", "") or "")).strip(),
            }
        )
    return [it for it in items if it["task"]]


def _normalize(data: dict) -> dict:
    """Turn a parsed model dict into the canonical notes shape. Never raises."""
    if not isinstance(data, dict):
        data = {}
    return {
        "summary": str(data.get("summary", "")).strip() or "(no summary)",
        "decisions": _as_str_list(data.get("decisions")),
        "action_items": _normalize_action_items(data.get("action_items")),
        "open_questions": _as_str_list(data.get("open_questions")),
        "error": None,
    }


def _empty(error: str | None = None) -> dict:
    return {
        "summary": "Could not extract notes from this transcript.",
        "decisions": [],
        "action_items": [],
        "open_questions": [],
        "error": error,
    }


def _call_claude(prompt: str, model: str, api_key: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=2048,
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
        max_tokens=2048,
        temperature=0.2,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def extract_notes(
    transcript: str,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
) -> dict:
    """Extract structured meeting notes from a transcript.

    Never raises: failures (network, bad key, unparseable output) come back in
    the "error" field with an otherwise empty-but-valid notes dict.
    """
    transcript = (transcript or "").strip()
    if not transcript:
        return _empty("Transcript is empty.")

    prompt = _build_prompt(transcript)
    try:
        if provider == "claude":
            raw = _call_claude(prompt, model, api_key)
        else:
            raw = _call_openai(prompt, model, api_key, base_url)
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        return _empty(str(exc))

    try:
        return _normalize(_parse_json(raw))
    except Exception:  # noqa: BLE001 - malformed model output -> graceful fallback
        # Degrade gracefully: keep the raw text as the summary so nothing is lost.
        snippet = raw.strip()[:600]
        result = _empty("Model returned unparseable output; showing raw text.")
        if snippet:
            result["summary"] = snippet
        return result
