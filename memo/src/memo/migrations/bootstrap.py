"""DB の初期化 (スキーマ作成 → マイグレーション → インデックス → シード) の組み立て。

`infra.database` と `migrations.runner` の両方を使うので、`infra` ではなくここに置く。
"""

import sqlite3

from memo.infra import database
from memo.migrations.runner import run_migrations


def init_db() -> None:
    """スキーマ作成 + マイグレーション + シードを実行する。起動時に1回だけ呼ぶ (冪等)。

    接続はオートコミット (``isolation_level = None``) にする。マイグレーション
    (m001) がテーブル作り替えのため ``PRAGMA foreign_keys`` をトランザクション外で
    切り替え、自前で ``BEGIN``/``COMMIT`` する必要があるため。
    """
    db = sqlite3.connect(database.DB_PATH)
    db.isolation_level = None  # オートコミット (マイグレーションの PRAGMA 切替に必要)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
        database._create_schema(db)
        run_migrations(db)
        database._create_indexes(db)
        database._seed(db)
    finally:
        db.close()
