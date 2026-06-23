from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.ticket_assistant.config import DB_PATH, OUTPUT_DIR
from src.ticket_assistant.pipeline import run_pipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI ticket analysis assistant")
    parser.add_argument(
        "--input",
        default="data/tickets_sample.csv",
        help="Path to the input ticket file (.csv or .xlsx)",
    )
    parser.add_argument(
        "--report",
        default=str(OUTPUT_DIR / "ticket_analysis_report.xlsx"),
        help="Path to the generated Excel report",
    )
    parser.add_argument(
        "--faq",
        default=str(OUTPUT_DIR / "faq_knowledge_base.csv"),
        help="Path to the generated FAQ CSV",
    )
    parser.add_argument(
        "--ai-mode",
        choices=["auto", "llm", "offline"],
        default="auto",
        help="AI analysis mode: auto uses DeepSeek when configured and falls back to offline analysis",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = run_pipeline(
        input_path=Path(args.input),
        db_path=DB_PATH,
        report_path=Path(args.report),
        faq_path=Path(args.faq),
        ai_mode=args.ai_mode,
    )
    print(json.dumps(result.summary, ensure_ascii=False, indent=2))
    print(f"AI analysis source: {result.ai_source}")
    if result.ai_error:
        print(f"AI fallback reason: {result.ai_error}")
    print(f"Excel report: {result.report_path}")
    print(f"FAQ export: {result.faq_path}")


if __name__ == "__main__":
    main()
