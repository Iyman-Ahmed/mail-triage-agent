# ☀️ Daily Briefing Agent

A tiny AI agent that composes a friendly **morning briefing** from your
**weather**, **today's schedule**, **tasks**, and **news headlines** — all in a
clean web UI, rendered as Markdown with a copyable raw version.

> It **never performs irreversible actions.** It only reads public weather/news
> and composes text for you.

**Zero data API keys.** Weather comes from **Open-Meteo** and news from
**Google News RSS** — both free and keyless. The only thing that needs a key
(or a local model) is the LLM that writes the briefing. Works with **Claude**,
**OpenAI**, or a **local model via LM Studio / Ollama**.

---

## Quick start

```bash
git clone <your-repo-url>
cd daily-briefing-agent
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser. In the sidebar:

1. **AI model** — pick a provider and paste a key (or point at a local model).
2. **Location & interests** — a city for weather + comma-separated news interests.

In the main panel, paste **today's events** and **your tasks**, then click
**☀️ Generate briefing**.

Optionally hit **💾 Save to .env** so you don't retype settings next time
(the `.env` file is gitignored and never leaves your machine).

---

## AI provider options

| Provider | Base URL | Key |
|----------|----------|-----|
| **Claude** | — (uses Anthropic API) | Anthropic API key |
| **OpenAI** | `https://api.openai.com/v1` | OpenAI API key |
| **LM Studio** (local, free) | `http://localhost:1234/v1` | leave blank |
| **Ollama** (local, free) | `http://localhost:11434/v1` | leave blank |

**Testing locally with LM Studio:** start the LM Studio server, load a chat model,
pick *OpenAI-compatible*, set Base URL to `http://localhost:1234/v1`, and set the
model field to the loaded model id (e.g. `qwen2.5-7b-instruct-1m`).

---

## How it works

```
app.py       Streamlit UI + orchestration
weather.py   Open-Meteo geocode + forecast (no key) -> flat summary dict
news.py      Google News RSS per interest, parsed with stdlib xml.etree
agent.py     One LLM call -> organized Markdown briefing (never raises)
config.py    Optional local .env persistence
```

**Data sources (no API key):**
- Weather: `https://geocoding-api.open-meteo.com/v1/search` then
  `https://api.open-meteo.com/v1/forecast`.
- News: `https://news.google.com/rss/search?q=<topic>` per interest, top ~5 each.

The RSS feeds are parsed with Python's standard-library `xml.etree` to avoid heavy
dependencies. Modern CPython disables external DTD/entity resolution by default,
and the feed host is a fixed, trusted HTTPS endpoint.

## Run the tests

```bash
pip install pytest
pytest -q
```

Tests are fully offline: the weather and news parsers run against embedded
JSON/XML fixtures, and the LLM assembly path uses a monkeypatched model call.

## Privacy

Your city, interests and settings stay on your machine (session memory, or a
local gitignored `.env`). Your events/tasks text and the fetched summaries are
sent only to the AI provider you choose — pick a local model (LM Studio / Ollama)
if you want nothing to leave your computer.
