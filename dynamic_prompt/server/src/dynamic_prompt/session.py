"""呼び出し元のメール。"""

from fastmcp.server.dependencies import get_access_token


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
