# 🗓️ Calendar Scheduling Agent

Tell it what you want in plain English — *"schedule 30 min with Sarah next
Tuesday afternoon"* or *"block 2 hours for deep work Friday morning"* — and the
agent parses it, finds a free slot around your existing events, and adds it to
your calendar. Export any event as a **`.ics` invite** to import into Google /
Outlook. Works with **Claude**, **OpenAI**, or a **local model (LM Studio / Ollama)**.

> No Google login required. Your calendar lives in a local `events.json` file.
> Nothing is sent anywhere — you export an `.ics` invite and import it yourself.

---

## Quick start

```bash
git clone <your-repo-url>
cd calendar-scheduling-agent
pip install -r requirements.txt
streamlit run app.py
```

In the app:
1. Pick your **AI provider** in the sidebar.
2. Type a scheduling request in plain English.
3. Review the **parsed intent** and the **proposed free slot**.
4. Click **Confirm & add** to save it, then **Download .ics** to import elsewhere.

---

## AI provider options

| Provider | Base URL | Key |
|----------|----------|-----|
| **Claude** | — (Anthropic API) | Anthropic API key |
| **OpenAI** | `https://api.openai.com/v1` | OpenAI API key |
| **LM Studio** (local, free) | `http://localhost:1234/v1` | leave blank |
| **Ollama** (local, free) | `http://localhost:11434/v1` | leave blank |

## How it works

```
app.py            Streamlit UI: request box, proposed slot, confirm, .ics export
agent.py          LLM parses natural language -> {title, duration, date window, time-of-day}
scheduler.py      Pure free-slot finder (respects working hours + existing events)
calendar_store.py Local events.json load/save + RFC-5545 .ics export
config.py         Optional local .env persistence
```

Working hours default to 09:00–18:00. The scheduler returns the earliest free
slot in your requested window that doesn't overlap an existing event.

## Run the tests

```bash
pip install pytest
pytest -q
```
