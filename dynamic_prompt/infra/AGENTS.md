# `infra/` — Cloud Run 向けのデプロイ

コマンドはパッケージルートの [Taskfile.yml](../Taskfile.yml)（`task`）。このディレクトリは Docker / Cloud Build / Terraform の定義だけ。詳細は [docs/INFRA.md](../docs/INFRA.md)。Docker のビルドコンテキストは `mcps/` のルート（アンブレラのルートにしない）。

GCP の project は `terraform/terraform.tfvars` の `project_id`（Taskfile は `GCP_PROJECT_ID` で上書き可）、region は `asia-northeast1`。MCP の Cloud Run は `max_instance_count = 1`（`FASTMCP_HOME` が GCS マウント上にある。変えない）。管理 Web は別サービス `dynamic-prompt-admin`（最大 5）。語彙・クイズ・話題は Firestore（`DATA_BACKEND=firestore`）。GCS の `/data` は FastMCP のホーム、プロンプト、退避した SQLite。認証は FastMCP `GoogleProvider`（OAuth 2.1、`/mcp` のみ）。管理 Web の本番は IAP と `ADMIN_EMAIL`。許可リストでは判定しない。MCP の `allUsers` は残す。`terraform.tfvars` と state は gitignore。GCS バケットは `prevent_destroy`。

新しいプロジェクトへの初回は `task cloud:mcp:deploy` だけでは通らない。順序は [docs/INFRA.md の First deployment](../docs/INFRA.md#first-deployment-to-a-new-project)。GCP を呼ぶタスクは `--project` に Taskfile が解決した project id を付ける（gcloud の既定プロジェクトに向けない）。

- `Dockerfile` — Python 3.13-slim + uv。依存はアンブレラの `uv.lock` から書き出した一覧で入れる（`task lock:export`。[Image versions](../docs/INFRA.md#image-versions)）
- `cloudbuild.yaml` — MCP の Cloud Build
- `cloudbuild-admin-web.yaml` — 管理 Web の Cloud Build。イメージは Artifact Registry の `dynamic-prompt/admin`。コンテキストは `mcps/` のルート。`task cloud:admin:build` が terraform output の URL を build-arg で渡す
- `firestore-emulator.compose.yml` — ローカルエミュレータ（ポート 8085）
- `terraform/` — GCP リソース。管理 Web は `cloud_run_admin.tf` と `iam_admin.tf`
