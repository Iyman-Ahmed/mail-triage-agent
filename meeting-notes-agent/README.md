# 📝 Meeting Notes Agent

Paste a meeting transcript (or upload a `.txt` / `.vtt` / `.srt` file) and get
back clean, structured notes: a **TL;DR**, **key decisions**, **action items**
(with owners and due dates), and **open questions** — then download it all as
Markdown. Works with **Claude**, **OpenAI**, or a **local model (LM Studio / Ollama)**.

---

## Quick start

```bash
git clone <your-repo-url>
cd meeting-notes-agent
pip install -r requirements.txt
streamlit run app.py
```

In the app:
1. Pick your **AI provider** in the sidebar.
2. Paste a transcript or upload a file — or try the included **`sample_transcript.txt`**.
3. Click **Generate notes**.
4. Review the summary, decisions, action-item table, and open questions, then
   **Download notes.md**.

Supports raw `.txt`, WebVTT `.vtt`, and SubRip `.srt` — timestamps and cue
numbers are stripped automatically.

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
app.py         Streamlit UI: paste/upload, render notes, download markdown
agent.py       One LLM call -> {summary, decisions, action_items, open_questions}
transcript.py  Cleans .txt/.vtt/.srt (strips timestamps & cue numbers)
config.py      Optional local .env persistence
```

## Run the tests

```bash
pip install pytest
pytest -q
```

## Privacy

Transcript text is sent only to the AI provider you choose. Pick a local model
(LM Studio / Ollama) to keep everything on your machine.
