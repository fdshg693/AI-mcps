"""パッケージルート ``mcps/memo/.env`` の場所と読み込み方針を持つ唯一のモジュール。

既に設定済みの環境変数が優先され、.env は上書きしない。このモジュールの import
だけでは読み込まず、呼び出し側が ``load_env()`` を呼ぶ。
"""

from pathlib import Path

from dotenv import load_dotenv

#: __file__ = mcps/memo/src/memo/infra/env.py → parents[3] = mcps/memo
_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


def load_env() -> None:
    """``mcps/memo/.env`` を環境変数へ読み込む (設定済みの変数は上書きしない)。"""
    load_dotenv(_ENV_PATH)
