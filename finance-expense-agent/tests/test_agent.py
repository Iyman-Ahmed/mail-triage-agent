"""Unit tests — no network or real keys needed."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
import analysis  # noqa: E402
from agent import (  # noqa: E402
    _build_prompt,
    _normalize_batch,
    _normalize_category,
    _parse_json_array,
    categorize_transactions,
)


# ---------------------------------------------------------------- agent: parsing
def test_parse_plain_json_array():
    assert _parse_json_array('["Groceries","Dining"]') == ["Groceries", "Dining"]


def test_parse_json_array_with_code_fence():
    text = '```json\n["Transport","Utilities"]\n```'
    assert _parse_json_array(text) == ["Transport", "Utilities"]


def test_parse_json_array_with_prose():
    text = 'Sure! Here you go:\n["Health","Income"]\nHope that helps.'
    assert _parse_json_array(text) == ["Health", "Income"]


def test_normalize_category_exact():
    assert _normalize_category("Groceries") == "Groceries"


def test_normalize_category_loose_and_default():
    assert _normalize_category("groceries") == "Groceries"
    assert _normalize_category("this is dining out") == "Dining"
    assert _normalize_category("banana") == "Other"


def test_normalize_batch_pads_short_response():
    # Wrong-length (too short): missing slots default to "Other".
    out = _normalize_batch(["Groceries"], expected=3)
    assert out == ["Groceries", "Other", "Other"]


def test_normalize_batch_truncates_long_response():
    out = _normalize_batch(["Groceries", "Dining", "Transport", "Health"], expected=2)
    assert out == ["Groceries", "Dining"]


def test_build_prompt_includes_descriptions_and_count():
    p = _build_prompt(["WHOLEFOODS", "UBER TRIP"])
    assert "WHOLEFOODS" in p and "UBER TRIP" in p
    assert "exactly 2 elements" in p


# ---------------------------------------------------------------- agent: batch path (mocked LLM)
def _patch_openai(monkeypatch, raw_response: str):
    """Patch the low-level OpenAI call so no network happens."""
    monkeypatch.setattr(agent, "_call_openai", lambda *a, **k: raw_response)


def test_categorize_batch_happy_path(monkeypatch):
    _patch_openai(monkeypatch, '["Groceries","Transport","Income"]')
    res = categorize_transactions(
        ["Trader Joes", "Uber", "Payroll deposit"],
        provider="openai", model="m", api_key="", base_url="http://x/v1",
    )
    assert res["error"] is None
    assert res["categories"] == ["Groceries", "Transport", "Income"]


def test_categorize_batch_wrong_length_fallback(monkeypatch):
    # Model returns only 1 category for 3 descriptions -> pad with "Other".
    _patch_openai(monkeypatch, '["Groceries"]')
    res = categorize_transactions(
        ["a", "b", "c"],
        provider="openai", model="m", api_key="", base_url="http://x/v1",
    )
    assert res["categories"] == ["Groceries", "Other", "Other"]
    assert res["error"] is None


def test_categorize_never_raises_on_bad_json(monkeypatch):
    _patch_openai(monkeypatch, "the model said something useless")
    res = categorize_transactions(
        ["a", "b"],
        provider="openai", model="m", api_key="", base_url="http://x/v1",
    )
    assert res["categories"] == ["Other", "Other"]
    assert res["error"] is not None


def test_categorize_empty_input():
    res = categorize_transactions([], provider="openai", model="m", api_key="")
    assert res == {"categories": [], "error": None}


def test_categorize_chunks_multiple_calls(monkeypatch):
    calls = []

    def fake_chunk(descs, **kwargs):
        calls.append(list(descs))
        return ["Other"] * len(descs)

    monkeypatch.setattr(agent, "_categorize_chunk", fake_chunk)
    res = categorize_transactions(
        ["a", "b", "c", "d", "e"],
        provider="openai", model="m", api_key="", chunk_size=2,
    )
    assert len(res["categories"]) == 5
    assert [len(c) for c in calls] == [2, 2, 1]  # chunked correctly


# ---------------------------------------------------------------- analysis (pure pandas)
def _sample_df():
    return pd.DataFrame({
        "date": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-08", "2024-01-09", "2024-01-10"],
        "description": ["Groc A", "Groc B", "Groc C", "Groc D", "Salary", "Uber"],
        "amount": [-20.0, -22.0, -18.0, -500.0, 3000.0, -15.0],
        "category": ["Groceries", "Groceries", "Groceries", "Groceries", "Income", "Transport"],
    })


def test_prepare_types_and_abs():
    df = analysis.prepare(_sample_df())
    assert str(df["date"].dtype).startswith("datetime")
    assert df["abs_amount"].min() >= 0
    assert (df["abs_amount"] == df["amount"].abs()).all()


def test_spend_by_category_excludes_income_and_sorts():
    df = analysis.prepare(_sample_df())
    by_cat = analysis.spend_by_category(df)
    assert "Income" not in by_cat["category"].values
    # Groceries total = 20+22+18+500 = 560, the largest -> first row.
    assert by_cat.iloc[0]["category"] == "Groceries"
    assert by_cat.iloc[0]["total"] == 560.0


def test_spend_over_time_daily_and_weekly():
    df = analysis.prepare(_sample_df())
    daily = analysis.spend_over_time(df, freq="D")
    assert not daily.empty
    assert daily["total"].sum() == 575.0  # all spend, income excluded
    weekly = analysis.spend_over_time(df, freq="W")
    assert weekly["total"].sum() == 575.0


def test_detect_anomalies_flags_large_charge():
    df = analysis.prepare(_sample_df())
    anomalies = analysis.detect_anomalies(df)
    # The -500 grocery charge is far above the Groceries mean+2std.
    assert (anomalies["description"] == "Groc D").any()
    assert "threshold" in anomalies.columns


def test_detect_anomalies_guards_tiny_groups():
    # Transport has only 1 row -> can never be flagged.
    df = analysis.prepare(_sample_df())
    anomalies = analysis.detect_anomalies(df)
    assert "Transport" not in anomalies["category"].values


def test_detect_anomalies_empty_when_uniform():
    df = analysis.prepare(pd.DataFrame({
        "date": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"],
        "description": ["a", "b", "c", "d"],
        "amount": [-10.0, -10.0, -10.0, -10.0],
        "category": ["Dining"] * 4,
    }))
    assert analysis.detect_anomalies(df).empty


def test_summary_stats():
    df = analysis.prepare(_sample_df())
    stats = analysis.summary_stats(df)
    assert stats["total_spend"] == 575.0
    assert stats["total_income"] == 3000.0
    assert stats["net"] == 2425.0
    assert stats["top_category"] == "Groceries"
    assert stats["transaction_count"] == 6
