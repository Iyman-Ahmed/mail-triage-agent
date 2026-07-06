# 📬 Mail Triage Agent

A tiny AI agent that reads your **unread** emails, sorts them into
**Urgent / Needs reply / FYI / Promotional**, writes a one-line summary of each,
and drafts a reply (in your tone) for the ones that need it — all in a clean web UI.

> It **never sends anything.** Drafts are yours to review and copy.

Works with **any IMAP inbox** (Gmail, Outlook, Yahoo, iCloud…) and either
**Claude**, **OpenAI**, or a **local model via LM Studio / Ollama**.

---

## Quick start

```bash
git clone <your-repo-url>
cd mail-triage-agent
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser. Fill in the sidebar:

1. **Email (IMAP)** — your address + an **app password** (see below).
2. **AI model** — pick a provider and paste the key.
3. **Reply style** — your name + tone.

Click **📥 Fetch & Triage**. Done.

Optionally hit **💾 Save to .env** so you don't retype credentials next time
(the `.env` file is gitignored and never leaves your machine).

---

## Getting an email app password

Most providers block plain-password IMAP logins. Create an **app password**:

| Provider | IMAP host | App password |
|----------|-----------|--------------|
| Gmail | `imap.gmail.com` | Google Account → Security → App passwords |
| Outlook | `outlook.office365.com` | Microsoft Account → Security → App passwords |
| Yahoo | `imap.mail.yahoo.com` | Account Security → Generate app password |
| iCloud | `imap.mail.me.com` | appleid.apple.com → App-Specific Passwords |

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
app.py            Streamlit UI + orchestration
email_client.py   IMAP fetch + parse unread mail (BODY.PEEK — stays unread)
agent.py          One LLM call per email -> {category, summary, needs_reply, draft}
config.py         Optional local .env persistence
```

## Run the tests

```bash
pip install pytest
pytest -q
```

## Privacy

Credentials stay on your machine (session memory, or a local gitignored `.env`).
Email content is sent only to the AI provider you choose — pick a local model
(LM Studio / Ollama) if you want nothing to leave your computer.
