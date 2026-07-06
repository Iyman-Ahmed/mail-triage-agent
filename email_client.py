"""IMAP email fetching + parsing. Provider-agnostic (works with any IMAP server)."""
from __future__ import annotations

import email
import imaplib
from dataclasses import dataclass
from email.header import decode_header, make_header
from email.message import Message


@dataclass
class Email:
    uid: str
    sender: str
    subject: str
    date: str
    body: str


def _decode(value: str | None) -> str:
    """Decode RFC 2047 encoded header values (e.g. =?UTF-8?...?=) to plain text."""
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _extract_body(msg: Message) -> str:
    """Return the best-effort plaintext body of an email message."""
    if msg.is_multipart():
        # Prefer text/plain; fall back to text/html stripped of tags.
        plain, html = None, None
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp:
                continue
            if ctype == "text/plain" and plain is None:
                plain = _payload_to_text(part)
            elif ctype == "text/html" and html is None:
                html = _payload_to_text(part)
        text = plain if plain else _strip_html(html or "")
    else:
        text = _payload_to_text(msg)
        if msg.get_content_type() == "text/html":
            text = _strip_html(text)
    return text.strip()


def _payload_to_text(part: Message) -> str:
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except (LookupError, TypeError):
        return payload.decode("utf-8", errors="replace")


def _strip_html(html: str) -> str:
    """Very small HTML-to-text fallback (no external deps)."""
    import re

    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_unread(
    host: str,
    user: str,
    password: str,
    limit: int = 10,
    port: int = 993,
    mailbox: str = "INBOX",
) -> list[Email]:
    """Connect over IMAP-SSL and return the most recent `limit` unread emails.

    Raises imaplib.IMAP4.error / OSError on connection or auth failure; the UI
    surfaces these as friendly messages.
    """
    conn = imaplib.IMAP4_SSL(host, port)
    try:
        conn.login(user, password)
        conn.select(mailbox)
        typ, data = conn.search(None, "UNSEEN")
        if typ != "OK":
            return []
        uids = data[0].split()
        # Newest first, capped at `limit`. Use BODY.PEEK so we don't mark as read.
        uids = list(reversed(uids))[: max(0, limit)]
        emails: list[Email] = []
        for uid in uids:
            typ, msg_data = conn.fetch(uid, "(BODY.PEEK[])")
            if typ != "OK" or not msg_data or not msg_data[0]:
                continue
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)
            emails.append(
                Email(
                    uid=uid.decode(),
                    sender=_decode(msg.get("From")),
                    subject=_decode(msg.get("Subject")) or "(no subject)",
                    date=_decode(msg.get("Date")),
                    body=_extract_body(msg),
                )
            )
        return emails
    finally:
        try:
            conn.logout()
        except Exception:
            pass
