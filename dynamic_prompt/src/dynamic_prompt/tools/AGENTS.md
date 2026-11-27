# `tools/` — MCP ツール

登録は `__init__.py` が `instruction`、`vocab`、`quiz`、`topic` を import するだけ。`main` は `import dynamic_prompt.tools` のみで、サブモジュールを直接 import しない。サブモジュールは `dynamic_prompt.tools` を import しない。公開関数は再エクスポートしない。

- `instruction.py` — 変数解決、レンダリング、`determine_language`、`get_instruction`、`reload_config`
- `vocab.py` — `get_words`、`save_words`、`answer_words`
- `quiz.py` — クイズ 6 ツール。`send_quiz` と `send_free_quiz` は別ツールのまま。保存、open のときの push、URL、closed の一文だけを共有し、戻り文は各ツールに残す
- `topic.py` — `get_past_topics`、`save_story_topic`

`push_quiz` と `get_active_port` は `quiz_server` から取る。ゲート中の送信 URL にだけ一時キーが付く。
