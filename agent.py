"""LLM triage: classify + summarize + draft a reply for one email.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

Both return the same JSON shape so the UI is provider-agnostic.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

CATEGORIES = ["Urgent", "Needs reply", "FYI", "Promotional"]

_SYSTEM = (
    "You are an email triage assistant. You read one email and respond with a "
    "single JSON object and nothing else."
)


@dataclass
class TriageResult:
    category: str
    summary: str
    needs_reply: bool
    draft: str
    error: str | None = None


def _build_prompt(email, tone: str, name: str) -> str:
    signature = f'Sign the reply as "{name}".' if name else "Do not invent a signature name."
    return f"""Analyze the email below.

Return ONLY a JSON object with these exact keys:
- "category": one of {CATEGORIES}
- "summary": a single concise sentence describing the email
- "needs_reply": true or false
- "draft": if needs_reply is true, a {tone.lower()} reply written on my behalf; otherwise "".

{signature}
Do not wrap the JSON in markdown. Do not add commentary.

FROM: {email.sender}
SUBJECT: {email.subject}
BODY:
{email.body[:4000]}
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


def _normalize(data: dict) -> TriageResult:
    category = str(data.get("category", "FYI")).strip()
    if category not in CATEGORIES:
        # Loose match, else default.
        category = next((c for c in CATEGORIES if c.lower() in category.lower()), "FYI")
    needs_reply = bool(data.get("needs_reply", False))
    draft = str(data.get("draft", "") or "")
    return TriageResult(
        category=category,
        summary=str(data.get("summary", "")).strip() or "(no summary)",
        needs_reply=needs_reply,
        draft=draft.strip() if needs_reply else "",
    )


def _call_claude(prompt: str, model: str, api_key: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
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
        max_tokens=1024,
        temperature=0.3,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def triage_email(
    email,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    tone: str = "Professional",
    name: str = "",
) -> TriageResult:
    """Triage a single email. Never raises: failures come back as TriageResult.error."""
    prompt = _build_prompt(email, tone, name)
    try:
        if provider == "claude":
            raw = _call_claude(prompt, model, api_key)
        else:
            raw = _call_openai(prompt, model, api_key, base_url)
        return _normalize(_parse_json(raw))
    except Exception as exc:  # noqa: BLE001 - surfaced per-email in the UI
        return TriageResult(
            category="FYI",
            summary="Could not process this email.",
            needs_reply=False,
            draft="",
            error=str(exc),
        )
