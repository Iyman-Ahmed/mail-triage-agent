# 🔎 Research & Summarize Agent

A tiny AI agent that reads a **list of URLs**, extracts the main readable text
from each page, summarizes every source, and then **synthesizes a single cited
brief** that answers your research question — with inline citations like `[1]`,
`[2]` mapping back to the source URLs — all in a clean web UI.

> Nothing is stored remotely. Fetched page text is sent only to the AI provider
> you pick — choose a local model (LM Studio / Ollama) to keep it all on-device.

Works with either **Claude**, **OpenAI**, or a **local model via LM Studio /
Ollama**.

---

## Quick start

```bash
git clone <your-repo-url>
cd research-summarize-agent
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser:

1. In the sidebar, pick an **AI model** provider and paste the key (blank for local).
2. Paste **URLs** (one per line) into the box.
3. Optionally add a **research question / topic**.
4. Click **🔎 Research**.

You get an expandable summary per source (fetch errors are surfaced inline) plus
a synthesized markdown brief with citations and a copyable version.

Optionally hit **💾 Save to .env** so you don't retype the provider/key next time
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
app.py       Streamlit UI + orchestration (fetch → summarize each → synthesize)
fetcher.py   requests GET + stdlib regex HTML-to-text (no heavy deps) -> {url,title,text,error}
agent.py     summarize_source(text) and synthesize(topic, summaries) — cited markdown brief
config.py    Optional local .env persistence (provider / model / key / base url)
```

`fetcher.py` sets a User-Agent and timeout, handles network errors gracefully,
strips `<script>`/`<style>`/tags with regex, unescapes entities, and collapses
whitespace — no `readability` / `bs4` dependency.

`agent.py` never raises: `summarize_source` returns an `[error] …` string on
failure, and `synthesize` returns an error markdown string but always guarantees
a `## Sources` section so citations resolve.

## Run the tests

```bash
pip install pytest
pytest -q
```

Tests are fully offline: HTML-to-text extraction is tested with raw HTML strings
(no live URLs), and synthesis is tested with a mocked LLM that produces citations.

## Privacy

Credentials stay on your machine (session memory, or a local gitignored `.env`).
Page content is sent only to the AI provider you choose — pick a local model
(LM Studio / Ollama) if you want nothing to leave your computer.
