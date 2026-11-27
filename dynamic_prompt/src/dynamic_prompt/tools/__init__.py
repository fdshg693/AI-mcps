"""サブモジュールを import して `@mcp.tool` を登録する。公開関数は再エクスポートしない。"""

from . import instruction, quiz, topic, vocab  # noqa: F401
