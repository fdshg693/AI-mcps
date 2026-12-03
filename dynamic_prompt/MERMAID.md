# dynamic_prompt の構成

サービスがどう分かれ、認証がどこで切れ、GCP のどの部品に載るかの概要。起動は [README.md](README.md)、モジュール配線は [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)、データの形は [docs/SCHEMA.md](docs/SCHEMA.md)、デプロイ手順は [docs/INFRA.md](docs/INFRA.md)、Claude.ai との OAuth の手順は [docs/OAUTH_FLOW.md](docs/OAUTH_FLOW.md)。

本番で動くプロセスは 2 つ。MCP とクイズ UI は同じプロセス、管理 Web は別の Cloud Run。語彙・クイズ・話題・クイズ入口の資格情報は Firestore に一つ。プロンプト YAML と FastMCP のホームは GCS のバケットに一つ。

## 全体（本番）

リージョンは `asia-northeast1`。Cloud Run の IAM は両サービスとも `allUsers` に `roles/run.invoker` を付けている。到達したあとの判断は各アプリが行う。

```mermaid
flowchart LR
  Claude["Claude.ai"]
  Learner["学習者のブラウザ"]
  AdminUser["管理者のブラウザ"]
  Google["Google OAuth"]

  subgraph GCP["GCP"]
    MCP["Cloud Run\ndynamic-prompt\n最大 1"]
    Admin["Cloud Run\ndynamic-prompt-admin\n最大 5"]
    FS[("Firestore\n(default)")]
    GCS[("GCS\nproject_id-dp-data")]
  end

  Claude -->|"外側 OAuth のあと Bearer /mcp"| MCP
  Claude -->|"内側 OAuth"| Google
  MCP -->|"/auth/callback"| Google
  Learner -->|"/q/{slug}"| MCP
  AdminUser --> Admin
  Admin -->|"管理画面の Google サインイン"| Google
  Admin -->|"Bearer /admin/api"| MCP
  MCP --> FS
  MCP --> GCS
  Admin --> FS
  Admin --> GCS
```

MCP サービスのランタイム SA は `dynamic-prompt`。管理 Web は `dynamic-prompt-admin`。バケットは GCS ボリュームとして MCP の `/data` にマウントされる。管理 Web にそのマウントは無い。

## 手元

stdio が既定。クイズ UI は同じプロセスのデーモンスレッドで、管理ルートも Google OAuth も載らない。データは SQLite。

```mermaid
flowchart LR
  Desktop["Claude Desktop など"]
  Browser["ブラウザ\n127.0.0.1:8765–8767"]

  subgraph Proc["dynamic_prompt（1プロセス）"]
    Stdio["stdio"]
    Quiz["クイズ UI"]
  end

  DB[("vocab.db")]

  Desktop --> Stdio
  Browser --> Quiz
  Stdio --> DB
  Quiz --> DB
```

管理 Web を手元で動かすときは HTTP モードにする。語彙とクイズ一覧は MCP が見ているデータを出す。エミュレータの中身を見るには、MCP を `DATA_BACKEND=firestore` かつ `FIRESTORE_EMULATOR_HOST=127.0.0.1:8085` で起動する。管理画面は Firestore を開かない。手順は [admin-web/README.md](admin-web/README.md)。

```mermaid
flowchart LR
  AdminBrowser["ブラウザ\nlocalhost:3000"]
  Admin["admin-web\npnpm dev"]
  MCP["dynamic_prompt\nTRANSPORT=http :8080"]
  Emu[("Firestore emulator\n:8085")]

  AdminBrowser --> Admin
  Admin -->|"Bearer /admin/api"| MCP
  MCP --> Emu
```

`GOOGLE_CLIENT_ID` と `GOOGLE_CLIENT_SECRET` が両方あるときだけ `/mcp` に Google OAuth が付く。手元で未設定なら `/mcp` は認証なし。

## HTTP プロセスの中

Cloud Run の `dynamic-prompt` はポート 8080 の Starlette 一つ。ルートは `quiz_routes`、管理 API、`/static`、最後に `Mount("/")` の順。`Mount` が `/mcp` と `/health` を受ける。`MCP_ADMIN_TOKEN` が空なら管理ルートは登録されない。

```mermaid
flowchart TB
  subgraph Proc["dynamic-prompt（HTTP・1プロセス）"]
    Quiz["クイズ\n/ と /q/{slug} と /api と /events"]
    AdminAPI["管理 API\n/admin/api/*"]
    Static["/static"]
    Mount["/mcp と /health"]
    Tools["MCP ツール"]
    Gate["quiz_gate"]
    Store["ConfigStore\nTTL 既定 60 秒"]
    Repo["get_repo()"]
  end

  FS[("Firestore")]
  GCS[("GCS prompts/")]

  Quiz --> Gate
  Gate --> Repo
  Quiz --> Repo
  AdminAPI --> Repo
  AdminAPI --> Store
  Mount --> Tools
  Tools --> Repo
  Tools --> Store
  Repo --> FS
  Store --> GCS
```

stdio のときクイズは別ポートのスレッドで、ツール本体は stdio。HTTP のときは同じイベントループに載る。SSE のキューはプロセスのメモリだけで、インスタンス間では共有しない。`/q/{slug}` は Firestore のそのセッションだけを読む。

`max_instance_count = 1` は Firestore の都合ではない。`FASTMCP_HOME=/data/.fastmcp` が GCS マウント上の単一書き込みだから、インスタンスは 1 のままにする。

## 認証境界

IAM は両 Cloud Run を公開呼び出しにする。次の境界はアプリの中にある。

```mermaid
flowchart TD
  Req["dynamic-prompt への HTTP"] --> Path{"パス"}

  Path -->|"/mcp"| McpAuth["Google OAuth 2.1\n外側は FastMCP のクライアント\n内側は Google ログイン"]
  Path -->|"/health と /static"| Open["アプリ認証なし"]
  Path -->|"/admin/api/*"| Bearer["Authorization: Bearer\nMCP_ADMIN_TOKEN"]
  Path -->|"クイズ"| Mode{"access_mode"}

  McpAuth --> Allow{"ALLOWED_EMAILS"}
  Allow -->|"空"| AnyGoogle["検証できた Google アカウントを通す"]
  Allow -->|"メール一覧"| Listed["一覧のメールだけ通す"]

  Mode -->|"open"| QuizOpen["問題 JSON を返す"]
  Mode -->|"gated"| QuizGated["一時キーとパスワード\n通過後は署名クッキー"]
  Mode -->|"closed"| QuizClosed["問題を返さない"]
```

| 入口                                              | 要求するもの                                                                                                   |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `/mcp`                                            | FastMCP が発行した Bearer。内側で Google のトークンを検証する。`ALLOWED_EMAILS` があるとそのメールだけ         |
| `/health`、`/static`                              | なし                                                                                                           |
| `/admin/api/health`、`reload-config`、`quiz-gate` | `MCP_ADMIN_TOKEN` と一致する Bearer。`hmac.compare_digest`。`X-User-Email` はログだけで、認可には使わない      |
| クイズ（`open`）                                  | なし。stdio、SQLite、パスワード未設定の公開 HTTP                                                               |
| クイズ（`gated`）                                 | そのスラッグの生きている一時キーと、固定パスワード。通過後は `QUIZ_COOKIE_SECRET` で署名した httpOnly クッキー |
| クイズ（`closed`）                                | 問題を返さない。パスワード失効後、またはパスワードがあるのに署名鍵が無いとき                                   |

`ALLOWED_EMAILS` は MCP と管理 Web で同じ Terraform 変数 `allowed_emails` を渡す。空のときの結果はサービスごとに違う。

| サービス | 空のとき                                         |
| -------- | ------------------------------------------------ |
| MCP      | どの Google アカウントも通す。起動時に警告を出す |
| 管理 Web | 誰も入れない                                     |

### `/mcp` の二層

Claude.ai から見ると OAuth が二段ある。クライアント登録の curl と各パラメータは [docs/OAUTH_FLOW.md](docs/OAUTH_FLOW.md)。

| 層   | 向き                | クライアント ID                 | 役割                       |
| ---- | ------------------- | ------------------------------- | -------------------------- |
| 外側 | Claude.ai → FastMCP | `POST /register` で得た UUID    | `/mcp` へのアクセス        |
| 内側 | FastMCP → Google    | GCP Console の Web クライアント | 利用者の Google アカウント |

```mermaid
sequenceDiagram
  participant Claude as Claude.ai
  participant MCP as dynamic-prompt
  participant Google as Google
  participant Browser as ブラウザ

  Claude->>MCP: GET /authorize
  MCP->>Browser: 302 accounts.google.com
  Browser->>Google: ログインと同意
  Google->>MCP: GET /auth/callback
  MCP->>Google: POST oauth2.googleapis.com/token
  Google-->>MCP: id_token
  MCP-->>Claude: 302 claude.ai の callback
  Claude->>MCP: POST /token
  MCP-->>Claude: access_token
  Claude->>MCP: POST /mcp（Bearer）
```

外側のクライアント登録は `FASTMCP_HOME`（本番は `/data/.fastmcp`）に残る。GCS マウントがこれを再起動のあとも保持する。

内側のリダイレクト URI は `{SERVICE_URL}/auth/callback`。本番の Google クライアントはこれ一つで、管理 Web の `{admin_service_url}/api/auth/callback/google` と手元の `http://localhost:3000/api/auth/callback/google` も同じクライアントに足す。Terraform の `google_client_*` と `admin_google_*` は別変数で、本番では同じクライアントの値を入れる。

### クイズ入口

ゲートの判定は `TRANSPORT=http` かつ `DATA_BACKEND=firestore` のときだけ行う。それ以外は資格情報の中身に関わらず `open`。

```mermaid
stateDiagram-v2
  [*] --> Open
  Open --> Gated: パスワード設定かつ署名鍵あり
  Open --> Closed: パスワード設定かつ署名鍵なし
  Gated --> Gated: パスワード更新で世代が上がる
  Gated --> Closed: パスワード失効
  Closed --> Gated: パスワード再設定かつ署名鍵あり
```

| 状態     | 条件                                                      | ブラウザから見えるもの                                                     |
| -------- | --------------------------------------------------------- | -------------------------------------------------------------------------- |
| `open`   | 世代 0 でハッシュなし                                     | いままでのクイズ UI。SSE も `/api/pending` も動く                          |
| `gated`  | ハッシュあり、かつ `QUIZ_COOKIE_SECRET` あり              | `?k=` が生きているキーのときだけパスワード欄。通過後のクッキーは世代と期限 |
| `closed` | 世代 1 以上でハッシュなし、またはハッシュありで署名鍵なし | 問題 JSON を返さない。SSE も止める                                         |

一時キーの期限は 24 時間、クッキーは 12 時間。失敗は 5 回で 1 分、10 回で 15 分、20 回で 1 時間ロックする。平文のパスワードと生の一時キーは保存しない。ハッシュは scrypt、キーは SHA-256。生のキーが返るのはリンク発行の応答と、ツールが返す URL の一度だけ。

`gated` のあとで問題 JSON を返すのは `GET /api/quizzes/{slug}` と `POST /api/quizzes/{slug}/submit` だけで、クッキーの世代が一致し、そのスラッグに生きているキーが残っているとき。`POST /api/save_words` はクッキーだけで、生きているキーは要らない。`/`、`/events`、`/api/pending`、整数 ID の `POST /api/submit` はクッキーがあっても問題を返さない。

### 管理 Web

`login` と `/api/auth` 以外は Auth.js のセッションが要る。API はセッションが無いと 401、画面は `/login` へ戻す。サインイン時に許可リストと照合し、`email_verified === false` は拒否する。セッションは JWT。

```mermaid
flowchart TB
  Browser["管理者のブラウザ"]

  subgraph Admin["dynamic-prompt-admin"]
    Proxy["proxy.ts\nlogin と api/auth 以外"]
    SignIn["Google サインイン\n許可メールだけ"]
    Vocab["語彙"]
    Yaml["プロンプト YAML"]
    Quizzes["クイズ入口"]
  end

  FS[("Firestore")]
  GCS[("GCS prompts/")]
  MCP["dynamic-prompt\n/admin/api"]

  Browser --> Proxy --> SignIn
  SignIn --> Vocab
  SignIn --> Yaml
  SignIn --> Quizzes
  Vocab -->|"/admin/api/vocab"| MCP
  Quizzes -->|"一覧とパスワードとリンク"| MCP
  Yaml --> GCS
  Yaml -->|"保存のあと reload-config"| MCP
  MCP --> FS
```

ブラウザに `MCP_ADMIN_TOKEN` は渡さない。管理 Web のサーバーが Bearer を付けて MCP を呼ぶ。パスワードのハッシュを管理 Web が Firestore に書くことはない。語彙とクイズ一覧も管理 API 経由で、管理画面は Firestore を開かない。

| 画面           | 読み                                         | 書き                                                                     |
| -------------- | -------------------------------------------- | ------------------------------------------------------------------------ |
| 語彙           | 管理 API `GET /admin/api/vocab`              | `PATCH` と `DELETE` の `/admin/api/vocab/{id}`。画面は `/api/vocab/[id]` |
| プロンプト     | GCS `prompts/`                               | 同じオブジェクト。成功後に `POST /admin/api/reload-config`               |
| クイズ         | 管理 API `GET /admin/api/quizzes`            | パスワードとリンクは `/admin/api/quiz-gate/*` だけ                       |
| ダッシュボード | イメージビルド時に焼いた URL。件数は語彙一覧 | なし                                                                     |

ダッシュボードの接続先（サービス URL、MCP、管理 Web、イメージ）は管理イメージをビルドしたときの terraform output。実行中の環境変数では更新されない。URL を変えたあとは管理イメージを作り直す。

## データの置き場

呼び出し側は `get_repo()` の `vocab` / `quiz` / `topic` / `gate` だけを見る。本番は `DATA_BACKEND=firestore`。Cloud Run に `DB_PATH` は付けない。既定の SQLite は手元用。

| 置き場                    | 中身                                                                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Firestore `(default)`     | `unknown_words`、`quiz_sessions` とサブコレクション `questions`、`story_topics`、`counters`、`quiz_gate/credential`、`quiz_temp_keys` |
| GCS `prompts/`            | `user_config.yaml`、`app_config.yaml`、`instructions.yaml`、`languages/`                                                              |
| GCS を `/data` にマウント | `.fastmcp/`（OAuth のクライアント登録）、`_backup/` と `_archived/`（切替前の SQLite）                                                |
| 手元の `vocab.db`         | `DATA_BACKEND` 未設定の SQLite。本番プロセスは開かない                                                                                |

設定の読み込みは `PROMPTS_URI`。未設定ならパッケージルートの `prompts/`、`gs://` ならそのプレフィックス。TTL 切れで裏読みし、失敗した回は直前のキャッシュを出し続ける。`reload-config` と MCP ツール `reload_config` は TTL を待たずに読み直す。

## インフラ

Terraform が作る実行面は Cloud Run 二つ、Artifact Registry、GCS バケット、Firestore。有効化する API は Cloud Run、Artifact Registry、Cloud Build、Firestore。OAuth クライアントは Console で作り、Terraform の外にある。

```mermaid
flowchart TB
  subgraph Build["ビルド"]
    CB["Cloud Build"]
    AR["Artifact Registry\ndynamic-prompt"]
  end

  subgraph Run["Cloud Run"]
    MCP["dynamic-prompt\nimage server\n512Mi / 最大 1"]
    Admin["dynamic-prompt-admin\nimage admin\n512Mi / 最大 5"]
  end

  Bucket[("GCS\nproject_id-dp-data\nprevent_destroy")]
  FS[("Firestore Native\n(default)\ndelete protection")]
  OAuth["Google Auth Platform\nWeb クライアント 1 つ"]

  CB -->|"server と admin"| AR
  AR --> MCP
  AR --> Admin
  Bucket -->|"ボリューム /data"| MCP
  MCP --> FS
  Admin -->|"objectAdmin"| Bucket
  MCP --> OAuth
  Admin --> OAuth
```

イメージのパスは `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/server` と、同じリポジトリの `admin`。ビルドコンテキストは `mcps/` のルート。

| ランタイム SA          | 付与                                                                                |
| ---------------------- | ----------------------------------------------------------------------------------- |
| `dynamic-prompt`       | プロジェクトの `roles/datastore.user`。データバケットの `roles/storage.objectUser`  |
| `dynamic-prompt-admin` | プロジェクトの `roles/datastore.user`。データバケットの `roles/storage.objectAdmin` |

バケットと Firestore は `prevent_destroy`。Firestore は delete protection も有効。管理 Web の `deletion_protection` は false で、このサービスだけ消せる。MCP サービスはプロバイダ既定の削除保護が残る。

秘密は `terraform.tfvars` だけに置く。`mcp_admin_token`、`quiz_cookie_secret`、`nextauth_secret`、Google クライアントシークレット。イメージには焼かない。本番の管理 Web に `FIRESTORE_EMULATOR_HOST` は付けない。
