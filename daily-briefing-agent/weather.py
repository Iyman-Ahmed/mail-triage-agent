"""Weather via Open-Meteo. NO API KEY required.

Geocode a city name, then fetch current conditions + today's forecast.
Uses stdlib urllib only (no heavy deps). Parsers are split out so they can be
unit-tested against embedded JSON fixtures without network access.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# WMO weather interpretation codes -> friendly text.
# https://open-meteo.com/en/docs
WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def _get_json(url: str, params: dict) -> dict:
    query = urllib.parse.urlencode(params)
    full = f"{url}?{query}"
    req = urllib.request.Request(full, headers={"User-Agent": "daily-briefing-agent"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed https hosts
        return json.loads(resp.read().decode("utf-8"))


def parse_geocode(data: dict) -> dict | None:
    """Pull lat/lon + display name from a geocoding-api response.

    Returns None when no result is found. Pure function -> unit testable.
    """
    results = data.get("results") or []
    if not results:
        return None
    top = results[0]
    name_parts = [top.get("name")]
    if top.get("admin1"):
        name_parts.append(top["admin1"])
    if top.get("country"):
        name_parts.append(top["country"])
    return {
        "latitude": top.get("latitude"),
        "longitude": top.get("longitude"),
        "name": ", ".join(p for p in name_parts if p),
        "timezone": top.get("timezone", "auto"),
    }


def parse_forecast(data: dict, place_name: str = "") -> dict:
    """Turn a forecast response into a small, flat summary dict.

    Pure function -> unit testable against a JSON fixture.
    """
    current = data.get("current", {}) or {}
    daily = data.get("daily", {}) or {}
    units = data.get("current_units", {}) or {}

    code = current.get("weather_code")
    condition = WEATHER_CODES.get(int(code), "Unknown") if code is not None else "Unknown"

    def _first(seq):
        return seq[0] if isinstance(seq, list) and seq else None

    return {
        "place": place_name,
        "condition": condition,
        "temperature": current.get("temperature_2m"),
        "temperature_unit": units.get("temperature_2m", "°C"),
        "feels_like": current.get("apparent_temperature"),
        "humidity": current.get("relative_humidity_2m"),
        "wind_speed": current.get("wind_speed_10m"),
        "wind_unit": units.get("wind_speed_10m", "km/h"),
        "temp_max": _first(daily.get("temperature_2m_max")),
        "temp_min": _first(daily.get("temperature_2m_min")),
        "precipitation_prob_max": _first(daily.get("precipitation_probability_max")),
        "sunrise": _first(daily.get("sunrise")),
        "sunset": _first(daily.get("sunset")),
    }


def summarize(weather: dict | None) -> str:
    """Render a weather dict as a one/two line human summary for the LLM prompt."""
    if not weather:
        return "Weather data unavailable."
    w = weather
    tu = w.get("temperature_unit", "°C")
    parts = [f"{w.get('place', 'Location')}: {w.get('condition', 'Unknown')}"]
    if w.get("temperature") is not None:
        parts.append(f"{w['temperature']}{tu} now")
    if w.get("feels_like") is not None:
        parts.append(f"feels like {w['feels_like']}{tu}")
    if w.get("temp_min") is not None and w.get("temp_max") is not None:
        parts.append(f"today {w['temp_min']}–{w['temp_max']}{tu}")
    if w.get("precipitation_prob_max") is not None:
        parts.append(f"{w['precipitation_prob_max']}% chance of precipitation")
    if w.get("wind_speed") is not None:
        parts.append(f"wind {w['wind_speed']} {w.get('wind_unit', 'km/h')}")
    return ", ".join(parts) + "."


def get_weather(city: str) -> dict | None:
    """Geocode `city` and fetch current + today's forecast. Never raises.

    Returns a summary dict, or None if the city can't be found / network fails.
    """
    try:
        geo_raw = _get_json(GEOCODE_URL, {"name": city, "count": 1, "language": "en", "format": "json"})
        place = parse_geocode(geo_raw)
        if not place:
            return None
        fc_raw = _get_json(
            FORECAST_URL,
            {
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,sunrise,sunset,weather_code",
                "timezone": "auto",
                "forecast_days": 1,
            },
        )
        return parse_forecast(fc_raw, place_name=place["name"])
    except Exception:  # noqa: BLE001 - the UI treats None as "unavailable"
        return None
