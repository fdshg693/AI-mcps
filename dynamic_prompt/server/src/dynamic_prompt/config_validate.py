"""保存前の設定検証。

候補の 1 ファイル（上書きまたは削除）を、設定ソース上の他ファイルと重ねて判定する。
読み込みや変数解決が壊れる形に加え、ローダが黙って通す欠落・未知キー・bool の整数化も拒否する。
ストレージは変更しない。
"""

from __future__ import annotations

import re
from dataclasses import fields
from string import Formatter

import yaml

from dynamic_prompt.config_source import ConfigSource
from dynamic_prompt.models import (
    AVAILABLE_LEARNING_LANGUAGES_VAR,
    LANGUAGE_TEMPLATE_FIELDS,
    AppConfig,
    Language,
    UserConfig,
)

ROOT_FILES = ("user_config.yaml", "app_config.yaml", "instructions.yaml")
UNDELETABLE = frozenset((*ROOT_FILES, "languages/_default.yaml"))
INSTRUCTION_FIELDS = frozenset({"description", "template", "requires_language", "variables"})
VARIABLE_GROUPS = frozenset({"user_config", "language"})

_USER_CONFIG_KEYS = frozenset(f.name for f in fields(UserConfig))
_APP_CONFIG_KEYS = frozenset(f.name for f in fields(AppConfig))
_LANGUAGE_KEYS = frozenset(f.name for f in fields(Language))
_LANGUAGE_REQUIRED = _LANGUAGE_KEYS - {"aliases"}
_LANGUAGE_VARS = frozenset(LANGUAGE_TEMPLATE_FIELDS)
_USER_CONFIG_VARS = _USER_CONFIG_KEYS | {AVAILABLE_LEARNING_LANGUAGES_VAR}

_LANGUAGE_FILE = re.compile(r"^languages/([A-Za-z0-9_][A-Za-z0-9._-]*)\.yaml$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_INT_FIELDS: dict[str, tuple[int, int | None]] = {
    "memory_test_period_hours": (0, None),
    "vocab_get_limit": (1, None),
    "quiz_server_port": (1, 65535),
    "quiz_server_port_pool_size": (1, None),
}


def validate_source(source: ConfigSource) -> list[str]:
    """ソース上の一式を判定する。"""
    files, read_errors, listed = _read_files(source)
    return read_errors + _validate_files(
        files, listed=listed, ignore_missing=_error_paths(read_errors)
    )


def validate_candidate(
    source: ConfigSource,
    path: str,
    *,
    content: str | None = None,
    delete: bool = False,
) -> list[str]:
    """候補をソースの他ファイルと重ねて判定する。`delete` のときは `content` を見ない。"""
    cleaned = path.strip() if isinstance(path, str) else ""
    rejected = _reject_path(cleaned)
    if rejected:
        return [rejected]
    if delete and cleaned in UNDELETABLE:
        return [f"{cleaned}: 削除できません"]
    if not delete and not isinstance(content, str):
        return ["content は文字列です"]

    files, read_errors, listed = _read_files(source)
    read_errors = [error for error in read_errors if not error.startswith(f"{cleaned}:")]
    if delete:
        if cleaned not in files:
            return [f"{cleaned}: ファイルがありません"]
        files.pop(cleaned, None)
    else:
        files[cleaned] = content or ""
    return read_errors + _validate_files(
        files, listed=listed, ignore_missing=_error_paths(read_errors)
    )


def _reject_path(path: str) -> str | None:
    if (
        not path
        or "\\" in path
        or "\0" in path
        or path.startswith("/")
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        shown = path or "(empty)"
        return f"{shown}: 読み込まれる設定ファイルではありません"
    if path in ROOT_FILES or _LANGUAGE_FILE.fullmatch(path):
        return None
    return f"{path}: 読み込まれる設定ファイルではありません"


def _read_files(source: ConfigSource) -> tuple[dict[str, str], list[str], bool]:
    files: dict[str, str] = {}
    errors: list[str] = []
    for name in ROOT_FILES:
        try:
            files[name] = source.read_text(name)
        except Exception as exc:  # noqa: BLE001 — 1 ファイルの失敗で判定全体を止めない
            errors.append(f"{name}: 読めません ({type(exc).__name__})")
    try:
        listed = source.list_yaml("languages")
        listed_ok = True
    except Exception as exc:  # noqa: BLE001
        errors.append(f"languages: 一覧を読めません ({type(exc).__name__})")
        return files, errors, False
    for rel in listed:
        if not isinstance(rel, str) or _LANGUAGE_FILE.fullmatch(rel) is None:
            errors.append(f"{rel}: 読み込まれる設定ファイルではありません")
            continue
        try:
            files[rel] = source.read_text(rel)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{rel}: 読めません ({type(exc).__name__})")
    return files, errors, listed_ok


def _error_paths(errors: list[str]) -> set[str]:
    paths: set[str] = set()
    for error in errors:
        head, sep, _rest = error.partition(":")
        if sep:
            paths.add(head.strip())
    return paths


def _validate_files(files: dict[str, str], *, listed: bool, ignore_missing: set[str]) -> list[str]:
    errors: list[str] = [
        f"{name}: ファイルがありません"
        for name in ROOT_FILES
        if name not in files and name not in ignore_missing
    ]
    if (
        listed
        and "languages/_default.yaml" not in files
        and "languages/_default.yaml" not in ignore_missing
    ):
        errors.append("languages/_default.yaml: 未登録言語のフォールバックに必要です")

    if "user_config.yaml" in files:
        errors.extend(_validate_user_config(files["user_config.yaml"]))
    if "app_config.yaml" in files:
        errors.extend(_validate_app_config(files["app_config.yaml"]))

    parsed_instructions: dict | None = None
    if "instructions.yaml" in files:
        parsed_instructions, instr_errors = _validate_instructions(files["instructions.yaml"])
        errors.extend(instr_errors)
    if parsed_instructions is not None:
        errors.extend(_validate_instruction_variables(parsed_instructions))

    codes: list[tuple[str, str]] = []
    for path in sorted(p for p in files if p.startswith("languages/")):
        if _LANGUAGE_FILE.fullmatch(path) is None:
            errors.append(f"{path}: 読み込まれる設定ファイルではありません")
            continue
        code, lang_errors = _validate_language(path, files[path])
        errors.extend(lang_errors)
        if code is not None:
            codes.append((path, code))
    errors.extend(_duplicate_codes(codes))
    return errors


def _load_mapping(path: str, text: str) -> tuple[dict | None, list[str]]:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        detail = str(exc).splitlines()[0].strip() if str(exc).strip() else "parse error"
        if len(detail) > 80:
            detail = detail[:77] + "..."
        return None, [f"{path}: YAML を読めません ({detail})"]
    if not isinstance(data, dict):
        return None, [f"{path}: マッピングである必要があります"]
    if any(not isinstance(key, str) for key in data):
        return None, [f"{path}: キーは文字列である必要があります"]
    return data, []


def _key_errors(
    path: str,
    data: dict,
    *,
    known: frozenset[str],
    required: frozenset[str],
    unknown_label: str,
) -> list[str]:
    errors: list[str] = [f"{path}: {key} がありません" for key in sorted(required - set(data))]
    errors.extend(f"{path}: {key} は{unknown_label}" for key in sorted(set(data) - known))
    return errors


def _validate_user_config(text: str) -> list[str]:
    data, errors = _load_mapping("user_config.yaml", text)
    if data is None:
        return errors
    errors.extend(
        _key_errors(
            "user_config.yaml",
            data,
            known=_USER_CONFIG_KEYS,
            required=_USER_CONFIG_KEYS,
            unknown_label="未知のキーです",
        )
    )
    if "native_language" in data:
        errors.extend(_expect_str("user_config.yaml", "native_language", data["native_language"]))
    errors.extend(_int_errors("user_config.yaml", data, _USER_CONFIG_KEYS))
    return errors


def _validate_app_config(text: str) -> list[str]:
    data, errors = _load_mapping("app_config.yaml", text)
    if data is None:
        return errors
    errors.extend(
        _key_errors(
            "app_config.yaml",
            data,
            known=_APP_CONFIG_KEYS,
            required=_APP_CONFIG_KEYS,
            unknown_label="未知のキーです",
        )
    )
    errors.extend(_int_errors("app_config.yaml", data, _APP_CONFIG_KEYS))
    return errors


def _validate_language(path: str, text: str) -> tuple[str | None, list[str]]:
    data, errors = _load_mapping(path, text)
    if data is None:
        return None, errors
    errors.extend(
        _key_errors(
            path,
            data,
            known=_LANGUAGE_KEYS,
            required=_LANGUAGE_REQUIRED,
            unknown_label="未知のキーです",
        )
    )
    code: str | None = None
    if "code" in data:
        if isinstance(data["code"], str):
            code = data["code"]
            stem = _LANGUAGE_FILE.fullmatch(path)
            filename = stem.group(1) if stem else ""
            if code != filename:
                errors.append(
                    f"{path}: code がファイル名と違います（ファイル名は {filename}、code は {code}）"
                )
        else:
            errors.extend(_expect_str(path, "code", data["code"]))
    for key in ("label", "user_level", "teaching_guide"):
        if key in data:
            errors.extend(_expect_str(path, key, data[key]))
    if "aliases" in data:
        errors.extend(_expect_str_list(path, "aliases", data["aliases"]))
    return code, errors


def _validate_instructions(text: str) -> tuple[dict | None, list[str]]:
    data, errors = _load_mapping("instructions.yaml", text)
    if data is None:
        return None, errors
    parsed: dict = {}
    for name in sorted(data):
        entry = data[name]
        where = f"instructions.yaml: {name}"
        if not isinstance(name, str) or not name.strip():
            errors.append("instructions.yaml: 指示名は空でない文字列です")
            continue
        if not isinstance(entry, dict):
            errors.append(f"{where} はマッピングである必要があります")
            continue
        if any(not isinstance(key, str) for key in entry):
            errors.append(f"{where} のキーは文字列である必要があります")
            continue
        for key in sorted(INSTRUCTION_FIELDS - set(entry)):
            errors.append(f"{where} の {key} がありません")
        for key in sorted(set(entry) - INSTRUCTION_FIELDS):
            errors.append(f"{where} の {key} は未知のフィールドです")
        if "description" in entry:
            errors.extend(
                _expect_str("instructions.yaml", f"{name} の description", entry["description"])
            )
        if "template" in entry:
            errors.extend(
                _expect_str("instructions.yaml", f"{name} の template", entry["template"])
            )
        if "requires_language" in entry and not isinstance(entry["requires_language"], bool):
            errors.append(f"{where} の requires_language は bool です")
        if "variables" in entry and not _is_str_key_mapping(entry["variables"]):
            errors.append(f"{where} の variables はマッピングです")
        parsed[name] = entry
    return parsed, errors


def _validate_instruction_variables(instructions: dict) -> list[str]:
    errors: list[str] = []
    for name in sorted(instructions):
        entry = instructions[name]
        if not isinstance(entry, dict):
            continue
        template = entry.get("template")
        variables = entry.get("variables")
        if not isinstance(template, str) or not _is_str_key_mapping(variables):
            continue
        where = f"instructions.yaml: {name}"
        declared_user: set[str] = set()
        declared_language: set[str] = set()
        declared_ok = True
        for group in sorted(variables):
            values = variables[group]
            if group not in VARIABLE_GROUPS:
                errors.append(f"{where} の variables のグループ {group} は使えません")
                declared_ok = False
                continue
            names, group_error = _variable_names(values)
            if group_error:
                errors.append(f"{where} の variables.{group} は文字列の配列です")
                declared_ok = False
                continue
            if group == "user_config":
                declared_user = names
                unknown = sorted(names - _USER_CONFIG_VARS)
                errors.extend(
                    f"{where} の variables.user_config の {var} は存在しません" for var in unknown
                )
            else:
                declared_language = names
                unknown = sorted(names - _LANGUAGE_VARS)
                errors.extend(
                    f"{where} の variables.language の {var} は存在しません" for var in unknown
                )
        used, template_error = _template_names(template)
        if template_error:
            errors.append(f"{where} のテンプレートは{template_error}")
            continue
        if not declared_ok:
            continue
        declared = declared_user | declared_language
        errors.extend(
            f"{where} のテンプレートが使っている {var} は variables にありません"
            for var in sorted(used - declared)
        )
        errors.extend(
            f"{where} の variables にある {var} はテンプレートで使っていません"
            for var in sorted(declared - used)
        )
    return errors


def _variable_names(values: object) -> tuple[set[str], bool]:
    if not isinstance(values, list) or any(not isinstance(item, str) for item in values):
        return set(), True
    return set(values), False


def _template_names(template: str) -> tuple[set[str], str | None]:
    """`str.format` と同じ抽出。`{{` と `}}` は使用変数にしない。"""
    try:
        parsed = list(Formatter().parse(template))
    except ValueError:
        return set(), "波括弧が不正です"
    names: set[str] = set()
    for _literal, field, _spec, _conv in parsed:
        if field is None:
            continue
        if not _IDENT.fullmatch(field):
            return set(), f"プレースホルダの形が違います ({{{field}}})"
        names.add(field)
    return names, None


def _duplicate_codes(codes: list[tuple[str, str]]) -> list[str]:
    by_code: dict[str, list[str]] = {}
    for path, code in codes:
        by_code.setdefault(code, []).append(path)
    errors: list[str] = []
    for code in sorted(by_code):
        paths = by_code[code]
        if len(paths) < 2:
            continue
        joined = " と ".join(sorted(paths))
        errors.append(f"{joined}: code が重複しています（{code}）")
    return errors


def _expect_str(path: str, key: str, value: object) -> list[str]:
    if isinstance(value, str):
        return []
    return [f"{path}: {key} は文字列です"]


def _expect_str_list(path: str, key: str, value: object) -> list[str]:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return []
    return [f"{path}: {key} は文字列の配列です"]


def _int_errors(path: str, data: dict, known: frozenset[str]) -> list[str]:
    errors: list[str] = []
    for key in _INT_FIELDS:
        if key in known and key in data:
            errors.extend(_expect_int(path, key, data[key]))
    return errors


def _expect_int(path: str, key: str, value: object) -> list[str]:
    minimum, maximum = _INT_FIELDS[key]
    if isinstance(value, bool):
        return [f"{path}: {key} は整数です（bool は使えません）"]
    if not isinstance(value, int):
        return [f"{path}: {key} は整数です"]
    if value < minimum or (maximum is not None and value > maximum):
        if maximum is None:
            return [f"{path}: {key} は {minimum} 以上の整数です"]
        return [f"{path}: {key} は {minimum} 以上 {maximum} 以下の整数です"]
    return []


def _is_str_key_mapping(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)
