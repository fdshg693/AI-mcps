# `terraform/` — GCP リソース

`terraform.tfvars` と state は gitignore。バケットは `prevent_destroy`。Cloud Run の `max_instance_count = 1` は SQLite の単一書き込みのため変えない。

- `main.tf` / `variables.tf` / `outputs.tf` — 入口と入出力
- `cloud_run.tf` / `registry.tf` / `storage.tf` / `iam.tf` — サービス、Artifact Registry、GCS、権限
- `terraform.tfvars.example` — 変数の見本
- `OAUTH_FLOW.md` — Google OAuth のシーケンス
- `MEMO.md` — OAuth 導入時の確認事項
