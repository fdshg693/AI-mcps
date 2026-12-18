"""ツールと ``app`` の両方が参照する ``mcp`` インスタンス。

ツールや ``app`` を import しない。
"""

from fastmcp import FastMCP

from memo.server.mcp.logging_middleware import AuditLogMiddleware

mcp = FastMCP("memo")
mcp.add_middleware(AuditLogMiddleware())  # 全ツール呼び出しを横断的にログする
