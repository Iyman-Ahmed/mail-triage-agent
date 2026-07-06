# 🤖 Everyday AI Agents

A collection of small, self-contained AI agents that automate everyday tasks —
each one a downloadable Streamlit app you can run with a single command. Pick an
agent, paste your API keys (or point it at a **local** model), and go.

Every agent works with **Claude**, **OpenAI**, or a **local model via
LM Studio / Ollama** — so you can run them fully offline and keep your data on
your machine.

---

## The agents

| Agent | What it does | Folder |
|-------|--------------|--------|
| 📬 **Mail Triage** | Reads unread email over IMAP, sorts it (Urgent / Needs reply / FYI / Promotional), summarizes each, and drafts replies. Never sends. | [`mail-triage-agent`](mail-triage-agent) |
| 📅 **Daily Briefing** | Pulls weather, your calendar, tasks, and news into one organized morning briefing. | [`daily-briefing-agent`](daily-briefing-agent) |
| 🗓️ **Calendar Scheduling** | Turns plain-English requests ("30 min with Sarah next Tuesday") into calendar events + `.ics` invites. | [`calendar-scheduling-agent`](calendar-scheduling-agent) |
| 💰 **Finance / Expense** | Categorizes a transactions CSV, flags unusual charges, and charts where your money goes. | [`finance-expense-agent`](finance-expense-agent) |
| 🔎 **Research & Summarize** | Reads a list of URLs and produces a cited brief answering your question. | [`research-summarize-agent`](research-summarize-agent) |
| 📝 **Meeting Notes** | Turns a transcript (`.txt` / `.vtt` / `.srt`) into a summary, decisions, and action items. | [`meeting-notes-agent`](meeting-notes-agent) |

---

## Quick start (any agent)

```bash
git clone https://github.com/Iyman-Ahmed/everyday-ai-agents.git
cd everyday-ai-agents/<agent-folder>
pip install -r requirements.txt
streamlit run app.py
```

Then open the sidebar, choose your AI provider, paste a key (or leave it blank
for a local model), and run.

### Using a local model (free, private)

Each agent has an **OpenAI-compatible** option. Point it at:

| Runtime | Base URL | API key |
|---------|----------|---------|
| **LM Studio** | `http://localhost:1234/v1` | leave blank |
| **Ollama** | `http://localhost:11434/v1` | leave blank |
| **OpenAI** | `https://api.openai.com/v1` | your key |
| **Claude** | — (Anthropic API) | your Anthropic key |

---

## Design

All agents share the same shape, so once you understand one you understand them all:

```
app.py            Streamlit UI + orchestration
agent.py          Provider-agnostic LLM calls (Claude OR OpenAI-compatible)
<domain>.py       The actual work (email/IMAP, pandas, IMAP, ICS, HTML fetch, ...)
config.py         Optional local .env persistence (gitignored)
tests/            Unit tests — no network or API keys required
```

**Principles**
- **Bring your own model** — cloud or local, your choice.
- **Nothing is sent on your behalf** — agents draft, propose, and export; you act.
- **Your keys stay local** — session memory, or an optional gitignored `.env`.
- **Tested** — every agent ships with unit tests that run without network access.

## Run an agent's tests

```bash
cd <agent-folder>
pip install -r requirements.txt pytest
pytest -q
```

---

*Built as a learning project — each agent is intentionally small and readable.*
