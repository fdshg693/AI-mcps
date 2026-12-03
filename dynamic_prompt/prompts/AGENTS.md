# `prompts/` — YAML 設定

未設定の `PROMPTS_URI` はここを読む。`gs://` のときは GCS の同じ形。編集後は `server/validate.py`。

- `user_config.yaml` — 母語、再出題までの待ち時間
- `app_config.yaml` — 取得語数、クイズサーバーのポート
- `instructions.yaml` — `{variable}` 付きの指示テンプレート
- `languages/` — 言語プロファイル。追加は `<code>.yaml` を 1 枚
