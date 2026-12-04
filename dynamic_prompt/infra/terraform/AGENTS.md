# `terraform/` — GCP リソース

`terraform.tfvars` と state は gitignore。バケットと Firestore `(default)` は `prevent_destroy`（Firestore は delete protection も有効）。Cloud Run の `max_instance_count = 1` は GCS 上の `FASTMCP_HOME` を単一書き込みに保つため変えない。`DATA_BACKEND=firestore`。`DB_PATH` は付けない。`/data` マウントと `FASTMCP_HOME` は残す。ランタイムは専用サービスアカウント `google_service_account.app`（`roles/datastore.user` と、データバケットの `roles/storage.objectUser`）。`mcp_admin_token` と `quiz_cookie_secret` の実値は tfvars だけに置く。どちらもデフォルトなし。

- `main.tf` / `variables.tf` / `outputs.tf` — 入口と入出力。管理 Web の URL は `admin_service_url`
- `cloud_run.tf` / `registry.tf` / `storage.tf` / `iam.tf` / `firestore.tf` — MCP サービス、Artifact Registry、GCS、権限、Firestore
- `cloud_run_admin.tf` / `iam_admin.tf` — 管理 Web（`dynamic-prompt-admin`）。専用 SA、IAP（`iap_enabled`）、IAP サービスエージェントの `roles/run.invoker`、管理者 1 人の `roles/iap.httpsResourceAccessor`、`datastore.user`、バケットの `objectAdmin`。`allUsers` の invoker は付けない。`deletion_protection = false`。最大 5 と、MCP の `allUsers`・`max_instance_count = 1` は変えない
- `terraform.tfvars.example` — 変数の見本。管理用の秘密にデフォルト値は置かない

`allowed_emails` は MCP の学習者だけ。空なら OAuth 有効な MCP は誰も入れないので、apply 前に空でないことを確かめる。管理者は `admin_email`。IAP 用のカスタム OAuth クライアントは Console で作り、変数にしない。手順は [docs/INFRA.md](../../docs/INFRA.md)。OAuth のシーケンスは [docs/OAUTH_FLOW.md](../../docs/OAUTH_FLOW.md)、導入時の確認事項は [docs/INFRA_MEMO.md](../../docs/INFRA_MEMO.md)。
