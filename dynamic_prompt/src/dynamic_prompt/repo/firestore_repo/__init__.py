"""Firestore 実装のリポジトリ層。

``DATA_BACKEND=firestore`` で使う。戻り値の形は SQLite 実装と一致させる
（タイムスタンプは ISO 8601 文字列、ID は整数）。クラスと定数はこのパッケージ直下では
re-export しない。組み立ては ``repo.build_firestore_repo``。
"""
