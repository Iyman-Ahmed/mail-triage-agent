"""Personal Finance / Expense Agent — Streamlit UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

import analysis
import config
from agent import CATEGORIES, categorize_transactions

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]

# Column-name hints for auto-detecting the date/description/amount columns.
_DATE_HINTS = ["date", "posted", "time", "transaction date"]
_DESC_HINTS = ["description", "desc", "name", "merchant", "memo", "details", "payee"]
_AMOUNT_HINTS = ["amount", "value", "debit", "total", "price", "cost"]

st.set_page_config(page_title="Finance / Expense Agent", page_icon="💸", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("💸 Finance / Expense Agent")
    st.sidebar.caption("Upload a transactions CSV, auto-categorize it, and see where the money goes.")

    with st.sidebar.expander("AI model", expanded=True):
        provider_label = st.radio(
            "Provider",
            ["Claude (Anthropic)", "OpenAI-compatible (OpenAI / LM Studio / Ollama)"],
            index=0 if saved.get("PROVIDER", "openai") == "claude" else 1,
        )
        provider = "claude" if provider_label.startswith("Claude") else "openai"

        if provider == "claude":
            model = st.selectbox("Model", CLAUDE_MODELS,
                                 index=_safe_index(CLAUDE_MODELS, saved.get("MODEL"), 0))
            base_url = ""
            api_key = st.text_input("Anthropic API key", saved.get("API_KEY", ""), type="password")
        else:
            base_url = st.text_input("Base URL", saved.get("BASE_URL", "http://localhost:1234/v1"),
                                     help="OpenAI: https://api.openai.com/v1 · "
                                          "LM Studio: http://localhost:1234/v1 · "
                                          "Ollama: http://localhost:11434/v1")
            model = st.text_input("Model", saved.get("MODEL", "qwen2.5-7b-instruct-1m"),
                                  help="e.g. gpt-4o-mini, or the model id loaded in LM Studio.")
            api_key = st.text_input("API key", saved.get("API_KEY", ""), type="password",
                                    help="Leave blank for local LM Studio / Ollama.")

    cfg = {
        "PROVIDER": provider, "MODEL": model, "API_KEY": api_key, "BASE_URL": base_url,
    }

    c1, c2 = st.sidebar.columns(2)
    if c1.button("💾 Save to .env"):
        config.save_env(cfg)
        st.sidebar.success("Saved locally.")
    if c2.button("🗑 Clear"):
        config.clear_env()
        st.sidebar.info("Cleared .env.")

    return cfg


def _safe_index(options, value, default):
    try:
        return options.index(value)
    except (ValueError, TypeError):
        return default


def _guess_column(columns: list[str], hints: list[str], default_idx: int = 0) -> int:
    """Return the index of the first column whose name matches a hint."""
    lowered = [c.lower() for c in columns]
    for hint in hints:
        for i, name in enumerate(lowered):
            if hint in name:
                return i
    return default_idx if columns else 0


# ---------------------------------------------------------------- main
def main():
    cfg = sidebar()
    st.title("Expense analysis")
    st.write("Upload a CSV of transactions. The agent categorizes each one, then charts "
             "your spending and flags unusually large charges.")

    upload = st.file_uploader("Transactions CSV", type=["csv"])

    # Offer the bundled sample for instant testing.
    if upload is None:
        st.info("No file yet — try the bundled **sample_transactions.csv** to explore the app.")
        try:
            sample = pd.read_csv("sample_transactions.csv")
            with st.expander("Preview sample_transactions.csv"):
                st.dataframe(sample, use_container_width=True)
            if st.button("Use sample data"):
                st.session_state["df_raw"] = sample
        except FileNotFoundError:
            pass

    if upload is not None:
        try:
            st.session_state["df_raw"] = pd.read_csv(upload)
        except Exception as exc:  # noqa: BLE001
            st.error(f"Could not read CSV: {exc}")
            return

    df_raw = st.session_state.get("df_raw")
    if df_raw is None:
        return

    columns = list(df_raw.columns)
    st.subheader("1 · Map your columns")
    c1, c2, c3 = st.columns(3)
    date_col = c1.selectbox("Date column", columns,
                            index=_guess_column(columns, _DATE_HINTS, 0))
    desc_col = c2.selectbox("Description column", columns,
                            index=_guess_column(columns, _DESC_HINTS, min(1, len(columns) - 1)))
    amount_col = c3.selectbox("Amount column", columns,
                              index=_guess_column(columns, _AMOUNT_HINTS, len(columns) - 1))

    st.subheader("2 · Analyze")
    if st.button("🔍 Analyze", type="primary"):
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            return

        mapped = pd.DataFrame({
            "date": df_raw[date_col],
            "description": df_raw[desc_col].astype(str),
            "amount": df_raw[amount_col],
        })

        descriptions = mapped["description"].tolist()
        with st.spinner(f"Categorizing {len(descriptions)} transactions…"):
            result = categorize_transactions(
                descriptions,
                provider=cfg["PROVIDER"], model=cfg["MODEL"],
                api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"],
            )
        if result["error"]:
            st.warning(f"Categorization fell back to defaults — model error: {result['error']}")

        mapped["category"] = result["categories"]
        st.session_state["df_analyzed"] = analysis.prepare(mapped)

    df = st.session_state.get("df_analyzed")
    if df is None or df.empty:
        return

    render_results(df)


def render_results(df: pd.DataFrame):
    stats = analysis.summary_stats(df)

    st.subheader("Summary")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total spend", f"{stats['total_spend']:,.2f}")
    m2.metric("Total income", f"{stats['total_income']:,.2f}")
    m3.metric("Net", f"{stats['net']:,.2f}")
    m4.metric("Transactions", stats["transaction_count"])
    st.markdown(
        f"You spent **{stats['total_spend']:,.2f}** across **{stats['transaction_count']}** "
        f"transactions. Your biggest category is **{stats['top_category']}**. "
        f"Net after income: **{stats['net']:,.2f}**."
    )

    # Category totals — bar chart.
    st.subheader("Spend by category")
    by_cat = analysis.spend_by_category(df)
    if by_cat.empty:
        st.write("No spending transactions found.")
    else:
        st.bar_chart(by_cat.set_index("category")["total"])

    # Spend over time — line chart.
    st.subheader("Spend over time")
    freq_label = st.radio("Bucket", ["Daily", "Weekly"], horizontal=True)
    freq = "D" if freq_label == "Daily" else "W"
    over_time = analysis.spend_over_time(df, freq=freq)
    if over_time.empty:
        st.write("No dated transactions to plot.")
    else:
        st.line_chart(over_time.set_index("period")["total"])

    # Anomalies.
    st.subheader("Flagged anomalies")
    st.caption("Transactions exceeding mean + 2·std of spending within their own category.")
    anomalies = analysis.detect_anomalies(df)
    if anomalies.empty:
        st.success("No unusual charges detected. 🎉")
    else:
        show = anomalies[["date", "description", "category", "amount", "threshold"]].copy()
        st.dataframe(show, use_container_width=True)

    # Download categorized CSV.
    st.subheader("Export")
    export = df[["date", "description", "amount", "category"]].copy()
    buf = io.StringIO()
    export.to_csv(buf, index=False)
    st.download_button(
        "⬇️ Download categorized CSV",
        data=buf.getvalue(),
        file_name="categorized_transactions.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
