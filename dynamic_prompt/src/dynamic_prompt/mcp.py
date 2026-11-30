"""FastMCP インスタンス。ツール登録より前にプロセス内で1つだけ作る。"""

from fastmcp import FastMCP

mcp = FastMCP("dynamic_prompt")
