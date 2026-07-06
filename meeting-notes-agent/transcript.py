"""Transcript loading + cleaning. Pure, dependency-free, and unit-tested.

Handles three inputs:
  - .vtt  (WebVTT captions) -> strip WEBVTT header, cue ids, timestamp lines
  - .srt  (SubRip subtitles) -> strip cue numbers and timestamp lines
  - .txt / anything else     -> pass through (light whitespace cleanup)

The goal is clean prose the LLM can reason over, with duplicate consecutive
caption lines collapsed.
"""
from __future__ import annotations

import re

# 00:00:01.000 --> 00:00:04.000  (VTT uses '.', SRT uses ',' for milliseconds)
_TIMESTAMP_LINE = re.compile(
    r"^\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3}\s*-->\s*"
    r"\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3}.*$"
)
# A bare integer line -> SRT cue number.
_CUE_NUMBER = re.compile(r"^\s*\d+\s*$")
# Inline caption tags such as <v Speaker> or <c> ... </c> and <00:00:01.000>.
_INLINE_TAG = re.compile(r"<[^>]+>")


def _detect_kind(filename: str, raw: str) -> str:
    """Return 'vtt', 'srt', or 'txt' from the filename, falling back to content."""
    name = (filename or "").lower()
    if name.endswith(".vtt"):
        return "vtt"
    if name.endswith(".srt"):
        return "srt"
    if name.endswith(".txt"):
        return "txt"
    # Content sniff for pasted text with no filename.
    if raw.lstrip().upper().startswith("WEBVTT"):
        return "vtt"
    if "-->" in raw and _looks_like_srt(raw):
        return "srt"
    return "txt"


def _looks_like_srt(raw: str) -> bool:
    """SRT blocks start with a numeric cue line followed by a timestamp line."""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    for i, line in enumerate(lines[:-1]):
        if _CUE_NUMBER.match(line) and _TIMESTAMP_LINE.match(lines[i + 1]):
            return True
    return False


def _clean_caption_lines(raw: str) -> str:
    """Drop headers/cue-ids/timestamps from a caption file, keep spoken prose."""
    out: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        # WEBVTT header and its NOTE/STYLE/REGION blocks.
        upper = stripped.upper()
        if upper.startswith("WEBVTT"):
            continue
        if upper.startswith(("NOTE", "STYLE", "REGION")):
            continue
        if _TIMESTAMP_LINE.match(stripped):
            continue
        if _CUE_NUMBER.match(stripped):
            continue
        # Strip inline tags like <v Alice> or <c.colorE5E5E5>.
        text = _INLINE_TAG.sub("", stripped).strip()
        if not text:
            continue
        # Collapse immediate duplicate caption lines (common in rolling captions).
        if out and out[-1] == text:
            continue
        out.append(text)
    return "\n".join(out)


def _clean_plain_text(raw: str) -> str:
    """Light cleanup for pasted / .txt transcripts: trim and drop blank runs."""
    lines = [ln.rstrip() for ln in raw.splitlines()]
    out: list[str] = []
    blank = False
    for line in lines:
        if line.strip():
            out.append(line.strip())
            blank = False
        elif not blank:
            out.append("")  # keep a single paragraph break
            blank = True
    return "\n".join(out).strip()


def load_text(raw: str, filename: str = "") -> str:
    """Turn a raw transcript (pasted or uploaded) into clean prose.

    Pure function: detects .vtt/.srt by filename (or content), strips
    timestamps / cue numbers / WEBVTT headers, and passes plain text through.
    """
    if not raw:
        return ""
    kind = _detect_kind(filename, raw)
    if kind in ("vtt", "srt"):
        return _clean_caption_lines(raw)
    return _clean_plain_text(raw)
