"""Unit tests — no network or real keys needed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import _normalize, _parse_json, _build_prompt  # noqa: E402
from email_client import Email, _strip_html  # noqa: E402


def _sample_email():
    return Email(uid="1", sender="a@b.com", subject="Invoice due",
                 date="today", body="Please pay the invoice by Friday.")


def test_parse_plain_json():
    data = _parse_json('{"category":"Urgent","summary":"s","needs_reply":true,"draft":"hi"}')
    assert data["category"] == "Urgent"


def test_parse_json_with_code_fence():
    text = '```json\n{"category":"FYI","summary":"s","needs_reply":false,"draft":""}\n```'
    assert _parse_json(text)["category"] == "FYI"


def test_parse_json_with_prose():
    text = 'Sure! Here you go:\n{"category":"FYI","summary":"s","needs_reply":false,"draft":""}\nHope that helps.'
    assert _parse_json(text)["needs_reply"] is False


def test_normalize_invalid_category_defaults():
    res = _normalize({"category": "banana", "summary": "x", "needs_reply": False})
    assert res.category == "FYI"


def test_normalize_loose_category_match():
    res = _normalize({"category": "this is urgent!!", "summary": "x", "needs_reply": True, "draft": "d"})
    assert res.category == "Urgent"


def test_normalize_clears_draft_when_no_reply():
    res = _normalize({"category": "FYI", "summary": "x", "needs_reply": False, "draft": "leftover"})
    assert res.draft == ""


def test_build_prompt_includes_fields():
    p = _build_prompt(_sample_email(), tone="Friendly", name="Iyman")
    assert "Invoice due" in p and "Iyman" in p and "friendly" in p


def test_strip_html():
    assert _strip_html("<p>Hello <b>world</b></p>") == "Hello world"
