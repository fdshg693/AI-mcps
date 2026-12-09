"""AIに言語学習のサポートをさせるためのMCPモジュール。"""

import logging
import os

from dotenv import load_dotenv
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.google import GoogleTokenVerifier
from starlette.responses import JSONResponse

from dynamic_prompt.package_root import package_root

# 環境変数を優先しつつ、パッケージルートの .env をフォールバックとして読み込む
# (load_dotenv は既存の環境変数を上書きしない)。connection.py が import 時に
# 環境変数 (DB_PATH 等) を参照するため、package_root 以外より前に読み込む。
# ルートが見つからない、または .env が無いときは読まない。
_package_root = package_root()
if _package_root is not None:
    _env_file = _package_root / ".env"
    if _env_file.is_file():
        load_dotenv(_env_file)

from dynamic_prompt.mcp import mcp  # noqa: E402
from dynamic_prompt.repo import init_repo  # noqa: E402

logger = logging.getLogger(__name__)


def parse_allowed_emails(raw: str) -> set[str]:
    """カンマ区切りの ``ALLOWED_EMAILS`` を小文字の集合にする。空要素は捨てる。"""
    return {e.strip().lower() for e in raw.split(",") if e.strip()}


class EmailAllowlistGoogleTokenVerifier(GoogleTokenVerifier):
    """Google トークン検証後に email を許可リストと照合する。

    親クラスが userinfo を取得して `claims["email"]` を埋めた上で、
    許可リストに含まれない場合は None を返す（= 認証失敗）。
    `userinfo.email` スコープが付与されていない場合も email が取れず拒否される。
    許可リストが空なら、検証できたアカウントも拒否する。
    """

    def __init__(self, *, allowed_emails: set[str], **kwargs) -> None:
        super().__init__(**kwargs)
        self._allowed_emails = allowed_emails

    async def verify_token(self, token: str) -> AccessToken | None:
        access_token = await super().verify_token(token)
        if access_token is None:
            return None
        email = (access_token.claims or {}).get("email")
        if not email or email.lower() not in self._allowed_emails:
            logger.warning("Rejecting Google token: email %r not in allowlist", email)
            return None
        return access_token


import dynamic_prompt.tools  # noqa: E402, F401 — ツール登録 (side-effect import)

init_repo(
    os.environ.get("DATA_BACKEND", "sqlite")
)  # fastmcp run 経由でも確実に実行されるようモジュールレベルで呼ぶ


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"status": "healthy"})


def main():
    transport = os.environ.get("TRANSPORT", "stdio")
    if transport == "http":
        import asyncio
        from contextlib import asynccontextmanager

        import uvicorn
        from starlette.applications import Starlette
        from starlette.routing import Mount
        from starlette.staticfiles import StaticFiles

        # クイズルートは quiz_server.quiz_routes() と共有する（片側だけ足すと 404 になる）。
        from dynamic_prompt.quiz_server import _STATIC_DIR, bind_quiz_loop, quiz_routes

        # OAuth 認証: 環境変数が設定されていれば GoogleProvider を有効化
        google_client_id = os.environ.get("GOOGLE_CLIENT_ID")
        google_client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
        service_url = os.environ.get("SERVICE_URL", "http://localhost:8080")

        if google_client_id and google_client_secret:
            from fastmcp.server.auth.providers.google import GoogleProvider

            # email スコープを必須化して userinfo に email を含める
            required_scopes = [
                "openid",
                "https://www.googleapis.com/auth/userinfo.email",
            ]
            provider = GoogleProvider(
                client_id=google_client_id,
                client_secret=google_client_secret,
                base_url=service_url,
                required_scopes=required_scopes,
            )

            allowed = parse_allowed_emails(os.environ.get("ALLOWED_EMAILS", ""))
            if not allowed:
                logger.error("ALLOWED_EMAILS is empty: every Google account will be rejected.")
            provider._token_validator = EmailAllowlistGoogleTokenVerifier(
                allowed_emails=allowed,
                required_scopes=required_scopes,
            )

            mcp.auth = provider

        # MCP の Starlette アプリを取得
        # (/mcp ルート + /health custom_route + lifespan 管理を含む)
        mcp_app = mcp.http_app(path="/mcp")

        # lifespan: MCP セッションマネージャーの初期化 + クイズキューの初期化を統合
        # 重要: mcp_app.lifespan を親アプリに渡さないと MCP が動作しない
        @asynccontextmanager
        async def combined_lifespan(app):
            # クイズキューを ASGI イベントループで初期化。待受ポートは stdio だけが書く。
            bind_quiz_loop(asyncio.get_running_loop())
            # MCP セッションマネージャーの lifespan を呼び出す
            async with mcp_app.lifespan(app):
                yield

        # 統合アプリ: クイズルート (個別) + 管理 API + MCP アプリ (Mount)
        # Route は先にマッチされ、Mount("/") はフォールバックとして /mcp, /health 等を処理。
        # 管理ルートは Mount より前。トークン未設定なら build_admin_routes() は空。
        from dynamic_prompt.admin_api import build_admin_routes
        from dynamic_prompt.quiz_gate import warn_if_cookie_secret_missing

        warn_if_cookie_secret_missing()

        combined = Starlette(
            routes=[
                *quiz_routes(),
                *build_admin_routes(),
                Mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static"),
                Mount("/", app=mcp_app),  # /mcp, /health 等をサブアプリに委譲
            ],
            lifespan=combined_lifespan,
        )

        host = os.environ.get("HOST", "0.0.0.0")
        port = int(os.environ.get("PORT", "8080"))
        uvicorn.run(combined, host=host, port=port)
    else:
        from dynamic_prompt.config import config_store
        from dynamic_prompt.quiz_stdio import start_quiz_server

        start_quiz_server(
            port=config_store.app_config.quiz_server_port,
            pool_size=config_store.app_config.quiz_server_port_pool_size,
        )
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
