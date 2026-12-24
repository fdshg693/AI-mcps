"""指示文の変数解決と、言語設定・指示取得・設定再読み込み。"""

import os
from dataclasses import asdict

from dynamic_prompt.config import config_store
from dynamic_prompt.language import resolve_language
from dynamic_prompt.mcp import mcp
from dynamic_prompt.models import (
    AVAILABLE_LEARNING_LANGUAGES_VAR,
    LANGUAGE_TEMPLATE_FIELDS,
    Language,
)
from dynamic_prompt.session import caller_email


def _resolve_user_config_vars() -> dict[str, str]:
    return {
        **asdict(config_store.user_config),
        AVAILABLE_LEARNING_LANGUAGES_VAR: config_store.format_language_codes(),
    }


def _resolve_language_vars(lang: Language) -> dict[str, str]:
    return {name: getattr(lang, name) for name in LANGUAGE_TEMPLATE_FIELDS}


_VAR_RESOLVERS: dict[str, callable] = {
    "user_config": _resolve_user_config_vars,
}


def _render_instruction(name: str, language: str = "") -> str:
    instr = config_store.instructions[name]
    if instr.requires_language and not language.strip():
        raise ValueError(
            f"Instruction '{name}' requires a language. "
            "Pass the code returned by 'determine_language' as 'language'."
        )
    ctx: dict[str, str] = {}
    for group in instr.variables:
        if group == "language":
            ctx.update(_resolve_language_vars(resolve_language(language)))
        else:
            ctx.update(_VAR_RESOLVERS[group]())
    return instr.template.format_map(ctx)


@mcp.tool
def determine_language(language: str) -> str:
    """
    Look up the target language and get the code to use for it.
    Call this after get_instruction("init"). The server does not remember the language:
    pass the returned code as the 'language' argument of every tool that takes one.
    Accepts a language code (e.g. "en", "fr"), full name (e.g. "English", "French"), or native name (e.g. "英語"). Case-insensitive.
    """
    lang = resolve_language(language)
    text = (
        f"Target language: {lang.label}. "
        f'Pass language="{lang.code}" to every tool that takes a language.'
    )
    if lang.code not in config_store.languages:
        text += " (No detailed support available; using general instructions.)"
    return text


def _get_instruction_description() -> str:
    lines = [
        "Retrieve a specific instruction by name and return its full content as a system prompt.",
        "The returned text contains detailed directives for how to assist the user.",
        "",
        "language: The code returned by determine_language. Required for every instruction except init.",
        "",
        "Available instructions:",
    ]
    for name, instr in config_store.instructions.items():
        lines.append(f"  - {name}: {instr.description}")
    return "\n".join(lines)


@mcp.tool(description=_get_instruction_description())
def get_instruction(name: str, language: str = "") -> str:
    if name not in config_store.instructions:
        available = ", ".join(config_store.instructions.keys())
        return f"Unknown instruction: '{name}'. Available: {available}"
    try:
        return _render_instruction(name, language)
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
