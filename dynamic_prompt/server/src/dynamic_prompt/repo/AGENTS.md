# `repo/` — データアクセス

呼び出し側は `get_repo()` の `RepoBundle`（`vocab` / `quiz` / `topic` / `gate`）だけを使う。`gate` は資格情報・一時キー・失敗回数。バックエンドは `DATA_BACKEND`（既定 `sqlite`、`firestore` 可）。テーブル定義と移行は [docs/SCHEMA.md](../../../../docs/SCHEMA.md)。

- `__init__.py` — `init_repo()` / `get_repo()`
- `base.py` — Protocol と、語彙ステータスの3文字列（`unlearned` / `wrong` / `memory_test`）。回答の正誤による遷移の規則は `vocab_transition` だけに書き、各バックエンドはその結果を保存するだけにする。語彙の単語を保存・検索のキーにする正規化は `normalize_word` だけに書く。新しいバックエンドはこれを実装し、SQLite と同じ戻り値（時刻は ISO 8601 文字列）にする。セッション・話題・一時キーの ID は整数。語彙の管理用 id は不透明な文字列で、バックエンド間で同じ文字列とは限らない。学習者向けの語彙・クイズ・話題は所有者メールで絞る。空文字はメールの無いプロセスの唯一の利用者で、比較は小文字。管理の全件取得は所有者で絞らない。管理画面向けの一覧・更新・削除は Protocol にあり、呼び出しは `get_repo()` だけ
- `sqlite_repo/` — SQLite 実装
- `firestore_repo/` — Firestore 実装。時刻変換と採番は `support.py`。組み立ては `build_firestore_repo`
