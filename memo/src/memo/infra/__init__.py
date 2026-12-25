"""インフラ層 (infra)。

ドメインに依存しない低レベルな基盤を集約する:

- ``database`` : SQLite 接続ファクトリ・スキーマ定義・共通定数
- ``embedding`` : OpenAI 埋め込み API のラッパ (唯一の OpenAI 読み込み点)
- ``env`` : ``mcps/memo/.env`` の場所と読み込み方針 (``load_env``)
"""
