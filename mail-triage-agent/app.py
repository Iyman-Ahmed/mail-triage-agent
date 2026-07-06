"""Mail Triage Agent — Streamlit UI.

Run:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

import config
from agent import triage_email
from email_client import fetch_unread

CLAUDE_MODELS = ["claude-haiku-4-5-20251001", "claude-sonnet-5", "claude-opus-4-8"]
CATEGORY_ORDER = ["Urgent", "Needs reply", "FYI", "Promotional"]
CATEGORY_STYLE = {
    "Urgent": ("🔴", "#c0392b"),
    "Needs reply": ("🟠", "#d35400"),
    "FYI": ("🔵", "#2980b9"),
    "Promotional": ("⚪", "#7f8c8d"),
}

st.set_page_config(page_title="Mail Triage Agent", page_icon="📬", layout="wide")


# ---------------------------------------------------------------- sidebar / config
def sidebar() -> dict:
    saved = config.load_env()
    st.sidebar.title("📬 Mail Triage Agent")
    st.sidebar.caption("Reads your unread mail, sorts it, and drafts replies. Never sends.")

    with st.sidebar.expander("1 · Email (IMAP)", expanded=True):
        imap_host = st.text_input("IMAP host", saved.get("IMAP_HOST", "imap.gmail.com"),
                                  help="Gmail: imap.gmail.com · Outlook: outlook.office365.com")
        imap_port = st.number_input("Port", value=int(saved.get("IMAP_PORT", 993) or 993))
        imap_user = st.text_input("Email address", saved.get("IMAP_USER", ""))
        imap_password = st.text_input("Password / app password", saved.get("IMAP_PASSWORD", ""),
                                      type="password",
                                      help="Gmail/Outlook require an app password, not your login password.")

    with st.sidebar.expander("2 · AI model", expanded=True):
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
            api_key = st.text_input("Anthropic API key", saved.get("API_KEY", ""), type="password")
        else:
            base_url = st.text_input("Base URL", saved.get("BASE_URL", "https://api.openai.com/v1"),
                                     help="OpenAI: https://api.openai.com/v1 · "
                                          "LM Studio: http://localhost:1234/v1 · "
                                          "Ollama: http://localhost:11434/v1")
            model = st.text_input("Model", saved.get("MODEL", "gpt-4o-mini"),
                                  help="e.g. gpt-4o-mini, or the model id loaded in LM Studio.")
            api_key = st.text_input("API key", saved.get("API_KEY", ""), type="password",
                                    help="Leave blank for local LM Studio / Ollama.")

    with st.sidebar.expander("3 · Reply style", expanded=False):
        user_name = st.text_input("Your name (signature)", saved.get("USER_NAME", ""))
        tone = st.selectbox("Tone", ["Professional", "Friendly", "Brief"],
                            index=_safe_index(["Professional", "Friendly", "Brief"], saved.get("TONE"), 0))

    limit = st.sidebar.slider("Unread emails to fetch", 1, 30, 10)

    cfg = {
        "IMAP_HOST": imap_host, "IMAP_PORT": str(imap_port), "IMAP_USER": imap_user,
        "IMAP_PASSWORD": imap_password, "PROVIDER": provider, "MODEL": model,
        "API_KEY": api_key, "BASE_URL": base_url, "USER_NAME": user_name, "TONE": tone,
        "limit": limit,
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


# ---------------------------------------------------------------- rendering
def render_card(res, mail):
    icon, color = CATEGORY_STYLE.get(res.category, ("⚪", "#7f8c8d"))
    header = f"{icon} **{mail.subject}** — {res.summary}"
    with st.expander(header):
        st.markdown(f"<span style='color:{color}'>**{res.category}**</span> · "
                    f"from {mail.sender}", unsafe_allow_html=True)
        if res.error:
            st.warning(f"Model error: {res.error}")
        with st.expander("Original email", expanded=False):
            st.text(mail.body[:3000] or "(empty)")
        if res.needs_reply and res.draft:
            st.markdown("**Suggested reply** (copy — nothing is sent):")
            st.text_area("draft", res.draft, height=180, key=f"draft_{mail.uid}",
                         label_visibility="collapsed")


# ---------------------------------------------------------------- main
def main():
    cfg = sidebar()
    st.title("Inbox triage")

    if st.button("📥 Fetch & Triage", type="primary"):
        if not cfg["IMAP_USER"] or not cfg["IMAP_PASSWORD"]:
            st.error("Enter your email address and password in the sidebar first.")
            return
        if cfg["PROVIDER"] == "claude" and not cfg["API_KEY"]:
            st.error("Enter your Anthropic API key in the sidebar.")
            return

        try:
            with st.spinner("Connecting and fetching unread mail…"):
                mails = fetch_unread(cfg["IMAP_HOST"], cfg["IMAP_USER"], cfg["IMAP_PASSWORD"],
                                     limit=cfg["limit"], port=int(cfg["IMAP_PORT"]))
        except Exception as exc:  # noqa: BLE001
            st.error(f"Could not connect / log in: {exc}")
            return

        if not mails:
            st.success("No unread emails 🎉")
            return

        results = []
        progress = st.progress(0.0, text="Triaging…")
        for i, mail in enumerate(mails, 1):
            res = triage_email(mail, provider=cfg["PROVIDER"], model=cfg["MODEL"],
                               api_key=cfg["API_KEY"], base_url=cfg["BASE_URL"],
                               tone=cfg["TONE"], name=cfg["USER_NAME"])
            results.append((res, mail))
            progress.progress(i / len(mails), text=f"Triaging… {i}/{len(mails)}")
        progress.empty()

        st.session_state["results"] = results

    results = st.session_state.get("results")
    if results:
        counts = {c: 0 for c in CATEGORY_ORDER}
        for res, _ in results:
            counts[res.category] = counts.get(res.category, 0) + 1
        cols = st.columns(len(CATEGORY_ORDER))
        for col, cat in zip(cols, CATEGORY_ORDER):
            col.metric(f"{CATEGORY_STYLE[cat][0]} {cat}", counts.get(cat, 0))

        for cat in CATEGORY_ORDER:
            group = [(r, m) for r, m in results if r.category == cat]
            if group:
                st.subheader(f"{CATEGORY_STYLE[cat][0]} {cat}")
                for res, mail in group:
                    render_card(res, mail)


if __name__ == "__main__":
    main()
