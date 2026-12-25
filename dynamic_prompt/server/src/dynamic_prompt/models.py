"""データモデル定義。"""

from dataclasses import dataclass, field, fields


@dataclass(frozen=True)
class Language:
    code: str
    label: str
    aliases: list[str] = field(default_factory=list)
    user_level: str = ""
    teaching_guide: str = ""


# 指示テンプレートの language グループで使える変数（Language のフィールド名）
LANGUAGE_TEMPLATE_FIELDS: tuple[str, ...] = tuple(
    f.name for f in fields(Language) if f.name not in {"code", "aliases"}
)


@dataclass(frozen=True)
class UserConfig:
    native_language: str
    memory_test_period_hours: int = 24


# user_config グループで、UserConfig のフィールドに加えて使える派生変数の名前
AVAILABLE_LEARNING_LANGUAGES_VAR = "available_learning_languages"


@dataclass(frozen=True)
class AppConfig:
    vocab_get_limit: int = 5
    quiz_server_port: int = 8765
    quiz_server_port_pool_size: int = 3


@dataclass(frozen=True)
class Instruction:
    name: str
    description: str
    template: str
    requires_language: bool = False
    variables: dict[str, list[str]] = field(default_factory=dict)
