"""Calendar Scheduling Agent — Streamlit UI.

Run:  streamlit run app.py

Type a request in plain English ("schedule 30 min with Sarah next Tuesday
afternoon"); the agent parses it, the deterministic scheduler proposes the
earliest free slot, and you confirm it into a LOCAL calendar. Nothing is ever
sent anywhere — you export a .ics invite and import it yourself.
"""
from __future__ import annotations

from datetime import date, datetime, time

import streamlit as st

import config
from agent import parse_request
from calendar_store import (
    add_event,
    export_ics,
    list_upcoming,
    load_events,
)
from scheduler import find_slot

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]

st.set_page_config(page_title="Calendar Scheduling Agent", page_icon="📅", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("📅 Calendar Scheduling Agent")
    st.sidebar.caption("Plain-English scheduling against a local calendar. Never auto-sends.")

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

    with st.sidebar.expander("2 · Working hours", expanded=False):
        work_start = st.time_input("Day starts", _parse_time(saved.get("WORK_START"), time(9, 0)))
        work_end = st.time_input("Day ends", _parse_time(saved.get("WORK_END"), time(18, 0)))

    cfg = {
        "PROVIDER": provider, "MODEL": model, "API_KEY": api_key, "BASE_URL": base_url,
        "WORK_START": work_start.strftime("%H:%M"), "WORK_END": work_end.strftime("%H:%M"),
        "work_start": work_start, "work_end": work_end,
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


def _parse_time(value, fallback: time) -> time:
    if isinstance(value, str) and value:
        try:
            h, m = value.split(":")
            return time(int(h), int(m))
        except (ValueError, TypeError):
            pass
    return fallback


# ---------------------------------------------------------------- rendering
def _fmt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%a %b %d · %H:%M")
    except (ValueError, TypeError):
        return iso


def render_upcoming(events: list[dict]) -> None:
    upcoming = list_upcoming(events)
    st.subheader("🗓 Upcoming events")
    if not upcoming:
        st.info("No upcoming events. Schedule one below!")
        return
    for ev in upcoming:
        st.markdown(f"- **{ev.get('title', 'Event')}** — {_fmt(ev.get('start', ''))} "
                    f"→ {datetime.fromisoformat(ev['end']).strftime('%H:%M') if ev.get('end') else ''}")


# ---------------------------------------------------------------- main
def main():
    cfg = sidebar()
    st.title("Schedule something")

    events = load_events()
    render_upcoming(events)
    st.divider()

    request = st.text_input(
        "What would you like to schedule?",
        placeholder="e.g. schedule 30 min with Sarah next Tuesday afternoon",
    )

    if st.button("🔍 Find a slot", type="primary"):
        if not request.strip():
            st.error("Type a scheduling request first.")
            st.stop()
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            st.stop()

        with st.spinner("Parsing your request…"):
            intent = parse_request(request, provider=cfg["PROVIDER"], model=cfg["MODEL"],
                                   api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"])

        if intent.error:
            st.warning(f"Model error (using a safe default intent): {intent.error}")

        slot = find_slot(
            events,
            duration_min=intent.duration_min,
            earliest_date=date.fromisoformat(intent.earliest_date),
            latest_date=date.fromisoformat(intent.latest_date),
            time_of_day=intent.time_of_day,
            work_start=cfg["work_start"],
            work_end=cfg["work_end"],
        )
        st.session_state["intent"] = intent
        st.session_state["slot"] = (
            {"start": slot.start.isoformat(timespec="minutes"),
             "end": slot.end.isoformat(timespec="minutes")}
            if slot else None
        )

    intent = st.session_state.get("intent")
    slot = st.session_state.get("slot")

    if intent is not None:
        st.divider()
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Parsed intent**")
            st.json({
                "title": intent.title,
                "duration_min": intent.duration_min,
                "earliest_date": intent.earliest_date,
                "latest_date": intent.latest_date,
                "time_of_day": intent.time_of_day,
            })
        with c2:
            st.markdown("**Proposed slot**")
            if slot is None:
                st.error("No free slot found in that window. Try widening the dates "
                         "or relaxing the time of day.")
            else:
                st.success(f"**{intent.title}**\n\n{_fmt(slot['start'])} → "
                           f"{datetime.fromisoformat(slot['end']).strftime('%H:%M')}")

        if slot is not None:
            b1, b2 = st.columns(2)
            if b1.button("✅ Confirm & add", type="primary"):
                created = add_event(intent.title, slot["start"], slot["end"])
                st.session_state["last_created"] = created
                st.success("Added to your local calendar.")
                st.rerun()

            proposed = {"id": "proposed", "title": intent.title,
                        "start": slot["start"], "end": slot["end"]}
            b2.download_button(
                "⬇️ Download .ics",
                data=export_ics(proposed),
                file_name=f"{intent.title.replace(' ', '_')}.ics",
                mime="text/calendar",
            )

    created = st.session_state.get("last_created")
    if created:
        st.divider()
        st.markdown(f"**Last added:** {created['title']} — {_fmt(created['start'])}")
        st.download_button(
            "⬇️ Download .ics for that event",
            data=export_ics(created),
            file_name=f"{created['title'].replace(' ', '_')}.ics",
            mime="text/calendar",
            key="dl_created",
        )


if __name__ == "__main__":
    main()
