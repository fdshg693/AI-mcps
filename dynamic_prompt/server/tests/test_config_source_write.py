"""ConfigSource.write_text。GCS の実バケットは叩かない。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from dynamic_prompt.config_source import GCSConfigSource, LocalConfigSource


class TestLocalWriteText:
    def test_creates_parent_and_roundtrips_utf8(self, tmp_path: Path):
        src = LocalConfigSource(tmp_path)
        text = "label: フランス語\n"
        src.write_text("languages/fr.yaml", text)
        written = (tmp_path / "languages" / "fr.yaml").read_text(encoding="utf-8")
        assert written == text
        assert src.read_text("languages/fr.yaml") == text


class TestGCSWriteText:
    def test_uploads_with_same_key_and_yaml_content_type(self):
        src = GCSConfigSource(bucket="my-bucket", prefix="prompts")
        mock_blob = MagicMock()
        mock_bucket = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        src._bucket = mock_bucket

        src.write_text("languages/en.yaml", "code: en\n")

        mock_bucket.blob.assert_called_once_with("prompts/languages/en.yaml")
        mock_blob.upload_from_string.assert_called_once_with(
            "code: en\n",
            content_type="application/yaml",
        )

    def test_key_without_prefix(self):
        src = GCSConfigSource(bucket="my-bucket", prefix="")
        mock_blob = MagicMock()
        mock_bucket = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        src._bucket = mock_bucket

        src.write_text("/user_config.yaml", "native_language: ja\n")

        mock_bucket.blob.assert_called_once_with("user_config.yaml")
        mock_blob.upload_from_string.assert_called_once_with(
            "native_language: ja\n",
            content_type="application/yaml",
        )
