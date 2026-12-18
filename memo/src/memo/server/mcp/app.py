"""MCP サーバーの組み立て (ツール登録・既定設定・``init_db()``・``/health``)。

``mcp`` インスタンス本体は ``instance.py`` にあり、ツールはそこから ``mcp`` を
参照する。このモジュールはツールを副作用 import で登録し、``init_db()`` などを
実行して組み立てる。``main.py`` がこのモジュールを import してから ``main()`` で
サーバーを起動する。依存は ``app`` → ``tools`` → ``instance`` の一方向で、
循環 import を避けられる。
"""

from starlette.responses import JSONResponse

import memo.server.mcp.tools  # noqa: F401 — ツール登録 (side-effect import)
from memo.migrations.bootstrap import init_db
from memo.server.mcp.admin_tools import apply_server_default
from memo.server.mcp.instance import mcp

# ツール登録後に admin タグのツールをサーバーレベルで既定無効化する。switch_user で
# admin に切り替わったセッションだけが ctx.enable_components で上書きする (admin_tools 参照)。
apply_server_default(mcp)

init_db()  # どの起動経路でも確実にスキーマを用意する


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    return JSONResponse({"status": "healthy"})
