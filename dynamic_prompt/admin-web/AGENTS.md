<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

# `admin-web/` — 管理画面

手順は [README.md](README.md)。本番の Cloud Run は [docs/INFRA.md](../docs/INFRA.md) の `dynamic-prompt-admin`。

- `src/auth.ts` / `src/proxy.ts` — 本番は IAP の JWT（`x-goog-iap-jwt-assertion`）の email が `ADMIN_EMAIL` と一致すればセッションを作る。署名のないメールヘッダーでは判定しない。JWT が無いローカルは NextAuth の Google で、一致するメールだけ。空なら誰も入れない。許可リストは使わない。`api/auth` 以外を保護する
- `src/lib/vocab.ts` — 語彙の一覧・更新・削除。管理 API を呼ぶ。Bearer はサーバだけ。更新は `status` と `context` だけ
- `src/app/(app)/quizzes/` — クイズ入口。一覧も管理 API。パスワードとリンクの書き込みは `/api/quiz-gate` 経由で MCP の管理 API
- `src/lib/gcs.ts` / `src/lib/mcp-client.ts` / `src/lib/save-config.ts` — YAML の保存と削除。`POST /admin/api/validate-config` が 200 のときだけ `gcs.ts` が書く、または消す。GCS クライアントの置き場所は変えない。400 や検証不能では保存も削除もしない。検証済みのあとに reload が失敗しても、保存または削除の結果は成功のまま。直下 3 ファイルと `languages/_default.yaml` は削除しない。バケットだけにあるファイルは、次の `task cloud:prompts:upload`（`gsutil rsync -r -d`）で消える。このコマンドは変えない
- `src/lib/config-guide.ts` — 一覧と編集画面の短い説明（意味、必須キー、削除可否）と、未作成言語の初期文面。長文の手順は `prompts/README.md`
- ダッシュボードの接続先は `SERVICE_URL` / `MCP_ENDPOINT` / `ADMIN_SERVICE_URL` / `IMAGE_REPO`。イメージビルド時の terraform output。未設定なら「未設定」
