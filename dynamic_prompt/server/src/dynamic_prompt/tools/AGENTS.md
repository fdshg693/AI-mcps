# `tools/` — MCP ツール

登録は `__init__.py` が `instruction`、`vocab`、`quiz`、`topic` を import するだけ。`main` は `import dynamic_prompt.tools` のみで、サブモジュールを直接 import しない。サブモジュールは `dynamic_prompt.tools` を import しない。公開関数は再エクスポートしない。

- `instruction.py` — 変数解決、レンダリング、`determine_language`、`get_instruction`、`reload_config`
- `vocab.py` — `get_words`、`save_words`、`answer_words`
- `quiz.py` — クイズ 6 ツール。`send_quiz` と `send_free_quiz` は別ツールのまま。保存、open のときの push、URL、closed の一文だけを共有し、戻り文は各ツールに残す
- `topic.py` — `get_past_topics`、`save_story_topic`

`push_quiz` と `get_active_port` は `quiz_server` から取る。送信 URL の一時キーと push は、呼び出し元（所有者）のゲートで決まる。ゲート中の所有者にだけ一時キーが付き、`open`（stdio など）のときだけ push する。

学習言語は `language` 引数で受け、`resolve_language()` で決める。接続や `Context.set_state` には持たせない（プロトコル 2026-07-28 では次の呼び出しで消える）。repo へ渡す `owner` は `session.caller_email()`（メールが無ければ空）。セッション ID を取るツールは、所有者が違えば「No quiz session」を返す。`reload_config` はメールがある呼び出しでは `ADMIN_EMAIL` と一致したときだけ実行し、ツール一覧からは消さない。
