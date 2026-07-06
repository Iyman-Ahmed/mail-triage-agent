"""Headlines via Google News RSS. NO API KEY required.

For each interest we query https://news.google.com/rss/search?q=<topic> and parse
titles + links with stdlib xml.etree (no feedparser / heavy deps). The parser is
split out so it can be unit-tested against an embedded RSS fixture offline.
"""
from __future__ import annotations

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

RSS_SEARCH_URL = "https://news.google.com/rss/search"


def parse_rss(xml_text: str, limit: int = 5) -> list[dict]:
    """Parse Google News RSS XML into a list of {title, link} dicts.

    Pure function -> unit testable. Tolerates malformed/empty input by returning [].
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    items: list[dict] = []
    # RSS 2.0: rss > channel > item
    for item in root.iter("item"):
        title_el = item.find("title")
        link_el = item.find("link")
        title = (title_el.text or "").strip() if title_el is not None else ""
        link = (link_el.text or "").strip() if link_el is not None else ""
        if title:
            items.append({"title": title, "link": link})
        if len(items) >= max(0, limit):
            break
    return items


def parse_topics(interests: str) -> list[str]:
    """Split a comma-separated interests string into a clean, de-duplicated list."""
    seen: list[str] = []
    for raw in (interests or "").split(","):
        topic = raw.strip()
        if topic and topic.lower() not in [t.lower() for t in seen]:
            seen.append(topic)
    return seen


def _fetch_rss(topic: str) -> str:
    query = urllib.parse.urlencode({"q": topic, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    full = f"{RSS_SEARCH_URL}?{query}"
    req = urllib.request.Request(full, headers={"User-Agent": "daily-briefing-agent"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed https host
        return resp.read().decode("utf-8", errors="replace")


def get_headlines(interests: str, per_topic: int = 5) -> dict[str, list[dict]]:
    """Fetch top `per_topic` headlines for each interest. Never raises.

    Returns {topic: [{title, link}, ...]}. A topic whose fetch fails maps to [].
    """
    results: dict[str, list[dict]] = {}
    for topic in parse_topics(interests):
        try:
            xml_text = _fetch_rss(topic)
            results[topic] = parse_rss(xml_text, limit=per_topic)
        except Exception:  # noqa: BLE001 - a failed topic just yields no headlines
            results[topic] = []
    return results


def summarize(headlines: dict[str, list[dict]]) -> str:
    """Render the headlines map as plain text for the LLM prompt."""
    if not headlines:
        return "No news interests provided."
    blocks: list[str] = []
    for topic, items in headlines.items():
        if not items:
            blocks.append(f"{topic}: (no headlines found)")
            continue
        lines = [f"{topic}:"]
        for it in items:
            lines.append(f"  - {it['title']}")
        blocks.append("\n".join(lines))
    return "\n".join(blocks)
