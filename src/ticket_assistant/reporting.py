from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Font


def export_excel_report(
    output_path: Path,
    summary: dict[str, float | int | str],
    category_stats: pd.DataFrame,
    priority_stats: pd.DataFrame,
    trend_stats: pd.DataFrame,
    keyword_stats: pd.DataFrame,
    faq_stats: pd.DataFrame,
    cleaned_tickets: pd.DataFrame,
    ai_insights: pd.DataFrame | None = None,
    issue_clusters: pd.DataFrame | None = None,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    summary_df = pd.DataFrame(
        [{"metric": key, "value": value} for key, value in summary.items()]
    )

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        category_stats.to_excel(writer, sheet_name="Category Stats", index=False)
        priority_stats.to_excel(writer, sheet_name="Priority Stats", index=False)
        trend_stats.to_excel(writer, sheet_name="Trend Stats", index=False)
        keyword_stats.to_excel(writer, sheet_name="Keywords", index=False)
        if ai_insights is not None:
            ai_insights.to_excel(writer, sheet_name="AI Insights", index=False)
        if issue_clusters is not None:
            issue_clusters.to_excel(writer, sheet_name="Similar Issues", index=False)
        faq_stats.to_excel(writer, sheet_name="FAQ", index=False)
        cleaned_tickets.to_excel(writer, sheet_name="Cleaned Tickets", index=False)

    workbook = load_workbook(output_path)
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column_cells in sheet.columns:
            max_length = max(len(str(cell.value or "")) for cell in column_cells)
            sheet.column_dimensions[column_cells[0].column_letter].width = min(max_length + 2, 40)
    workbook.save(output_path)
