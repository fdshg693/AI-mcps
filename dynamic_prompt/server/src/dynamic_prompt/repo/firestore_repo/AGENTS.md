# `firestore_repo/` — Firestore 実装

`base.py` の Protocol に合わせる。戻り値は SQLite と同じ（時刻は ISO 8601 文字列）。セッション・話題・一時キーの ID は整数。語彙の文書 ID は変えない。管理用の一覧は全件読んでから絞る。複合インデックスは作らず、足さない。絞り込み・ソート・サンプリングは Python 側。詳細は [docs/SCHEMA.md](../../../../../docs/SCHEMA.md)。

- `support.py` — 時刻の ISO 変換、`counters/{name}` による整数 ID、コレクション名、ゲート文書 ID `_GATE_DOC`
- `vocab.py` — 語彙。文書 ID は `_word_doc_id`
- `quiz.py` — クイズ（MC と自由回答）
- `topic.py` — 物語の話題
- `gate.py` — 資格情報（1 文書）・一時キー・失敗回数。変換ヘルパもここ

パッケージ直下はクラスも定数も出さない。組み立ては `repo/__init__.py` の `build_firestore_repo`。
