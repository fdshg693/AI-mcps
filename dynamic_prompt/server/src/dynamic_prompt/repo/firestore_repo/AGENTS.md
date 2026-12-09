# `firestore_repo/` — Firestore 実装

`base.py` の Protocol に合わせる。戻り値は SQLite と同じ（時刻は ISO 8601 文字列）。セッション・話題・一時キーの ID は整数。語彙の文書 ID は所有者・言語・語（`_word_doc_id`。先頭は `v2__`）。旧 `{lang}__{word}` は上書きしない。管理用の一覧は全件読んでから絞る。複合インデックスは作らず、足さない。絞り込み・ソート・サンプリングは Python 側。詳細は [docs/SCHEMA.md](../../../../../docs/SCHEMA.md)。

- `support.py` — 時刻の ISO 変換、`counters/{name}` による整数 ID、コレクション名、文書 ID の部品 `_doc_part`、ゲート文書 ID `_gate_doc_id`
- `vocab.py` — 語彙。文書 ID は所有者を含む `_word_doc_id`
- `quiz.py` — クイズ（MC と自由回答）
- `topic.py` — 物語の話題
- `gate.py` — 資格情報（所有者ごとに 1 文書。旧 `quiz_gate/credential` は読まない）・一時キー・失敗回数。変換ヘルパもここ

パッケージ直下はクラスも定数も出さない。組み立ては `repo/__init__.py` の `build_firestore_repo`。
