from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .ai_analysis import run_ai_analysis
from .analysis import (
    build_summary,
    category_statistics,
    faq_suggestions,
    priority_statistics,
    top_issue_keywords,
    trend_statistics,
)
from .data_processing import load_tickets
from .reporting import export_excel_report
from .storage import TicketRepository


@dataclass
class PipelineResult:
    cleaned_tickets: pd.DataFrame
    summary: dict[str, float | int | str]
    report_path: Path
    faq_path: Path
    ai_insights: pd.DataFrame
    issue_clusters: pd.DataFrame
    enhanced_faq: pd.DataFrame
    ai_source: str
    ai_error: str = ""


def run_pipeline(
    input_path: Path,
    db_path: Path,
    report_path: Path,
    faq_path: Path,
    ai_mode: str = "auto",
) -> PipelineResult:
    cleaned_tickets = load_tickets(str(input_path))

    repository = TicketRepository(db_path)
    repository.initialize()
    repository.replace_all(cleaned_tickets)

    summary = build_summary(cleaned_tickets)
    category_stats = category_statistics(cleaned_tickets)
    priority_stats = priority_statistics(cleaned_tickets)
    trend_stats = trend_statistics(cleaned_tickets)
    keyword_stats = top_issue_keywords(cleaned_tickets)
    basic_faq_stats = faq_suggestions(cleaned_tickets)
    ai_result = run_ai_analysis(cleaned_tickets, ai_mode=ai_mode)
    faq_stats = ai_result.enhanced_faq if not ai_result.enhanced_faq.empty else basic_faq_stats

    export_excel_report(
        output_path=report_path,
        summary=summary,
        category_stats=category_stats,
        priority_stats=priority_stats,
        trend_stats=trend_stats,
        keyword_stats=keyword_stats,
        faq_stats=faq_stats,
        cleaned_tickets=cleaned_tickets,
        ai_insights=ai_result.ai_insights,
        issue_clusters=ai_result.issue_clusters,
    )

    faq_path.parent.mkdir(parents=True, exist_ok=True)
    faq_stats.to_csv(faq_path, index=False, encoding="utf-8-sig")

    return PipelineResult(
        cleaned_tickets=cleaned_tickets,
        summary=summary,
        report_path=report_path,
        faq_path=faq_path,
        ai_insights=ai_result.ai_insights,
        issue_clusters=ai_result.issue_clusters,
        enhanced_faq=faq_stats,
        ai_source=ai_result.source,
        ai_error=ai_result.error,
    )
