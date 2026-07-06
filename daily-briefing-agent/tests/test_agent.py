"""Unit tests — no network or real keys needed.

Weather + news parsers run against embedded JSON/XML fixtures; the LLM assembly
path runs with a monkeypatched model call.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
import news  # noqa: E402
import weather  # noqa: E402
from agent import build_briefing, _strip_outer_fence, _build_prompt  # noqa: E402
from news import parse_rss, parse_topics  # noqa: E402
from weather import parse_geocode, parse_forecast  # noqa: E402


# --------------------------------------------------------------- fixtures
GEOCODE_JSON = {
    "results": [
        {
            "name": "London",
            "latitude": 51.50853,
            "longitude": -0.12574,
            "admin1": "England",
            "country": "United Kingdom",
            "timezone": "Europe/London",
        }
    ]
}

FORECAST_JSON = {
    "current_units": {"temperature_2m": "°C", "wind_speed_10m": "km/h"},
    "current": {
        "temperature_2m": 14.2,
        "relative_humidity_2m": 71,
        "apparent_temperature": 13.0,
        "weather_code": 3,
        "wind_speed_10m": 11.5,
    },
    "daily": {
        "temperature_2m_max": [18.0],
        "temperature_2m_min": [9.5],
        "precipitation_probability_max": [40],
        "sunrise": ["2026-07-05T05:01"],
        "sunset": ["2026-07-05T21:18"],
        "weather_code": [3],
    },
}

RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Google News</title>
    <item>
      <title>Chip maker unveils new AI accelerator</title>
      <link>https://example.com/a</link>
    </item>
    <item>
      <title>Startup raises record funding round</title>
      <link>https://example.com/b</link>
    </item>
    <item>
      <title>Open-source model tops benchmark</title>
      <link>https://example.com/c</link>
    </item>
  </channel>
</rss>
"""


# --------------------------------------------------------------- weather parsers
def test_parse_geocode_extracts_coords_and_name():
    place = parse_geocode(GEOCODE_JSON)
    assert place["latitude"] == 51.50853
    assert place["longitude"] == -0.12574
    assert place["name"] == "London, England, United Kingdom"


def test_parse_geocode_no_results_returns_none():
    assert parse_geocode({"results": []}) is None
    assert parse_geocode({}) is None


def test_parse_forecast_flattens_summary():
    w = parse_forecast(FORECAST_JSON, place_name="London")
    assert w["condition"] == "Overcast"          # weather_code 3
    assert w["temperature"] == 14.2
    assert w["temp_max"] == 18.0
    assert w["temp_min"] == 9.5
    assert w["precipitation_prob_max"] == 40
    assert w["temperature_unit"] == "°C"


def test_weather_summarize_is_readable():
    w = parse_forecast(FORECAST_JSON, place_name="London")
    text = weather.summarize(w)
    assert "London" in text and "Overcast" in text and "%" in text


def test_weather_summarize_handles_none():
    assert "unavailable" in weather.summarize(None).lower()


# --------------------------------------------------------------- news parsers
def test_parse_rss_returns_titles_and_links():
    items = parse_rss(RSS_XML, limit=5)
    assert len(items) == 3
    assert items[0]["title"] == "Chip maker unveils new AI accelerator"
    assert items[0]["link"] == "https://example.com/a"


def test_parse_rss_respects_limit():
    items = parse_rss(RSS_XML, limit=2)
    assert len(items) == 2


def test_parse_rss_bad_xml_returns_empty():
    assert parse_rss("<not-valid", limit=5) == []


def test_parse_topics_dedupes_and_trims():
    assert parse_topics(" technology , Finance, technology , ") == ["technology", "Finance"]


def test_news_summarize_groups_by_topic():
    hl = {"tech": parse_rss(RSS_XML, limit=2), "empty": []}
    text = news.summarize(hl)
    assert "tech:" in text and "Chip maker" in text
    assert "no headlines found" in text


# --------------------------------------------------------------- agent assembly
def test_build_prompt_includes_all_sections():
    p = _build_prompt("sunny 20C", "9am standup", "write report", "tech:\n  - AI news")
    assert "sunny 20C" in p and "9am standup" in p and "write report" in p and "AI news" in p


def test_strip_outer_fence_unwraps_markdown_block():
    wrapped = "```markdown\n# Hello\n\nbody\n```"
    assert _strip_outer_fence(wrapped) == "# Hello\n\nbody"


def test_strip_outer_fence_leaves_plain_text():
    assert _strip_outer_fence("# Hello\n\nbody") == "# Hello\n\nbody"


def test_build_briefing_uses_model_response(monkeypatch):
    def fake_openai(prompt, model, api_key, base_url):
        assert "Overcast" in prompt  # weather summary made it into the prompt
        return "## Good morning\n\nIt's a fine day."

    monkeypatch.setattr(agent, "_call_openai", fake_openai)
    w = parse_forecast(FORECAST_JSON, place_name="London")
    out = build_briefing(
        w, "9am standup", "write report", {"tech": parse_rss(RSS_XML)},
        provider="openai", model="local", api_key="", base_url="http://localhost:1234/v1",
    )
    assert out == "## Good morning\n\nIt's a fine day."


def test_build_briefing_never_raises_on_model_error(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(agent, "_call_openai", boom)
    out = build_briefing(
        None, "", "", {},
        provider="openai", model="local", api_key="", base_url="http://localhost:1234/v1",
    )
    assert "unavailable" in out.lower()
    assert "connection refused" in out
