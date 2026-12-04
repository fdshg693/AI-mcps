"""設定 YAML の保存前検証。ストレージは変えない。"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from dynamic_prompt.config_validate import validate_candidate, validate_source

_CLI_PATH = Path(__file__).resolve().parents[1] / "validate.py"


def _cli_validate() -> list[str]:
    spec = importlib.util.spec_from_file_location("prompts_validate_cli", _CLI_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate()


class MemorySource:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = dict(files)
        self.writes: list[str] = []

    def read_text(self, relative_path: str) -> str:
        return self.files[relative_path]

    def write_text(self, relative_path: str, text: str) -> None:
        self.writes.append(relative_path)
        self.files[relative_path] = text

    def list_yaml(self, subdir: str) -> list[str]:
        prefix = subdir.strip("/") + "/"
        return sorted(
            path for path in self.files if path.startswith(prefix) and path.endswith(".yaml")
        )


def valid_files() -> dict[str, str]:
    return {
        "user_config.yaml": "native_language: ja\nmemory_test_period_hours: 24\n",
        "app_config.yaml": (
            "vocab_get_limit: 5\nquiz_server_port: 8765\nquiz_server_port_pool_size: 3\n"
        ),
        "instructions.yaml": (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {native_language}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
        ),
        "languages/_default.yaml": (
            "code: _default\nlabel: Unknown\nuser_level: beginner\nteaching_guide: simple\n"
        ),
        "languages/en.yaml": (
            "code: en\nlabel: English\naliases: [eng]\nuser_level: native\nteaching_guide: explain\n"
        ),
    }


def _errors(files: dict[str, str]) -> list[str]:
    source = MemorySource(files)
    errors = validate_source(source)
    assert source.writes == []
    return errors


class TestValidSet:
    def test_sample_passes_without_writing(self):
        source = MemorySource(valid_files())
        before = dict(source.files)
        assert validate_source(source) == []
        assert source.files == before
        assert source.writes == []

    def test_aliases_may_be_omitted(self):
        files = valid_files()
        files["languages/en.yaml"] = (
            "code: en\nlabel: English\nuser_level: native\nteaching_guide: explain\n"
        )
        assert _errors(files) == []

    def test_new_instruction_name_passes(self):
        files = valid_files()
        files["instructions.yaml"] += (
            "extra_help:\n"
            "  description: more\n"
            '  template: "plain"\n'
            "  requires_language: false\n"
            "  variables: {}\n"
        )
        assert _errors(files) == []

    def test_new_language_file_passes(self):
        source = MemorySource(valid_files())
        content = "code: de\nlabel: German\nuser_level: beginner\nteaching_guide: short\n"
        assert validate_candidate(source, "languages/de.yaml", content=content) == []
        assert "languages/de.yaml" not in source.files
        assert source.writes == []

    def test_zero_hours_and_max_port_pass(self):
        files = valid_files()
        files["user_config.yaml"] = "native_language: ja\nmemory_test_period_hours: 0\n"
        files["app_config.yaml"] = (
            "vocab_get_limit: 1\nquiz_server_port: 65535\nquiz_server_port_pool_size: 1\n"
        )
        assert _errors(files) == []


class TestRejections:
    def test_yaml_and_mapping_failures(self):
        files = valid_files()
        files["user_config.yaml"] = ":\n  - ["
        assert any(
            error.startswith("user_config.yaml: YAML を読めません") for error in _errors(files)
        )

        files = valid_files()
        files["app_config.yaml"] = "- just-a-list\n"
        assert _errors(files) == ["app_config.yaml: マッピングである必要があります"]

    def test_missing_field_that_default_would_fill(self):
        files = valid_files()
        files["user_config.yaml"] = "native_language: ja\n"
        assert _errors(files) == ["user_config.yaml: memory_test_period_hours がありません"]

        files = valid_files()
        files["languages/en.yaml"] = "code: en\nlabel: English\nteaching_guide: explain\n"
        assert _errors(files) == ["languages/en.yaml: user_level がありません"]

        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {native_language}"\n'
            "  variables:\n"
            "    user_config: [native_language]\n"
        )
        assert _errors(files) == ["instructions.yaml: init の requires_language がありません"]

    def test_unknown_keys(self):
        files = valid_files()
        files["user_config.yaml"] += "native_lang: ja\n"
        assert _errors(files) == ["user_config.yaml: native_lang は未知のキーです"]

        files = valid_files()
        files["app_config.yaml"] += "host: localhost\n"
        assert _errors(files) == ["app_config.yaml: host は未知のキーです"]

        files = valid_files()
        files["languages/en.yaml"] += "level: native\n"
        assert _errors(files) == ["languages/en.yaml: level は未知のキーです"]

    def test_unknown_instruction_field_fails_but_new_name_does_not(self):
        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {native_language}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
            "  note: extra\n"
        )
        assert _errors(files) == ["instructions.yaml: init の note は未知のフィールドです"]

    def test_type_mismatch_and_bool_is_not_an_int(self):
        files = valid_files()
        files["user_config.yaml"] = "native_language: 1\nmemory_test_period_hours: 24\n"
        assert _errors(files) == ["user_config.yaml: native_language は文字列です"]

        files = valid_files()
        files["app_config.yaml"] = (
            "vocab_get_limit: 5\nquiz_server_port: true\nquiz_server_port_pool_size: 3\n"
        )
        assert _errors(files) == [
            "app_config.yaml: quiz_server_port は整数です（bool は使えません）"
        ]

        files = valid_files()
        files["user_config.yaml"] = "native_language: ja\nmemory_test_period_hours: '24'\n"
        assert _errors(files) == ["user_config.yaml: memory_test_period_hours は整数です"]

    @pytest.mark.parametrize(
        ("text", "message"),
        [
            (
                "vocab_get_limit: 0\nquiz_server_port: 8765\nquiz_server_port_pool_size: 3\n",
                "app_config.yaml: vocab_get_limit は 1 以上の整数です",
            ),
            (
                "vocab_get_limit: 5\nquiz_server_port: 0\nquiz_server_port_pool_size: 3\n",
                "app_config.yaml: quiz_server_port は 1 以上 65535 以下の整数です",
            ),
            (
                "vocab_get_limit: 5\nquiz_server_port: 65536\nquiz_server_port_pool_size: 3\n",
                "app_config.yaml: quiz_server_port は 1 以上 65535 以下の整数です",
            ),
            (
                "vocab_get_limit: 5\nquiz_server_port: 8765\nquiz_server_port_pool_size: 0\n",
                "app_config.yaml: quiz_server_port_pool_size は 1 以上の整数です",
            ),
            (
                "native_language: ja\nmemory_test_period_hours: -1\n",
                "user_config.yaml: memory_test_period_hours は 0 以上の整数です",
            ),
        ],
    )
    def test_integer_ranges(self, text: str, message: str):
        files = valid_files()
        if text.startswith("native_language"):
            files["user_config.yaml"] = text
        else:
            files["app_config.yaml"] = text
        assert _errors(files) == [message]

    def test_code_must_match_filename_and_codes_must_be_unique(self):
        files = valid_files()
        files["languages/en.yaml"] = (
            "code: eng\nlabel: English\nuser_level: native\nteaching_guide: explain\n"
        )
        assert _errors(files) == [
            "languages/en.yaml: code がファイル名と違います（ファイル名は en、code は eng）"
        ]

        files = valid_files()
        files["languages/eng.yaml"] = (
            "code: en\nlabel: English\nuser_level: native\nteaching_guide: explain\n"
        )
        assert _errors(files) == [
            "languages/eng.yaml: code がファイル名と違います（ファイル名は eng、code は en）",
            "languages/en.yaml と languages/eng.yaml: code が重複しています（en）",
        ]

    def test_variable_mismatches(self):
        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {label}"\n'
            "  requires_language: false\n"
            "  variables: {}\n"
        )
        assert _errors(files) == [
            "instructions.yaml: init のテンプレートが使っている label は variables にありません"
        ]

        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
        )
        assert _errors(files) == [
            "instructions.yaml: init の variables にある native_language はテンプレートで使っていません"
        ]

        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {missing}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [missing]\n"
        )
        assert _errors(files) == [
            "instructions.yaml: init の variables.user_config の missing は存在しません"
        ]

        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {native_language}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
            "    session: [lang]\n"
        )
        assert _errors(files) == [
            "instructions.yaml: init の variables のグループ session は使えません"
        ]

    def test_escaped_braces_are_not_placeholders(self):
        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "See {{native_language}}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
        )
        assert _errors(files) == [
            "instructions.yaml: init の variables にある native_language はテンプレートで使っていません"
        ]

        files = valid_files()
        files["instructions.yaml"] = (
            "init:\n"
            "  description: start\n"
            '  template: "See {{native_language}} and {label}"\n'
            "  requires_language: true\n"
            "  variables:\n"
            "    language: [label]\n"
        )
        assert _errors(files) == []

    @pytest.mark.parametrize(
        "path",
        [
            "user_config.yaml",
            "app_config.yaml",
            "instructions.yaml",
            "languages/_default.yaml",
        ],
    )
    def test_protected_delete_is_rejected(self, path: str):
        source = MemorySource(valid_files())
        assert validate_candidate(source, path, delete=True) == [f"{path}: 削除できません"]
        assert path in source.files
        assert source.writes == []

    def test_other_language_delete_passes_without_writing(self):
        source = MemorySource(valid_files())
        before = dict(source.files)
        assert validate_candidate(source, "languages/en.yaml", delete=True) == []
        assert source.files == before
        assert source.writes == []

    def test_unrelated_path_is_rejected(self):
        source = MemorySource(valid_files())
        assert validate_candidate(source, "notes.yaml", content="a: 1\n") == [
            "notes.yaml: 読み込まれる設定ファイルではありません"
        ]
        assert source.writes == []


class TestCli:
    def test_local_prompts_pass(self):
        assert _cli_validate() == []

    def test_prompts_uri_is_ignored(self, monkeypatch: pytest.MonkeyPatch, tmp_path):
        monkeypatch.setenv("PROMPTS_URI", str(tmp_path / "missing"))
        assert _cli_validate() == []
