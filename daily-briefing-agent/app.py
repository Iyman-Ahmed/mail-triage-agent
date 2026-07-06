"""Daily Briefing Agent — Streamlit UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

import config
from agent import build_briefing
from weather import get_weather, summarize as summarize_weather
from news import get_headlines

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]

st.set_page_config(page_title="Daily Briefing Agent", page_icon="☀️", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("☀️ Daily Briefing Agent")
    st.sidebar.caption("Your weather, schedule, tasks and news — composed into one friendly morning read.")

    with st.sidebar.expander("1 · AI model", expanded=True):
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

    with st.sidebar.expander("2 · Location & interests", expanded=True):
        city = st.text_input("City (for weather)", saved.get("CITY", "London"),
                             help="Used only to look up weather — no API key needed (Open-Meteo).")
        interests = st.text_input("News interests (comma-separated)",
                                  saved.get("INTERESTS", "technology, finance"),
                                  help="e.g. technology, finance, football")

    cfg = {
        "CITY": city, "INTERESTS": interests, "PROVIDER": provider, "MODEL": model,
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
    st.title("Your daily briefing")

    col_events, col_tasks = st.columns(2)
    events = col_events.text_area(
        "📅 Today's events / calendar",
        st.session_state.get("events", ""),
        height=160,
        placeholder="9:00 Standup\n13:00 Lunch with Sam\n16:00 Dentist",
    )
    tasks = col_tasks.text_area(
        "✅ My tasks / todos",
        st.session_state.get("tasks", ""),
        height=160,
        placeholder="Finish the quarterly report\nReply to Alex\nBook flights",
    )

    if st.button("☀️ Generate briefing", type="primary"):
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            return

        st.session_state["events"] = events
        st.session_state["tasks"] = tasks

        with st.spinner("Fetching weather…"):
            weather = get_weather(cfg["CITY"]) if cfg["CITY"].strip() else None
        if cfg["CITY"].strip() and weather is None:
            st.warning(f"Couldn't fetch weather for “{cfg['CITY']}”. Continuing without it.")

        with st.spinner("Fetching headlines…"):
            headlines = get_headlines(cfg["INTERESTS"]) if cfg["INTERESTS"].strip() else {}

        with st.spinner("Composing your briefing…"):
            briefing = build_briefing(
                weather, events, tasks, headlines,
                provider=cfg["PROVIDER"], model=cfg["MODEL"],
                api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"],
            )

        st.session_state["briefing"] = briefing
        st.session_state["weather"] = weather
        st.session_state["headlines"] = headlines

    briefing = st.session_state.get("briefing")
    if briefing:
        weather = st.session_state.get("weather")
        headlines = st.session_state.get("headlines") or {}

        if weather:
            st.info("🌤️ " + summarize_weather(weather))

        st.markdown("---")
        st.markdown(briefing)

        with st.expander("📋 Copy raw briefing (markdown)", expanded=False):
            st.text_area("raw", briefing, height=320, label_visibility="collapsed")

        if headlines:
            with st.expander("🔗 Source headlines & links", expanded=False):
                for topic, items in headlines.items():
                    st.markdown(f"**{topic}**")
                    if not items:
                        st.caption("(no headlines found)")
                    for it in items:
                        if it.get("link"):
                            st.markdown(f"- [{it['title']}]({it['link']})")
                        else:
                            st.markdown(f"- {it['title']}")


if __name__ == "__main__":
    main()
