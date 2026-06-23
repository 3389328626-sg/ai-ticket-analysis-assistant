from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path


SUPPORTED_UPLOAD_SUFFIXES = {".csv", ".xlsx", ".xls"}


@dataclass(frozen=True)
class RunPaths:
    run_id: str
    run_dir: Path
    db_path: Path
    report_path: Path
    faq_path: Path
    metadata_path: Path


@dataclass(frozen=True)
class RunMetadata:
    run_id: str
    created_at: str
    input_filename: str
    ai_mode: str
    status: str
    ticket_count: int
    ai_source: str
    ai_error: str
    error: str


def create_run(runs_root: Path, run_id: str | None = None) -> RunPaths:
    runs_root.mkdir(parents=True, exist_ok=True)
    resolved_run_id = run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = _unique_run_dir(runs_root, resolved_run_id)
    run_dir.mkdir(parents=True, exist_ok=False)
    return paths_for_run(run_dir)


def paths_for_run(run_dir: Path) -> RunPaths:
    return RunPaths(
        run_id=run_dir.name,
        run_dir=run_dir,
        db_path=run_dir / "tickets.db",
        report_path=run_dir / "ticket_analysis_report.xlsx",
        faq_path=run_dir / "faq_knowledge_base.csv",
        metadata_path=run_dir / "run_metadata.json",
    )


def save_uploaded_file(run_dir: Path, original_name: str, content: bytes) -> Path:
    suffix = Path(original_name).suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_SUFFIXES:
        raise ValueError(f"Unsupported upload type: {original_name}")
    saved_path = run_dir / f"input{suffix}"
    saved_path.write_bytes(content)
    return saved_path


def write_metadata(metadata_path: Path, metadata: RunMetadata) -> None:
    metadata_path.write_text(
        json.dumps(asdict(metadata), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def read_metadata(metadata_path: Path) -> RunMetadata:
    data = json.loads(metadata_path.read_text(encoding="utf-8"))
    return RunMetadata(
        run_id=str(data.get("run_id", "")),
        created_at=str(data.get("created_at", "")),
        input_filename=str(data.get("input_filename", "")),
        ai_mode=str(data.get("ai_mode", "")),
        status=str(data.get("status", "")),
        ticket_count=int(data.get("ticket_count", 0) or 0),
        ai_source=str(data.get("ai_source", "")),
        ai_error=str(data.get("ai_error", "")),
        error=str(data.get("error", "")),
    )


def list_runs(runs_root: Path) -> list[RunMetadata]:
    if not runs_root.exists():
        return []

    runs: list[RunMetadata] = []
    for run_dir in runs_root.iterdir():
        metadata_path = run_dir / "run_metadata.json"
        if run_dir.is_dir() and metadata_path.exists():
            runs.append(read_metadata(metadata_path))

    return sorted(runs, key=lambda item: item.created_at, reverse=True)


def _unique_run_dir(runs_root: Path, base_run_id: str) -> Path:
    candidate = runs_root / base_run_id
    if not candidate.exists():
        return candidate

    index = 1
    while True:
        candidate = runs_root / f"{base_run_id}_{index:02d}"
        if not candidate.exists():
            return candidate
        index += 1
