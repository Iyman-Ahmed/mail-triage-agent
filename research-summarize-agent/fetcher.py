"""Fetch URLs and extract main readable text — stdlib-only HTML-to-text.

No heavy deps (no readability / bs4). Fetch with `requests`, strip
script/style/tags with regex, collapse whitespace. Each fetch returns a
plain dict so the UI is trivial to render.
"""
from __future__ import annotations

import html as _html
import re

import requests

USER_AGENT = (
    "Mozilla/5.0 (compatible; ResearchSummarizeAgent/1.0; +https://localhost) "
    "Python-requests"
)
DEFAULT_TIMEOUT = 20
MAX_TEXT_CHARS = 20000


def _extract_title(html: str) -> str:
    match = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    if not match:
        return ""
    return _clean_whitespace(_html.unescape(_strip_tags(match.group(1))))


def _strip_tags(fragment: str) -> str:
    return re.sub(r"(?s)<[^>]+>", " ", fragment)


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def html_to_text(html: str) -> str:
    """Convert raw HTML into readable plain text using only the stdlib.

    Drops <script>/<style>/<head>/<noscript> content, strips all remaining
    tags, unescapes HTML entities, and collapses whitespace. Block-level
    tags become newlines so paragraphs stay separated.
    """
    if not html:
        return ""
    # Remove chunks whose *content* is not readable text.
    text = re.sub(
        r"(?is)<(script|style|head|noscript|template)\b.*?>.*?</\1>", " ", html
    )
    # Mark block boundaries with a sentinel so they survive whitespace
    # collapsing; a browser turns block tags (not source newlines) into breaks.
    sep = "\x00"
    text = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr)\s*/?>", sep, text)
    text = re.sub(r"(?i)<(p|div|li|h[1-6]|tr)\b[^>]*>", sep, text)
    # Strip any remaining tags, unescape entities.
    text = _strip_tags(text)
    text = _html.unescape(text)
    # Collapse ALL whitespace (incl. source newlines) to single spaces, like a
    # browser; real line breaks come only from the block-boundary sentinel.
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*" + sep + r"[\s" + sep + r"]*", "\n", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def fetch_url(url: str, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """Fetch one URL and extract its main text. Never raises.

    Returns a dict: {url, title, text, error}. On failure, ``error`` is a
    human-readable string and ``text`` is empty.
    """
    url = (url or "").strip()
    result = {"url": url, "title": "", "text": "", "error": None}
    if not url:
        result["error"] = "Empty URL."
        return result
    if not re.match(r"(?i)^https?://", url):
        url = "https://" + url
        result["url"] = url
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*"},
            timeout=timeout,
        )
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "")
        if "html" not in ctype and "xml" not in ctype and ctype:
            # Non-HTML (PDF, image, JSON…) — treat the raw body as text if textual.
            if ctype.startswith("text/"):
                result["text"] = _clean_whitespace(resp.text)[:MAX_TEXT_CHARS]
            else:
                result["error"] = f"Unsupported content type: {ctype}"
            return result
        raw = resp.text
        result["title"] = _extract_title(raw)
        result["text"] = html_to_text(raw)[:MAX_TEXT_CHARS]
        if not result["text"]:
            result["error"] = "No readable text found on the page."
    except requests.exceptions.Timeout:
        result["error"] = f"Request timed out after {timeout}s."
    except requests.exceptions.RequestException as exc:
        result["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001 - surfaced per-source in the UI
        result["error"] = str(exc)
    return result
