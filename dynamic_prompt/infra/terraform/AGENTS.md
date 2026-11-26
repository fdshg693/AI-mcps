# `terraform/` — GCP リソース

`terraform.tfvars` と state は gitignore。バケットと Firestore `(default)` は `prevent_destroy`（Firestore は delete protection も有効）。Cloud Run の `max_instance_count = 1` は SQLite の単一書き込みのため変えない。`DATA_BACKEND` は未設定で、プロセスは SQLite のまま。ランタイムは専用サービスアカウント `google_service_account.app`（`roles/datastore.user` と、データバケットの `roles/storage.objectUser`）。`mcp_admin_token` の実値は tfvars だけに置く。

- `main.tf` / `variables.tf` / `outputs.tf` — 入口と入出力
- `cloud_run.tf` / `registry.tf` / `storage.tf` / `iam.tf` / `firestore.tf` — サービス、Artifact Registry、GCS、権限、Firestore
- `terraform.tfvars.example` — 変数の見本
- `OAUTH_FLOW.md` — Google OAuth のシーケンス
- `MEMO.md` — OAuth 導入時の確認事項
