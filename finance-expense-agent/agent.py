"""LLM categorization: assign a spending category to each transaction description.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

Categorization is BATCHED: a whole list of descriptions goes to the model in one
call and a matching list of categories comes back, so we minimize round-trips.
Both backends return the same shape so the UI is provider-agnostic.
"""
from __future__ import annotations

import json
import re

CATEGORIES = [
    "Groceries",
    "Dining",
    "Transport",
    "Utilities",
    "Entertainment",
    "Shopping",
    "Health",
    "Income",
    "Other",
]

# How many descriptions to send per LLM call. Keeps prompts small and reliable.
CHUNK_SIZE = 40

_SYSTEM = (
    "You are a personal-finance categorization assistant. You read a numbered "
    "list of transaction descriptions and respond with a single JSON array of "
    "category strings and nothing else."
)


def _build_prompt(descriptions: list[str]) -> str:
    numbered = "\n".join(f"{i}. {d}" for i, d in enumerate(descriptions, 1))
    return f"""Categorize each transaction description below.

Return ONLY a JSON array of strings — one category per description, in the same
order. The array MUST have exactly {len(descriptions)} elements. Each element
must be one of these exact category names:
{CATEGORIES}

Rules:
- "Income" is for money coming in (salary, refunds, deposits, transfers in).
- Use "Other" only when nothing else fits.
- Do not wrap the array in markdown. Do not add commentary or keys.

Transactions:
{numbered}
"""


def _parse_json_array(text: str) -> list:
    """Extract a JSON array from a model response, tolerating code fences/prose."""
    text = text.strip()
    # Strip ```json ... ``` fences if present.
    fence = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        # Otherwise grab the first [...] block.
        bracket = re.search(r"\[.*\]", text, re.DOTALL)
        if bracket:
            text = bracket.group(0)
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array of categories.")
    return data


def _normalize_category(value) -> str:
    """Snap a raw model string onto the canonical category set."""
    category = str(value).strip()
    if category in CATEGORIES:
        return category
    # Loose case-insensitive match, else default to "Other".
    return next((c for c in CATEGORIES if c.lower() == category.lower()), None) or next(
        (c for c in CATEGORIES if c.lower() in category.lower()), "Other"
    )


def _normalize_batch(data: list, expected: int) -> list[str]:
    """Coerce a raw model array into exactly `expected` valid categories.

    Fills or truncates to the expected length so a wrong-length response never
    crashes the caller — missing slots default to "Other".
    """
    normalized = [_normalize_category(v) for v in data[:expected]]
    if len(normalized) < expected:
        normalized.extend(["Other"] * (expected - len(normalized)))
    return normalized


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
        temperature=0.0,
        messages=[
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def _categorize_chunk(
    descriptions: list[str],
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None,
) -> list[str]:
    prompt = _build_prompt(descriptions)
    if provider == "claude":
        raw = _call_claude(prompt, model, api_key)
    else:
        raw = _call_openai(prompt, model, api_key, base_url)
    return _normalize_batch(_parse_json_array(raw), len(descriptions))


def categorize_transactions(
    descriptions: list[str],
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    chunk_size: int = CHUNK_SIZE,
) -> dict:
    """Batch-categorize a list of transaction descriptions.

    Returns {"categories": [...], "error": str | None}. Never raises: on failure
    every description falls back to "Other" and the error is reported in the
    "error" field so the UI stays alive.
    """
    if not descriptions:
        return {"categories": [], "error": None}
    try:
        categories: list[str] = []
        for start in range(0, len(descriptions), max(1, chunk_size)):
            chunk = descriptions[start : start + max(1, chunk_size)]
            categories.extend(
                _categorize_chunk(
                    chunk,
                    provider=provider,
                    model=model,
                    api_key=api_key,
                    base_url=base_url,
                )
            )
        return {"categories": categories, "error": None}
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        return {"categories": ["Other"] * len(descriptions), "error": str(exc)}
