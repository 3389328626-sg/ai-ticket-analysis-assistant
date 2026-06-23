from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.ticket_assistant.run_history import (
    RunMetadata,
    create_run,
    list_runs,
    read_metadata,
    save_uploaded_file,
    write_metadata,
)


class RunHistoryTest(unittest.TestCase):
    def test_create_run_builds_expected_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            run = create_run(Path(temp_dir))

            self.assertTrue(run.run_dir.exists())
            self.assertEqual(run.db_path, run.run_dir / "tickets.db")
            self.assertEqual(run.report_path, run.run_dir / "ticket_analysis_report.xlsx")
            self.assertEqual(run.faq_path, run.run_dir / "faq_knowledge_base.csv")
            self.assertEqual(run.metadata_path, run.run_dir / "run_metadata.json")

    def test_save_uploaded_file_preserves_supported_extension(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            run = create_run(Path(temp_dir))

            saved = save_uploaded_file(run.run_dir, "原始工单.csv", b"ticket_id\nT-1\n")

            self.assertEqual(saved.name, "input.csv")
            self.assertEqual(saved.read_bytes(), b"ticket_id\nT-1\n")

    def test_save_uploaded_file_rejects_unsupported_extension(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            run = create_run(Path(temp_dir))

            with self.assertRaises(ValueError) as context:
                save_uploaded_file(run.run_dir, "tickets.txt", b"")

            self.assertIn("Unsupported upload type", str(context.exception))

    def test_metadata_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            run = create_run(Path(temp_dir))
            metadata = RunMetadata(
                run_id=run.run_id,
                created_at="2026-06-21T15:30:00",
                input_filename="tickets.csv",
                ai_mode="offline",
                status="success",
                ticket_count=12,
                ai_source="offline",
                ai_error="",
                error="",
            )

            write_metadata(run.metadata_path, metadata)
            loaded = read_metadata(run.metadata_path)

            self.assertEqual(loaded, metadata)
            raw = json.loads(run.metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(raw["input_filename"], "tickets.csv")

    def test_list_runs_returns_newest_first_and_skips_missing_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            runs_root = Path(temp_dir)
            old_run = create_run(runs_root, run_id="20260621_120000")
            new_run = create_run(runs_root, run_id="20260621_130000")
            create_run(runs_root, run_id="20260621_140000")

            write_metadata(
                old_run.metadata_path,
                RunMetadata(
                    run_id=old_run.run_id,
                    created_at="2026-06-21T12:00:00",
                    input_filename="old.csv",
                    ai_mode="offline",
                    status="failed",
                    ticket_count=0,
                    ai_source="",
                    ai_error="",
                    error="Missing required columns",
                ),
            )
            write_metadata(
                new_run.metadata_path,
                RunMetadata(
                    run_id=new_run.run_id,
                    created_at="2026-06-21T13:00:00",
                    input_filename="new.csv",
                    ai_mode="auto",
                    status="success",
                    ticket_count=20,
                    ai_source="offline",
                    ai_error="DEEPSEEK_API_KEY is not configured",
                    error="",
                ),
            )

            runs = list_runs(runs_root)

            self.assertEqual([run.run_id for run in runs], ["20260621_130000", "20260621_120000"])
            self.assertEqual(runs[1].status, "failed")


if __name__ == "__main__":
    unittest.main()
