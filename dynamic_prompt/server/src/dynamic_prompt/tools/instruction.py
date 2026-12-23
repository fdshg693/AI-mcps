"""指示文の変数解決と、言語設定・指示取得・設定再読み込み。"""

import os
from dataclasses import asdict

from dynamic_prompt.config import config_store
from dynamic_prompt.mcp import mcp
from dynamic_prompt.models import (
    AVAILABLE_LEARNING_LANGUAGES_VAR,
    LANGUAGE_TEMPLATE_FIELDS,
    Language,
)
from dynamic_prompt.session import caller_email, session


def _resolve_user_config_vars() -> dict[str, str]:
    return {
        **asdict(config_store.user_config),
        AVAILABLE_LEARNING_LANGUAGES_VAR: config_store.format_language_codes(),
    }


def _resolve_language_vars() -> dict[str, str]:
    lang = session.lang
    return {name: getattr(lang, name) for name in LANGUAGE_TEMPLATE_FIELDS}


_VAR_RESOLVERS: dict[str, callable] = {
    "user_config": _resolve_user_config_vars,
    "language": _resolve_language_vars,
}


def _render_instruction(name: str) -> str:
    instr = config_store.instructions[name]
    if instr.requires_language and not session.lang_is_set:
        raise ValueError(
            f"Instruction '{name}' requires a language to be set. "
            "Call 'determine_language' tool first."
        )
    ctx: dict[str, str] = {}
    for group in instr.variables:
        ctx.update(_VAR_RESOLVERS[group]())
    return instr.template.format_map(ctx)


@mcp.tool
def determine_language(language: str) -> str:
    """
    Set the target language for the current learning session.
    Must be called after get_instruction("init") and before get_instruction("general"), vocabulary tools, or any language-dependent instruction.
    Accepts a language code (e.g. "en", "fr"), full name (e.g. "English", "French"), or native name (e.g. "英語"). Case-insensitive.
    """
    v = language.strip().lower()
    for lang in config_store.languages.values():
        candidates = [lang.code, lang.label] + lang.aliases
        if v in [c.lower() for c in candidates]:
            session.lang = lang
            return f"Target language set to {lang.label}."
    name = language.strip()
    session.lang = Language(
        code=name,
        label=name,
        user_level=config_store.languages["_default"].user_level,
        teaching_guide=config_store.languages["_default"].teaching_guide,
    )
    return f"Target language set to {name}. (No detailed support available; using general instructions.)"


def _get_instruction_description() -> str:
    lines = [
        "Retrieve a specific instruction by name and return its full content as a system prompt.",
        "The returned text contains detailed directives for how to assist the user.",
        "",
        "Available instructions:",
    ]
    for name, instr in config_store.instructions.items():
        lines.append(f"  - {name}: {instr.description}")
    return "\n".join(lines)


@mcp.tool(description=_get_instruction_description())
def get_instruction(name: str) -> str:
    if name not in config_store.instructions:
        available = ", ".join(config_store.instructions.keys())
        return f"Unknown instruction: '{name}'. Available: {available}"
    try:
        return _render_instruction(name)
    except ValueError as e:
        return str(e)


@mcp.tool
def reload_config() -> str:
    """
    Reload all YAML configuration (user_config, app_config, languages, instructions)
    from the configured source (local filesystem or GCS bucket). Use this after editing
    the external YAML files to apply changes immediately without restarting the server.
    TTL-based auto-refresh also exists, but this tool forces an instant reload.
    Only the administrator can run this on a server with Google sign-in.
    """
    from datetime import datetime

    email = caller_email()
    if email:
        admin_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        if not admin_email or email != admin_email:
            return "reload_config is restricted to the administrator."

    config_store.reload()
    return (
        f"Reloaded at {datetime.utcnow().isoformat()}Z from {config_store.source}. "
        f"languages={len(config_store.languages)}, "
        f"instructions={len(config_store.instructions)}"
    )
