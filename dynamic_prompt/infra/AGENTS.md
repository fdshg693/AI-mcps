# `infra/` — Cloud Run 向けのデプロイ

コマンドは [justfile](justfile)。詳細は [docs/INFRA.md](../docs/INFRA.md)。Docker のビルドコンテキストは `mcps/` のルート（アンブレラのルートにしない）。

GCP の project は `terraform/terraform.tfvars` の `project_id`（justfile だけは `GCP_PROJECT_ID` で上書き可）、region は `asia-northeast1`。Cloud Run は `max_instance_count = 1`（SQLite の単一書き込み。変えない）。永続化は GCS を `/data` にマウント。認証は FastMCP `GoogleProvider`（OAuth 2.1、`/mcp` のみ）。`terraform.tfvars` と state は gitignore。GCS バケットは `prevent_destroy`。

新しいプロジェクトへの初回は `just deploy` だけでは通らない。順序は [docs/INFRA.md の First deployment](../docs/INFRA.md#first-deployment-to-a-new-project)。GCP を呼ぶレシピは `--project={{ project_id }}` を付ける（gcloud の既定プロジェクトに向けない）。

- `Dockerfile` — Python 3.13-slim + uv
- `cloudbuild.yaml` — Cloud Build
- `firestore-emulator.compose.yml` — ローカルエミュレータ（ポート 8085）
- `terraform/` — GCP リソース
