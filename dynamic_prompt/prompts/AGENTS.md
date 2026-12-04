# `prompts/` — YAML 設定

未設定の `PROMPTS_URI` はここを読む。`gs://` のときは GCS の同じ形。編集後は `server/validate.py`（手元の `prompts/` だけを見る）。

作り方・必須項目・削除可否は [README.md](README.md)。

- `user_config.yaml` — 母語、再出題までの待ち時間。この 1 枚を編集する
- `app_config.yaml` — 取得語数、クイズサーバーのポート。この 1 枚を編集する
- `instructions.yaml` — 指示のマップ。指示名をこのファイルに足す
- `languages/` — 言語プロファイル。追加は `<code>.yaml` を 1 枚。`_default.yaml` は未登録言語向け
