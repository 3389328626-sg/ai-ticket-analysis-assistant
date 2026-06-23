from __future__ import annotations

from collections import Counter

import pandas as pd

from .ai_analysis import tokenize_mixed_text


def build_summary(df: pd.DataFrame) -> dict[str, float | int | str]:
    closed_tickets = df[df["status"] == "Closed"]
    return {
        "ticket_count": int(df["ticket_id"].nunique()),
        "category_count": int(df["category"].nunique()),
        "avg_resolution_hours": round(float(closed_tickets["resolution_hours"].mean() or 0), 2),
        "high_priority_count": int((df["priority"] == "High").sum()),
        "top_category": (
            df["category"].mode().iat[0] if not df["category"].mode().empty else "N/A"
        ),
    }


def category_statistics(df: pd.DataFrame) -> pd.DataFrame:
    stats = (
        df.groupby("category")
        .agg(
            ticket_count=("ticket_id", "count"),
            closed_count=("status", lambda s: int((s == "Closed").sum())),
            avg_resolution_hours=("resolution_hours", "mean"),
        )
        .reset_index()
    )
    stats["avg_resolution_hours"] = stats["avg_resolution_hours"].round(2)
    return stats.sort_values(["ticket_count", "avg_resolution_hours"], ascending=[False, True])


def priority_statistics(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("priority")
        .agg(ticket_count=("ticket_id", "count"))
        .reset_index()
        .sort_values("ticket_count", ascending=False)
    )


def trend_statistics(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby(["created_month", "category"])
        .agg(ticket_count=("ticket_id", "count"))
        .reset_index()
        .sort_values(["created_month", "ticket_count"], ascending=[True, False])
    )


def top_issue_keywords(df: pd.DataFrame, limit: int = 10) -> pd.DataFrame:
    words: list[str] = []
    for text in df["issue_summary"].fillna("").astype(str):
        words.extend(tokenize_mixed_text(text))

    keyword_counts = Counter(words).most_common(limit)
    return pd.DataFrame(keyword_counts, columns=["keyword", "count"])


def faq_suggestions(df: pd.DataFrame, min_frequency: int = 2) -> pd.DataFrame:
    grouped = (
        df.groupby(["category", "issue_summary"])
        .agg(
            frequency=("ticket_id", "count"),
            example_resolution=("resolution", "first"),
        )
        .reset_index()
    )
    grouped = grouped[grouped["frequency"] >= min_frequency].copy()
    has_chinese = grouped["issue_summary"].astype(str).map(_contains_chinese)
    grouped["faq_question"] = "How to handle: " + grouped["issue_summary"]
    grouped.loc[has_chinese, "faq_question"] = "如何处理：" + grouped.loc[has_chinese, "issue_summary"]
    grouped["faq_answer"] = grouped["example_resolution"]
    grouped["source"] = "basic"
    grouped = grouped.sort_values(["frequency", "category"], ascending=[False, True])
    return grouped[
        ["category", "frequency", "faq_question", "faq_answer", "source"]
    ].reset_index(drop=True)


def _contains_chinese(text: str) -> bool:
    return any("\u4e00" <= character <= "\u9fff" for character in text)
