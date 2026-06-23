from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from src.ticket_assistant.api_settings import (
    DEFAULT_API_SETTINGS,
    ApiSettings,
    load_api_settings,
    save_api_settings,
    temporary_api_environment,
)


class ApiSettingsTest(unittest.TestCase):
    def test_missing_settings_file_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings = load_api_settings(Path(temp_dir) / "api_settings.json")

        self.assertEqual(settings, DEFAULT_API_SETTINGS)

    def test_saved_settings_can_be_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "api_settings.json"
            save_api_settings(
                settings_path,
                ApiSettings(base_url="https://example.com", model="deepseek-test"),
            )

            loaded = load_api_settings(settings_path)

        self.assertEqual(loaded.base_url, "https://example.com")
        self.assertEqual(loaded.model, "deepseek-test")

    def test_invalid_json_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "api_settings.json"
            settings_path.write_text("{bad json", encoding="utf-8")

            settings = load_api_settings(settings_path)

        self.assertEqual(settings, DEFAULT_API_SETTINGS)

    def test_api_key_is_not_persisted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            settings_path = Path(temp_dir) / "api_settings.json"
            save_api_settings(
                settings_path,
                ApiSettings(
                    base_url="https://api.deepseek.com",
                    model="deepseek-v4-flash",
                ),
            )
            raw = json.loads(settings_path.read_text(encoding="utf-8"))

        self.assertNotIn("api_key", raw)
        self.assertEqual(set(raw), {"base_url", "model"})

    def test_temporary_api_environment_restores_previous_values(self) -> None:
        old_values = {
            "DEEPSEEK_API_KEY": os.environ.get("DEEPSEEK_API_KEY"),
            "DEEPSEEK_BASE_URL": os.environ.get("DEEPSEEK_BASE_URL"),
            "DEEPSEEK_MODEL": os.environ.get("DEEPSEEK_MODEL"),
        }
        os.environ["DEEPSEEK_API_KEY"] = "old-key"
        os.environ["DEEPSEEK_BASE_URL"] = "https://old.example.com"
        os.environ["DEEPSEEK_MODEL"] = "old-model"

        try:
            with temporary_api_environment(
                api_key="new-key",
                settings=ApiSettings(
                    base_url="https://new.example.com",
                    model="new-model",
                ),
            ):
                self.assertEqual(os.environ["DEEPSEEK_API_KEY"], "new-key")
                self.assertEqual(os.environ["DEEPSEEK_BASE_URL"], "https://new.example.com")
                self.assertEqual(os.environ["DEEPSEEK_MODEL"], "new-model")

            self.assertEqual(os.environ["DEEPSEEK_API_KEY"], "old-key")
            self.assertEqual(os.environ["DEEPSEEK_BASE_URL"], "https://old.example.com")
            self.assertEqual(os.environ["DEEPSEEK_MODEL"], "old-model")
        finally:
            for key, value in old_values.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_temporary_api_environment_without_key_leaves_key_unset(self) -> None:
        old_key = os.environ.pop("DEEPSEEK_API_KEY", None)
        try:
            with temporary_api_environment(
                api_key="",
                settings=ApiSettings(
                    base_url="https://new.example.com",
                    model="new-model",
                ),
            ):
                self.assertNotIn("DEEPSEEK_API_KEY", os.environ)
                self.assertEqual(os.environ["DEEPSEEK_BASE_URL"], "https://new.example.com")
                self.assertEqual(os.environ["DEEPSEEK_MODEL"], "new-model")
        finally:
            if old_key is not None:
                os.environ["DEEPSEEK_API_KEY"] = old_key


if __name__ == "__main__":
    unittest.main()
