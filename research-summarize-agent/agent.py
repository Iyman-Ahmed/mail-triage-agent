"""LLM research helpers: summarize one source, then synthesize a cited brief.

Supports two provider backends:
  - "claude"  -> Anthropic Messages API
  - "openai"  -> any OpenAI-compatible endpoint (OpenAI, LM Studio, Ollama, ...)

Both paths share one LLM helper that accepts ``base_url``. Neither public
function raises: failures come back in an ``error`` field / string.
"""
from __future__ import annotations

from dataclasses import dataclass

_SUMMARY_SYSTEM = (
    "You are a meticulous research assistant. You read one source and write a "
    "faithful, concise summary of its key claims and facts. No preamble, no "
    "commentary about the task itself."
)

_SYNTH_SYSTEM = (
    "You are a research analyst. You synthesize multiple source summaries into a "
    "single well-structured markdown brief that answers the user's question. You "
    "cite sources inline using bracketed numbers like [1], [2] that map to the "
    "numbered source list you are given. You never invent sources or facts."
)


@dataclass
class SourceSummary:
    index: int
    url: str
    title: str
    summary: str
    error: str | None = None


# --------------------------------------------------------------- LLM transport
def _call_claude(system: str, prompt: str, model: str, api_key: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model,
        max_tokens=1500,
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in resp.content if block.type == "text")


def _call_openai(
    system: str, prompt: str, model: str, api_key: str, base_url: str | None
) -> str:
    from openai import OpenAI

    # LM Studio / Ollama accept any non-empty key; OpenAI needs the real one.
    client = OpenAI(api_key=api_key or "not-needed", base_url=base_url or None)
    resp = client.chat.completions.create(
        model=model,
        max_tokens=1500,
        temperature=0.3,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    return resp.choices[0].message.content or ""


def _call_llm(
    system: str,
    prompt: str,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None,
) -> str:
    """Single dispatch point. Callers wrap this in try/except."""
    if provider == "claude":
        return _call_claude(system, prompt, model, api_key)
    return _call_openai(system, prompt, model, api_key, base_url)


# --------------------------------------------------------------- summarize one
def _summary_prompt(text: str, topic: str) -> str:
    focus = (
        f"The reader is researching: {topic}\nFocus on details relevant to that, "
        "but do not omit other central points.\n\n"
        if topic
        else ""
    )
    return (
        f"{focus}Summarize the source below in 3-6 sentences. Capture the main "
        "claims, findings, and any concrete facts or figures. Write plain prose, "
        "no bullet points, no markdown headers.\n\n"
        f"SOURCE TEXT:\n{text[:8000]}"
    )


def summarize_source(
    text: str,
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    topic: str = "",
) -> str:
    """Summarize one source's extracted text. Returns a summary string.

    Never raises. On failure returns a string starting with ``[error]`` so the
    caller can detect and surface it.
    """
    text = (text or "").strip()
    if not text:
        return "[error] No text to summarize."
    prompt = _summary_prompt(text, topic)
    try:
        out = _call_llm(
            _SUMMARY_SYSTEM,
            prompt,
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
        )
        return out.strip() or "[error] Empty response from model."
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        return f"[error] {exc}"


# --------------------------------------------------------------- synthesize brief
def _synthesis_prompt(topic: str, summaries: list[SourceSummary]) -> str:
    numbered = []
    for s in summaries:
        label = s.title or s.url or f"Source {s.index}"
        body = s.summary if not s.error else f"(could not fetch: {s.error})"
        numbered.append(f"[{s.index}] {label} — {s.url}\n{body}")
    sources_block = "\n\n".join(numbered)
    question = topic.strip() or "Provide a general overview of these sources."
    return (
        f"RESEARCH QUESTION:\n{question}\n\n"
        f"NUMBERED SOURCES:\n{sources_block}\n\n"
        "Write a markdown research brief that answers the research question using "
        "ONLY the sources above. Requirements:\n"
        "- Start with a short heading and 1-2 sentence overview.\n"
        "- Support statements with inline citations like [1], [2] that map to the "
        "numbered sources. Cite every non-obvious claim.\n"
        "- If sources disagree or a source failed to load, say so.\n"
        "- End with a '## Sources' section listing each source as "
        "'[n] title — url'.\n"
        "- Do not invent facts or sources beyond those provided."
    )


def _fallback_sources_list(summaries: list[SourceSummary]) -> str:
    lines = ["", "## Sources"]
    for s in summaries:
        label = s.title or s.url or f"Source {s.index}"
        lines.append(f"[{s.index}] {label} — {s.url}")
    return "\n".join(lines)


def synthesize(
    topic: str,
    summaries: list[SourceSummary],
    *,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
) -> str:
    """Synthesize a cited markdown brief from per-source summaries.

    Never raises. On model failure returns an error markdown string. Always
    ensures a '## Sources' section exists (appends one if the model omitted it).
    """
    if not summaries:
        return "_No sources to synthesize._"
    prompt = _synthesis_prompt(topic, summaries)
    try:
        brief = _call_llm(
            _SYNTH_SYSTEM,
            prompt,
            provider=provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
        ).strip()
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        return (
            f"**Could not synthesize the brief:** {exc}\n"
            f"{_fallback_sources_list(summaries)}"
        )
    if not brief:
        return f"_Model returned an empty brief._\n{_fallback_sources_list(summaries)}"
    # Guarantee a Sources section so citations always resolve.
    if "## Sources" not in brief and "# Sources" not in brief:
        brief += "\n" + _fallback_sources_list(summaries)
    return brief
