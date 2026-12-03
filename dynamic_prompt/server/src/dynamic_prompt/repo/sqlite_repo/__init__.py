"""SQLite 実装のリポジトリ層。

責務ごとにサブモジュールへ分割している:

- ``connection`` — ``DB_PATH`` と接続ファクトリ ``_connect_db``
- ``schema``     — テーブル定義・マイグレーション・``init_db``
- ``vocab``      — 単語/復習プール/ステータス遷移と ``SqliteVocabRepo``
- ``quiz``       — クイズ (MC + free) と ``SqliteQuizRepo``
- ``topic``      — 物語の話題と ``SqliteTopicRepo``

各サブモジュールのモジュールレベル関数が SQL の唯一の出所で、``Sqlite*Repo`` クラスは
その薄い OO ラッパー。パッケージ直下の公開は ``build_sqlite_repo`` だけ。
"""

from pathlib import Path

from dynamic_prompt.repo.base import RepoBundle
from dynamic_prompt.repo.sqlite_repo import connection
from dynamic_prompt.repo.sqlite_repo.gate import SqliteQuizAccessRepo
from dynamic_prompt.repo.sqlite_repo.quiz import SqliteQuizRepo
from dynamic_prompt.repo.sqlite_repo.topic import SqliteTopicRepo
from dynamic_prompt.repo.sqlite_repo.vocab import SqliteVocabRepo

__all__ = ["build_sqlite_repo"]


def build_sqlite_repo(db_path: Path | None = None) -> RepoBundle:
    """SQLite バックエンドの ``RepoBundle`` を構築する。

    ``db_path`` を渡すと ``connection.DB_PATH`` を上書きする (全モジュール関数が
    同じ DB を参照するため)。``None`` の場合は現在の ``DB_PATH``
    (環境変数 / テストパッチ由来) をそのまま使う。
    """
    if db_path is not None:
        connection.DB_PATH = db_path
    return RepoBundle(
        vocab=SqliteVocabRepo(),
        quiz=SqliteQuizRepo(),
        topic=SqliteTopicRepo(),
        gate=SqliteQuizAccessRepo(),
    )
