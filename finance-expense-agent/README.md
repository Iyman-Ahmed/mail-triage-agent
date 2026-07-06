# 💰 Finance / Expense Agent

Upload a transactions CSV and let an AI agent **categorize every expense**,
**flag unusual charges**, and show you **where your money goes** — in a clean
web UI. Works with **Claude**, **OpenAI**, or a **local model (LM Studio / Ollama)**.

> Your data stays on your machine. Transactions are sent only to the AI provider
> you pick — choose a local model if you want nothing to leave your computer.

---

## Quick start

```bash
git clone <your-repo-url>
cd finance-expense-agent
pip install -r requirements.txt
streamlit run app.py
```

In the app:
1. Pick your **AI provider** in the sidebar (Claude / OpenAI / LM Studio / Ollama).
2. Upload a transactions CSV — or use the included **`sample_transactions.csv`**.
3. Map the **date / description / amount** columns (auto-detected by default).
4. Click **Analyze**.

You get: spend-by-category bar chart, spend-over-time line chart, a table of
**flagged anomalies** (charges far above the norm for their category), a written
summary, and a **Download categorized CSV** button.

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
app.py         Streamlit UI: upload, column-map, charts, download
agent.py       Batch-categorizes transactions in one LLM call (chunked)
analysis.py    Pandas: category totals, spend over time, anomaly detection
config.py      Optional local .env persistence
```

Categories: Groceries, Dining, Transport, Utilities, Entertainment, Shopping,
Health, Income, Other. Anomalies = charges exceeding *mean + 2·std* within their
own category.

## Run the tests

```bash
pip install pytest
pytest -q
```
