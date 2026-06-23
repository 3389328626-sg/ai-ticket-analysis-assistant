from __future__ import annotations

import json
import os
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator

from .ai_analysis import DEFAULT_DEEPSEEK_BASE_URL, DEFAULT_DEEPSEEK_MODEL


@dataclass(frozen=True)
class ApiSettings:
    base_url: str
    model: str


DEFAULT_API_SETTINGS = ApiSettings(
    base_url=DEFAULT_DEEPSEEK_BASE_URL,
    model=DEFAULT_DEEPSEEK_MODEL,
)


def load_api_settings(settings_path: Path) -> ApiSettings:
    if not settings_path.exists():
        return DEFAULT_API_SETTINGS

    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_API_SETTINGS

    base_url = str(data.get("base_url", "") or "").strip() or DEFAULT_API_SETTINGS.base_url
    model = str(data.get("model", "") or "").strip() or DEFAULT_API_SETTINGS.model
    return ApiSettings(base_url=base_url, model=model)


def save_api_settings(settings_path: Path, settings: ApiSettings) -> None:
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


@contextmanager
def temporary_api_environment(api_key: str, settings: ApiSettings) -> Iterator[None]:
    keys = ["DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL"]
    old_values = {key: os.environ.get(key) for key in keys}

    try:
        normalized_key = api_key.strip()
        if normalized_key:
            os.environ["DEEPSEEK_API_KEY"] = normalized_key
        else:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        os.environ["DEEPSEEK_BASE_URL"] = settings.base_url.strip() or DEFAULT_API_SETTINGS.base_url
        os.environ["DEEPSEEK_MODEL"] = settings.model.strip() or DEFAULT_API_SETTINGS.model
        yield
    finally:
        for key, value in old_values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
