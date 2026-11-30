# `terraform/` — GCP リソース

`terraform.tfvars` と state は gitignore。バケットと Firestore `(default)` は `prevent_destroy`（Firestore は delete protection も有効）。Cloud Run の `max_instance_count = 1` は GCS 上の `FASTMCP_HOME` を単一書き込みに保つため変えない。`DATA_BACKEND=firestore`。`DB_PATH` は付けない。`/data` マウントと `FASTMCP_HOME` は残す。ランタイムは専用サービスアカウント `google_service_account.app`（`roles/datastore.user` と、データバケットの `roles/storage.objectUser`）。`mcp_admin_token` と `quiz_cookie_secret` の実値は tfvars だけに置く。どちらもデフォルトなし。

- `main.tf` / `variables.tf` / `outputs.tf` — 入口と入出力。管理 Web の URL は `admin_service_url`
- `cloud_run.tf` / `registry.tf` / `storage.tf` / `iam.tf` / `firestore.tf` — MCP サービス、Artifact Registry、GCS、権限、Firestore
- `cloud_run_admin.tf` / `iam_admin.tf` — 管理 Web（`dynamic-prompt-admin`）。専用 SA、`allUsers` の invoker、`datastore.user`、バケットの `objectAdmin`。`deletion_protection = false`
- `terraform.tfvars.example` — 変数の見本。管理用の秘密にデフォルト値は置かない
- `OAUTH_FLOW.md` — Google OAuth のシーケンス
- `MEMO.md` — OAuth 導入時の確認事項
