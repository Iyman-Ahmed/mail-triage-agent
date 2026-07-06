"""Unit tests — no network or real keys needed."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
from agent import SourceSummary, synthesize  # noqa: E402
from fetcher import html_to_text, _extract_title  # noqa: E402


# ------------------------------------------------------------- fetcher: HTML->text
def test_html_to_text_strips_script_and_style():
    html = (
        "<html><head><style>.a{color:red}</style></head>"
        "<body><script>alert('x')</script><p>Hello world</p></body></html>"
    )
    text = html_to_text(html)
    assert "Hello world" in text
    assert "alert" not in text
    assert "color:red" not in text


def test_html_to_text_strips_tags_preserves_text():
    html = "<div><p>First para.</p><p>Second <b>bold</b> para.</p></div>"
    text = html_to_text(html)
    assert "First para." in text
    assert "Second bold para." in text
    assert "<" not in text and ">" not in text


def test_html_to_text_unescapes_entities():
    assert "Fish & Chips" in html_to_text("<p>Fish &amp; Chips</p>")


def test_html_to_text_collapses_whitespace():
    text = html_to_text("<p>a\n\n\n     b\t\tc</p>")
    assert "a b c" in text
    assert "\t" not in text


def test_html_to_text_empty():
    assert html_to_text("") == ""


def test_extract_title():
    assert _extract_title("<html><title>My Page</title></html>") == "My Page"


# ------------------------------------------------------------- agent: synthesize
class _FakeLLM:
    """Records the prompt it received and returns a canned brief with citations."""

    def __init__(self, response):
        self.response = response
        self.system = None
        self.prompt = None

    def __call__(self, system, prompt, *, provider, model, api_key, base_url):
        self.system = system
        self.prompt = prompt
        return self.response


def _summaries():
    return [
        SourceSummary(index=1, url="http://a.com", title="A", summary="Alpha facts."),
        SourceSummary(index=2, url="http://b.com", title="B", summary="Beta facts."),
    ]


def test_synthesize_produces_citations(monkeypatch):
    fake = _FakeLLM(
        "## Brief\nAlpha is important [1] and beta matters [2].\n\n"
        "## Sources\n[1] A — http://a.com\n[2] B — http://b.com"
    )
    monkeypatch.setattr(agent, "_call_llm", fake)
    out = synthesize(
        "Compare alpha and beta", _summaries(),
        provider="openai", model="m", api_key="", base_url="http://x",
    )
    assert "[1]" in out and "[2]" in out
    assert "## Sources" in out
    # The synthesis prompt must carry both numbered sources to the model.
    assert "[1]" in fake.prompt and "http://a.com" in fake.prompt
    assert "Compare alpha and beta" in fake.prompt


def test_synthesize_appends_sources_when_missing(monkeypatch):
    monkeypatch.setattr(agent, "_call_llm", _FakeLLM("Just a brief with [1] no sources block."))
    out = synthesize(
        "topic", _summaries(),
        provider="openai", model="m", api_key="", base_url=None,
    )
    assert "## Sources" in out
    assert "http://a.com" in out and "http://b.com" in out


def test_synthesize_never_raises_on_llm_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")

    monkeypatch.setattr(agent, "_call_llm", boom)
    out = synthesize(
        "topic", _summaries(),
        provider="openai", model="m", api_key="", base_url=None,
    )
    assert "Could not synthesize" in out
    assert "## Sources" in out  # fallback list still present


def test_synthesize_empty_summaries():
    assert "No sources" in synthesize(
        "topic", [], provider="openai", model="m", api_key="", base_url=None
    )


def test_summarize_source_never_raises_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("nope")

    monkeypatch.setattr(agent, "_call_llm", boom)
    out = agent.summarize_source(
        "some text", provider="openai", model="m", api_key="", base_url=None
    )
    assert out.startswith("[error]")


def test_summarize_source_empty_text():
    out = agent.summarize_source(
        "", provider="openai", model="m", api_key="", base_url=None
    )
    assert out.startswith("[error]")
