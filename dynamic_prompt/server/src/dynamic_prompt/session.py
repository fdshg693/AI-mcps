"""接続ごとの学習言語と、呼び出し元のメール。"""

from weakref import WeakKeyDictionary

from fastmcp.server.dependencies import get_access_token, get_context

from dynamic_prompt.models import Language


def _current_connection() -> object | None:
    """MCP リクエスト中なら、その接続の ``ServerSession``。リクエスト外は None。"""
    try:
        return get_context().session
    except RuntimeError:
        return None


class _Session:
    """学習言語を MCP の接続ごとに持つ。接続が消えると言語も消える。

    MCP リクエストの外（ツール関数を直接呼ぶテストなど）は ``_outside_lang`` の 1 枠。
    """

    def __init__(self) -> None:
        self._by_connection: WeakKeyDictionary[object, Language] = WeakKeyDictionary()
        self._outside_lang: Language | None = None

    def _get(self) -> Language | None:
        connection = _current_connection()
        if connection is None:
            return self._outside_lang
        return self._by_connection.get(connection)

    @property
    def lang(self) -> Language:
        lang = self._get()
        if lang is None:
            raise ValueError(
                "Language is not determined yet. Call 'determine_language' tool first."
            )
        return lang

    @lang.setter
    def lang(self, value: Language) -> None:
        connection = _current_connection()
        if connection is None:
            self._outside_lang = value
        else:
            self._by_connection[connection] = value

    @property
    def lang_is_set(self) -> bool:
        return self._get() is not None


session = _Session()


def caller_email() -> str:
    """検証済みトークンのメール（小文字）。トークンが無いプロセス（stdio、OAuth 無しの HTTP）は空。

    許可リストは ``main.EmailAllowlistGoogleTokenVerifier`` が通したあと。生ヘッダーは見ない。
    """
    token = get_access_token()
    if token is None:
        return ""
    email = (token.claims or {}).get("email")
    if not isinstance(email, str):
        return ""
    return email.strip().lower()
