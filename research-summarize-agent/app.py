"""Research & Summarize Agent — Streamlit UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

import config
from agent import SourceSummary, summarize_source, synthesize
from fetcher import fetch_url

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]

st.set_page_config(page_title="Research & Summarize Agent", page_icon="🔎", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("🔎 Research & Summarize Agent")
    st.sidebar.caption("Reads a list of URLs and writes a cited brief. Nothing is stored remotely.")

    with st.sidebar.expander("AI model", expanded=True):
        provider_label = st.radio(
            "Provider",
            ["Claude (Anthropic)", "OpenAI-compatible (OpenAI / LM Studio / Ollama)"],
            index=0 if saved.get("PROVIDER", "claude") == "claude" else 1,
        )
        provider = "claude" if provider_label.startswith("Claude") else "openai"

        if provider == "claude":
            model = st.selectbox(
                "Model", CLAUDE_MODELS,
                index=_safe_index(CLAUDE_MODELS, saved.get("MODEL"), 0),
            )
            base_url = ""
            api_key = st.text_input("Anthropic API key", saved.get("API_KEY", ""), type="password")
        else:
            base_url = st.text_input(
                "Base URL", saved.get("BASE_URL", "https://api.openai.com/v1"),
                help="OpenAI: https://api.openai.com/v1 · "
                     "LM Studio: http://localhost:1234/v1 · "
                     "Ollama: http://localhost:11434/v1",
            )
            model = st.text_input(
                "Model", saved.get("MODEL", "gpt-4o-mini"),
                help="e.g. gpt-4o-mini, or the model id loaded in LM Studio.",
            )
            api_key = st.text_input(
                "API key", saved.get("API_KEY", ""), type="password",
                help="Leave blank for local LM Studio / Ollama.",
            )

    cfg = {
        "PROVIDER": provider, "MODEL": model,
        "API_KEY": api_key, "BASE_URL": base_url,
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


# ---------------------------------------------------------------- main
def main():
    cfg = sidebar()
    st.title("Research a set of URLs")
    st.caption("Paste URLs (one per line), optionally add a research question, then hit Research.")

    urls_raw = st.text_area(
        "URLs (one per line)",
        height=160,
        placeholder="https://example.com/article-1\nhttps://example.com/article-2",
    )
    topic = st.text_input(
        "Research question / topic (optional)",
        placeholder="e.g. What are the main trade-offs discussed?",
    )

    if st.button("🔎 Research", type="primary"):
        urls = [u.strip() for u in urls_raw.splitlines() if u.strip()]
        if not urls:
            st.error("Paste at least one URL above.")
            return
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            return

        summaries: list[SourceSummary] = []
        progress = st.progress(0.0, text="Starting…")
        total = len(urls)
        for i, url in enumerate(urls, 1):
            progress.progress((i - 1) / total, text=f"Fetching {i}/{total}: {url}")
            fetched = fetch_url(url)
            if fetched["error"] and not fetched["text"]:
                summaries.append(SourceSummary(
                    index=i, url=fetched["url"], title=fetched["title"],
                    summary="", error=fetched["error"],
                ))
                continue
            progress.progress((i - 0.5) / total, text=f"Summarizing {i}/{total}: {url}")
            summ = summarize_source(
                fetched["text"], provider=cfg["PROVIDER"], model=cfg["MODEL"],
                api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"], topic=topic,
            )
            err = None
            if summ.startswith("[error]"):
                err = summ[len("[error]"):].strip()
                summ = ""
            summaries.append(SourceSummary(
                index=i, url=fetched["url"], title=fetched["title"],
                summary=summ, error=err or fetched["error"],
            ))
        progress.progress(1.0, text="Synthesizing brief…")

        brief = synthesize(
            topic, summaries, provider=cfg["PROVIDER"], model=cfg["MODEL"],
            api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"],
        )
        progress.empty()

        st.session_state["summaries"] = summaries
        st.session_state["brief"] = brief

    summaries = st.session_state.get("summaries")
    brief = st.session_state.get("brief")
    if summaries:
        ok = sum(1 for s in summaries if s.summary)
        failed = len(summaries) - ok
        m1, m2 = st.columns(2)
        m1.metric("Sources summarized", ok)
        m2.metric("Fetch/summarize errors", failed)

        st.subheader("Per-source summaries")
        for s in summaries:
            label = s.title or s.url or f"Source {s.index}"
            icon = "✅" if s.summary else "⚠️"
            with st.expander(f"{icon} [{s.index}] {label}"):
                st.markdown(f"**URL:** {s.url}")
                if s.error:
                    st.warning(f"Problem: {s.error}")
                if s.summary:
                    st.write(s.summary)

    if brief:
        st.subheader("Synthesized brief")
        st.markdown(brief)
        with st.expander("📋 Copyable markdown"):
            st.text_area("brief_md", brief, height=300, label_visibility="collapsed")


if __name__ == "__main__":
    main()
