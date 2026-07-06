"""Meeting Notes Agent — Streamlit UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

import config
from agent import extract_notes
from transcript import load_text

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]
SAMPLE_PATH = Path(__file__).parent / "sample_transcript.txt"

st.set_page_config(page_title="Meeting Notes Agent", page_icon="📝", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("📝 Meeting Notes Agent")
    st.sidebar.caption("Paste or upload a transcript; get a TL;DR, decisions, "
                       "action items, and open questions.")

    with st.sidebar.expander("AI model", expanded=True):
        provider_label = st.radio(
            "Provider",
            ["Claude (Anthropic)", "OpenAI-compatible (OpenAI / LM Studio / Ollama)"],
            index=0 if saved.get("PROVIDER", "claude") == "claude" else 1,
        )
        provider = "claude" if provider_label.startswith("Claude") else "openai"

        if provider == "claude":
            model = st.selectbox("Model", CLAUDE_MODELS,
                                 index=_safe_index(CLAUDE_MODELS, saved.get("MODEL"), 0))
            base_url = ""
            api_key = st.text_input("Anthropic API key", saved.get("API_KEY", ""),
                                    type="password")
        else:
            base_url = st.text_input("Base URL", saved.get("BASE_URL", "https://api.openai.com/v1"),
                                     help="OpenAI: https://api.openai.com/v1 · "
                                          "LM Studio: http://localhost:1234/v1 · "
                                          "Ollama: http://localhost:11434/v1")
            model = st.text_input("Model", saved.get("MODEL", "gpt-4o-mini"),
                                  help="e.g. gpt-4o-mini, or the model id loaded in LM Studio.")
            api_key = st.text_input("API key", saved.get("API_KEY", ""), type="password",
                                    help="Leave blank for local LM Studio / Ollama.")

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


# ---------------------------------------------------------------- markdown export
def notes_to_markdown(notes: dict) -> str:
    """Render a notes dict as a downloadable markdown document."""
    lines = ["# Meeting Notes", "", "## TL;DR", "", notes["summary"], ""]

    lines.append("## Decisions")
    lines.append("")
    if notes["decisions"]:
        lines.extend(f"- {d}" for d in notes["decisions"])
    else:
        lines.append("_None recorded._")
    lines.append("")

    lines.append("## Action Items")
    lines.append("")
    if notes["action_items"]:
        lines.append("| Owner | Task | Due |")
        lines.append("| --- | --- | --- |")
        for it in notes["action_items"]:
            owner = it.get("owner") or "—"
            due = it.get("due") or "—"
            task = it.get("task", "").replace("|", "\\|")
            lines.append(f"| {owner} | {task} | {due} |")
    else:
        lines.append("_None recorded._")
    lines.append("")

    lines.append("## Open Questions")
    lines.append("")
    if notes["open_questions"]:
        lines.extend(f"- {q}" for q in notes["open_questions"])
    else:
        lines.append("_None recorded._")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------- rendering
def render_notes(notes: dict) -> None:
    if notes.get("error"):
        st.warning(f"Model note: {notes['error']}")

    st.subheader("📌 TL;DR")
    st.write(notes["summary"])

    st.subheader("✅ Decisions")
    if notes["decisions"]:
        for d in notes["decisions"]:
            st.markdown(f"- {d}")
    else:
        st.caption("None recorded.")

    st.subheader("🎯 Action Items")
    if notes["action_items"]:
        st.dataframe(
            [
                {"Owner": it.get("owner") or "—",
                 "Task": it.get("task", ""),
                 "Due": it.get("due") or "—"}
                for it in notes["action_items"]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.caption("None recorded.")

    st.subheader("❓ Open Questions")
    if notes["open_questions"]:
        for q in notes["open_questions"]:
            st.markdown(f"- {q}")
    else:
        st.caption("None recorded.")


# ---------------------------------------------------------------- main
def main():
    cfg = sidebar()
    st.title("Transcript → structured notes")

    uploaded = st.file_uploader("Upload a transcript (.txt / .vtt / .srt)",
                                type=["txt", "vtt", "srt"])

    c1, c2 = st.columns([1, 1])
    if c1.button("📄 Load sample transcript"):
        if SAMPLE_PATH.exists():
            st.session_state["raw_text"] = SAMPLE_PATH.read_text()
        else:
            st.warning("sample_transcript.txt not found.")
    if c2.button("🧹 Clear text"):
        st.session_state["raw_text"] = ""

    if uploaded is not None:
        st.session_state["raw_text"] = uploaded.getvalue().decode("utf-8", errors="replace")
        st.session_state["upload_name"] = uploaded.name

    raw = st.text_area(
        "Transcript",
        value=st.session_state.get("raw_text", ""),
        height=280,
        placeholder="Paste your meeting transcript here, or upload a file above…",
    )

    if st.button("✨ Generate notes", type="primary"):
        filename = st.session_state.get("upload_name", "") if uploaded is not None else ""
        cleaned = load_text(raw, filename)
        if not cleaned.strip():
            st.error("Please paste a transcript or upload a file first.")
            return
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            return

        with st.spinner("Reading the transcript and writing notes…"):
            notes = extract_notes(
                cleaned,
                provider=cfg["PROVIDER"], model=cfg["MODEL"],
                api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"],
            )
        st.session_state["notes"] = notes

    notes = st.session_state.get("notes")
    if notes:
        st.divider()
        render_notes(notes)
        st.divider()
        st.download_button(
            "⬇️ Download notes.md",
            data=notes_to_markdown(notes),
            file_name="notes.md",
            mime="text/markdown",
        )


if __name__ == "__main__":
    main()
