"""Pure pandas analysis over a categorized transactions DataFrame.

No LLM, no Streamlit, no network — just deterministic aggregation so it's easy
to unit test. Every public function takes and returns tidy DataFrames.

Expected input columns (after column-mapping in the UI):
  - "date"        : parseable date/datetime
  - "description" : free text
  - "amount"      : signed float (negative = spend, positive = income) OR
                    positive spend magnitudes — anomaly logic uses absolute value
  - "category"    : one of agent.CATEGORIES
"""
from __future__ import annotations

import pandas as pd

# Categories we treat as spending (everything except money coming in).
INCOME_CATEGORY = "Income"


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize types: parse dates, coerce amount to float, drop unusable rows."""
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    out["description"] = out["description"].astype(str)
    if "category" not in out.columns:
        out["category"] = "Other"
    out["category"] = out["category"].astype(str)
    # A row is only useful if it has a real amount.
    out = out.dropna(subset=["amount"]).reset_index(drop=True)
    # Absolute magnitude is convenient for spend math regardless of sign convention.
    out["abs_amount"] = out["amount"].abs()
    return out


def spend_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Total spend per category (excludes Income). Sorted high -> low.

    Returns columns: category, total.
    """
    spend = df[df["category"] != INCOME_CATEGORY]
    if spend.empty:
        return pd.DataFrame(columns=["category", "total"])
    grouped = (
        spend.groupby("category")["abs_amount"]
        .sum()
        .reset_index()
        .rename(columns={"abs_amount": "total"})
        .sort_values("total", ascending=False)
        .reset_index(drop=True)
    )
    return grouped


def spend_over_time(df: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """Total spend per time bucket (excludes Income).

    freq: pandas offset alias — "D" (day) or "W" (week).
    Returns columns: period, total  (period is a Timestamp).
    """
    spend = df[df["category"] != INCOME_CATEGORY].dropna(subset=["date"])
    if spend.empty:
        return pd.DataFrame(columns=["period", "total"])
    grouped = (
        spend.set_index("date")["abs_amount"]
        .resample(freq)
        .sum()
        .reset_index()
        .rename(columns={"date": "period", "abs_amount": "total"})
    )
    return grouped


def detect_anomalies(df: pd.DataFrame, sigma: float = 2.0, min_group: int = 3) -> pd.DataFrame:
    """Flag transactions whose |amount| exceeds mean + sigma*std WITHIN category.

    Guards against tiny/degenerate groups: a category needs at least `min_group`
    transactions (and a non-zero, defined std) before any of its rows can be
    flagged, so a category with one big charge isn't trivially "anomalous".

    Returns the flagged rows with an extra "threshold" column, sorted by how far
    over threshold they are (largest first).
    """
    spend = df[df["category"] != INCOME_CATEGORY]
    if spend.empty:
        return spend.assign(threshold=pd.Series(dtype=float))

    flagged_parts = []
    for category, group in spend.groupby("category"):
        if len(group) < min_group:
            continue
        vals = group["abs_amount"]
        # Robust (outlier-resistant) spread so a single huge charge doesn't
        # inflate the threshold and mask itself. 1.4826 scales MAD to ~std.
        median = vals.median()
        mad = (vals - median).abs().median()
        if mad and mad > 0:
            threshold = median + sigma * 1.4826 * mad
        else:
            std = vals.std()  # sample std; NaN if <2 rows
            if pd.isna(std) or std == 0:
                continue
            threshold = vals.mean() + sigma * std
        hits = group[vals > threshold].copy()
        if not hits.empty:
            hits["threshold"] = threshold
            flagged_parts.append(hits)

    if not flagged_parts:
        return spend.iloc[0:0].assign(threshold=pd.Series(dtype=float))

    flagged = pd.concat(flagged_parts, ignore_index=True)
    flagged["over_by"] = flagged["abs_amount"] - flagged["threshold"]
    return flagged.sort_values("over_by", ascending=False).drop(columns="over_by").reset_index(drop=True)


def summary_stats(df: pd.DataFrame) -> dict:
    """Headline numbers for a text summary. Returns a plain dict of floats/strs."""
    spend = df[df["category"] != INCOME_CATEGORY]
    income = df[df["category"] == INCOME_CATEGORY]
    total_spend = float(spend["abs_amount"].sum())
    total_income = float(income["abs_amount"].sum())
    by_cat = spend_by_category(df)
    top_category = by_cat.iloc[0]["category"] if not by_cat.empty else "—"
    return {
        "total_spend": total_spend,
        "total_income": total_income,
        "net": total_income - total_spend,
        "transaction_count": int(len(df)),
        "top_category": top_category,
    }
