---
type: Plan
status: ready
steps: # 上から実行順
  scoring: todo # 採点の条件と件数をそろえる
  migrate-slug: todo # 移行で slug を移す
  memo-env: todo # memo の .env の MEMO_DB_PATH を効かせる
  memo-keywords: todo # memo の matched_keywords を合わせる
  wrap-up: todo
---

# dynamic_prompt と memo の不具合 4 件の修正 実装プラン

移動元: アンブレラの `plans/auto-refactor-found-bugs/`（`13016b1` まで）の `04-mcps.md` を独立させたもの。見つけたときの記録は、同じ commit の `rough/01-initial-idea.md` にある

自動リファクタの試用中（2026-12-25）に見つかり、振る舞いを変えないために残した不具合を直す。

## やること

1. `dynamic_prompt`: 自由回答の採点で書ける問題を、SQLite と Firestore で「そのセッションに実在する自由回答の問題」にそろえる。返す件数は、実際に保存した数にする。
2. `dynamic_prompt`: Firestore への移行で `slug` を移す。
3. `memo`: `.env` の `MEMO_DB_PATH` を効かせる。
4. `memo`: `matched_keywords` の一致の判定を、SQLite の `LIKE` に合わせる。

## 読むべきファイル・実行推奨Grep

**採点（優先度: 高）**

- 読む: `mcps/dynamic_prompt/server/src/dynamic_prompt/repo/firestore_repo/quiz.py` の `score_free_answers`・`_questions`・`get_unscored`
- 読む: `mcps/dynamic_prompt/server/src/dynamic_prompt/repo/sqlite_repo/quiz.py` の `score_free_answers_db`
- 読む: `mcps/dynamic_prompt/server/src/dynamic_prompt/tools/quiz.py` の `score_free_answers` — 件数を文面に使う
- 読む: `mcps/dynamic_prompt/server/tests/test_repo_contract.py` の `TestQuizFree` — 両方の実装に同じテストを流す

**移行（優先度: 高）**

- 読む: `mcps/dynamic_prompt/server/src/dynamic_prompt/migrate_to_firestore.py` の `_session_payload` と、`server/tests/test_migrate_to_firestore.py`
- 読む: `mcps/dynamic_prompt/server/src/dynamic_prompt/repo/firestore_repo/quiz.py` の `backfill_missing_slugs` — 空の `slug` は起動時に埋まる

**memo（優先度: 高）**

- 読む: `mcps/memo/src/memo/infra/database.py` の `DB_PATH`、`infra/env.py`、`infra/embedding.py` — `load_env()` を import 時に呼ぶ既存の形
- 読む: `mcps/memo/src/memo/repository/memo.py` の `search_memos_db`

## 触るファイル

### 変更

- `mcps/dynamic_prompt/server/src/dynamic_prompt/repo/firestore_repo/quiz.py`・`repo/sqlite_repo/quiz.py`・`repo/base.py`（Protocol の docstring）
- `mcps/dynamic_prompt/server/src/dynamic_prompt/migrate_to_firestore.py`
- `mcps/dynamic_prompt/server/tests/test_repo_contract.py`・`test_migrate_to_firestore.py`
- `mcps/dynamic_prompt/TOOLS.md`（`score_free_answers`）・`docs/SCHEMA.md`（`slug` の移行の説明）
- `mcps/memo/src/memo/infra/database.py`・`repository/memo.py`
- `mcps/memo/src/memo/tests/test_memo_repository.py` と、`DB_PATH` のテスト（置き場所は既存のファイルを見て決める）
- `mcps/memo/docs/FOLDER_STRUCTURE.md`・`docs/SCHEMA.md`・`docs/features/memo.md`・`README.md`・`.env.example`

## 決定事項・注意点／落とし穴

| 決定                                                                                     | 理由                                                                                                                            |
| ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| 該当しない番号は黙って飛ばし、`scored_count`・`correct_count` には保存した分だけを数える | 今は両方の実装が、渡された数をそのまま「採点した」と返す。書けなかったことが AI に伝わらない                                    |
| 1 件も保存しなかったら `scored_at` を書かない（SQLite の挙動も変わる）                   | 書くと、何も採点していないのに `get_unscored_quizzes` から消え、採点し直せない                                                  |
| Firestore は、先に問題の一覧を読んで種類を確かめる                                       | 複合インデックスを足さない決まり（`firestore_repo/AGENTS.md`）を守れる。問題は 1 セッション分なので読み取りは少ない             |
| `question_index` は文字列にして突き合わせる                                              | Firestore の文書 ID が文字列。今は `"0"` で渡されても両方の実装で通るので、その動きを保つ                                       |
| 移行元の `slug` が無い・空なら、そのまま渡して起動時の補完に任せる                       | 古い SQLite には列が無い。補完の仕組みはすでにある                                                                              |
| `memo` は `infra/database.py` で `DB_PATH` を決める直前に `load_env()` を呼ぶ            | MCP サーバー・`memo-admin`・`memo-migrate` のどれもが通る。`DB_PATH` を関数にすると、差し替えているテストと移行の入口まで変わる |
| `matched_keywords` を、ASCII だけ小文字にして比べる                                      | SQLite の `LIKE` と同じ規則。検索の側を変えるとヒットする件数が変わる                                                           |

- **`memo.server.mcp.main` を import するだけで `init_db()` が走り、既定の場所に `memo.db` ができる。** import の順番は確認済み（`database` のほうが `load_env()` より先）なので、確かめ直さない。`DB_PATH` のテストは、子プロセスで `memo.infra.env._ENV_PATH` を一時ファイルに差し替え、`memo.infra.database` だけを import する。親の `MEMO_DB_PATH` は渡さない。
- `.env` にすでに `MEMO_DB_PATH` を書いている端末では、直した後に開く DB が変わり、メモが消えたように見える。この Mac には `mcps/memo/.env` が無い。ほかの端末向けに下の「報告事項」に入れてある。
- `.env.example` の `MEMO_DB_PATH` はコメントアウトした例にする。空の値は DB を開けないパスになり、値を書くとコピーした端末で DB の場所が変わる。
- `test_migrate_to_firestore.py` は書き込む内容を完全一致で比べているので、`slug` を足すと期待値も変わる。
- Firestore の契約テストは、エミュレータが無いと飛ばされる。2026-12-26 の時点で Docker は起動していなかった。起動できなければ `gcloud beta emulators firestore start --host-port=127.0.0.1:8085` で立て、`FIRESTORE_EMULATOR_HOST=127.0.0.1:8085` と `GOOGLE_CLOUD_PROJECT=dynamic-prompt-mcp-test` を渡して `test_repo_contract.py` を直接流す（`task` は必ず Docker を呼ぶ）。それも無理なら、ほかの 3 項目を先に済ませ、採点だけを残して `paused` にし、ユーザーに頼む。Firestore 側を試さないまま `done` にしない。
- `migrate_to_firestore.py` は、まだ使うので、消さずに直す（2026-12-26 ユーザー決定）。
- 自動リファクタの測定（`workflow` の `auto-refactor-improvements` の Step 5）が `mcps/dynamic_prompt` を対象にする。測定中は `repo/` を変えない。

## ルール更新ポイント

- `mcps/memo/docs/FOLDER_STRUCTURE.md` の `infra/env.py` の行: `load_env()` を呼ぶモジュールに `infra.database` を足す。

## 進め方

- **実行主体**: メイン。
- 検証: `uv run --package dynamic_prompt pytest mcps/dynamic_prompt/server/tests/`、`mcps/dynamic_prompt` で `task local:firestore:test`、`uv run --package memo pytest mcps/memo/src/memo/tests/`。
- 直した不具合ごとに、直す前のコードで落ちるテストを付ける。1 つの不具合を 1 コミットにする（単独で戻せるように）。
- ほかのエージェントも同じツリーで作業しているので、着手前とコミット前に、このリポジトリで `git status` を見る。自分のものでない変更は、ステージも退避もしない。

## 報告事項

- [ ] `mcps/memo/.env` に `MEMO_DB_PATH` を書いている端末では、更新後に開く DB が変わる。今までのメモは既定の `src/memo/memo.db` にあるので、要るなら移す（`memo-env`）
- [ ] `dynamic_prompt` の採点の修正は、Cloud Run へデプロイし直すまで本番に効かない。デプロイするかはユーザーが決める（`scoring`）

## 完了記録
