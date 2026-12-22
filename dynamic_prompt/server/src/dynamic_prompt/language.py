"""ツールの ``language`` 引数から、学習言語を決める。

サーバーは学習言語を覚えない。MCP のプロトコル 2026-07-28 は要求ごとに接続が変わり、
接続に紐づけた値は次の呼び出しで消えるため、言語を使うツールは毎回引数で受け取る。
"""

from dynamic_prompt.config import config_store
from dynamic_prompt.models import Language


def resolve_language(language: str) -> Language:
    """コード・正式名・別名を登録済みの言語にする。未登録の名前は ``_default`` の内容で作る。"""
    name = language.strip()
    if not name:
        raise ValueError(
            "No language given. Pass the code returned by 'determine_language' as 'language'."
        )
    for lang in config_store.languages.values():
        if name.lower() in [c.lower() for c in (lang.code, lang.label, *lang.aliases)]:
            return lang
    default = config_store.languages["_default"]
    return Language(
        code=name,
        label=name,
        user_level=default.user_level,
        teaching_guide=default.teaching_guide,
    )
