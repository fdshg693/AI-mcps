"""パッケージルート（最初の pyproject.toml があるディレクトリ）の探索。

import 時に環境変数は読まない。見つからないときは例外にせず None を返す。
``DB_PATH`` がある本番イメージでも、この探索で import が落ちないようにするため。
"""

from pathlib import Path


def package_root() -> Path | None:
    """このファイルから親へ辿り、最初に pyproject.toml があるディレクトリを返す。"""
    directory = Path(__file__).resolve().parent
    while True:
        if (directory / "pyproject.toml").is_file():
            return directory
        parent = directory.parent
        if parent == directory:
            return None
        directory = parent
