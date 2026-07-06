"""Unit tests — no network or real keys needed."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import (  # noqa: E402
    _normalize,
    _parse_json,
    _normalize_action_items,
    extract_notes,
)
from transcript import load_text  # noqa: E402


# ---------------------------------------------------------------- transcript.py
SAMPLE_VTT = """WEBVTT

NOTE recorded by bot

1
00:00:01.000 --> 00:00:04.000
<v Alice>Welcome everyone to the standup.

2
00:00:04.500 --> 00:00:07.000
Bob: We shipped the login fix yesterday.

3
00:00:07.000 --> 00:00:09.000
Bob: We shipped the login fix yesterday.
"""

SAMPLE_SRT = """1
00:00:01,000 --> 00:00:04,000
Welcome everyone to the standup.

2
00:00:04,500 --> 00:00:07,000
We shipped the login fix yesterday.
"""


def test_load_text_strips_vtt():
    out = load_text(SAMPLE_VTT, "meeting.vtt")
    assert "WEBVTT" not in out
    assert "-->" not in out
    assert "00:00:01" not in out
    assert "NOTE" not in out
    assert "<v Alice>" not in out
    assert "Welcome everyone to the standup." in out
    assert "We shipped the login fix yesterday." in out
    # Consecutive duplicate caption line collapsed.
    assert out.count("We shipped the login fix yesterday.") == 1


def test_load_text_strips_srt():
    out = load_text(SAMPLE_SRT, "meeting.srt")
    assert "-->" not in out
    assert "00:00:01" not in out
    # Cue numbers removed, prose kept.
    assert "Welcome everyone to the standup." in out
    assert "We shipped the login fix yesterday." in out
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert lines == ["Welcome everyone to the standup.",
                     "We shipped the login fix yesterday."]


def test_load_text_plain_passthrough():
    raw = "Alice: hi\nBob: hello\n\n\nAlice: bye"
    out = load_text(raw, "notes.txt")
    assert "Alice: hi" in out and "Bob: hello" in out and "Alice: bye" in out


def test_load_text_detects_vtt_without_filename():
    out = load_text(SAMPLE_VTT, "")
    assert "WEBVTT" not in out and "-->" not in out


# ---------------------------------------------------------------- JSON parsing
def test_parse_plain_json():
    data = _parse_json('{"summary":"s","decisions":[],"action_items":[],"open_questions":[]}')
    assert data["summary"] == "s"


def test_parse_json_with_code_fence():
    text = '```json\n{"summary":"s","decisions":["d"],"action_items":[],"open_questions":[]}\n```'
    assert _parse_json(text)["decisions"] == ["d"]


def test_parse_json_with_prose():
    text = 'Sure! Here are the notes:\n{"summary":"s","decisions":[]}\nHope that helps.'
    assert _parse_json(text)["summary"] == "s"


# ---------------------------------------------------------------- normalization
def test_normalize_full_shape():
    data = {
        "summary": "We met about launch.",
        "decisions": ["Ship on Friday"],
        "action_items": [{"owner": "Bob", "task": "Fix bug", "due": "Thu"}],
        "open_questions": ["Who owns marketing?"],
    }
    notes = _normalize(data)
    assert notes["summary"] == "We met about launch."
    assert notes["decisions"] == ["Ship on Friday"]
    assert notes["action_items"][0]["owner"] == "Bob"
    assert notes["open_questions"] == ["Who owns marketing?"]
    assert notes["error"] is None


def test_normalize_missing_keys_default_empty():
    notes = _normalize({})
    assert notes["summary"] == "(no summary)"
    assert notes["decisions"] == []
    assert notes["action_items"] == []
    assert notes["open_questions"] == []


def test_normalize_action_items_from_strings():
    items = _normalize_action_items(["Do the thing", {"task": "Email client", "owner": "Ann"}])
    assert items[0] == {"owner": "", "task": "Do the thing", "due": ""}
    assert items[1] == {"owner": "Ann", "task": "Email client", "due": ""}


def test_normalize_action_items_drops_empty_tasks():
    items = _normalize_action_items([{"owner": "X", "task": ""}, {"owner": "Y", "task": "Real"}])
    assert len(items) == 1 and items[0]["task"] == "Real"


# ---------------------------------------------------------------- extract_notes
GOOD_JSON = (
    '{"summary":"Team agreed to ship.",'
    '"decisions":["Ship Friday"],'
    '"action_items":[{"owner":"Bob","task":"Fix login","due":"Thu"}],'
    '"open_questions":["Budget?"]}'
)


def test_extract_notes_openai_mocked():
    with patch("agent._call_openai", return_value=GOOD_JSON):
        notes = extract_notes("some transcript", provider="openai",
                              model="m", api_key="", base_url="http://x")
    assert notes["summary"] == "Team agreed to ship."
    assert notes["decisions"] == ["Ship Friday"]
    assert notes["action_items"][0]["owner"] == "Bob"
    assert notes["error"] is None


def test_extract_notes_claude_mocked_with_fence():
    fenced = f"```json\n{GOOD_JSON}\n```"
    with patch("agent._call_claude", return_value=fenced):
        notes = extract_notes("t", provider="claude", model="m", api_key="k")
    assert notes["open_questions"] == ["Budget?"]


def test_extract_notes_malformed_response_falls_back():
    with patch("agent._call_openai", return_value="I could not do that, sorry."):
        notes = extract_notes("t", provider="openai", model="m", api_key="")
    # Never raises; returns a valid shape with an error flag.
    assert notes["error"] is not None
    assert notes["decisions"] == []
    assert notes["action_items"] == []
    # Raw text preserved in the summary so nothing is lost.
    assert "could not" in notes["summary"].lower()


def test_extract_notes_call_exception_becomes_error():
    with patch("agent._call_openai", side_effect=RuntimeError("boom")):
        notes = extract_notes("t", provider="openai", model="m", api_key="")
    assert notes["error"] == "boom"
    assert notes["action_items"] == []


def test_extract_notes_empty_transcript():
    notes = extract_notes("   ", provider="openai", model="m", api_key="")
    assert notes["error"] == "Transcript is empty."
