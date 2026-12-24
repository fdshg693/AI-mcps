# dynamic_prompt の構成

サービスがどう分かれ、認証がどこで切れ、GCP のどの部品に載るかの概要。起動は [README.md](README.md)、モジュール配線は [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)、データの形は [docs/SCHEMA.md](docs/SCHEMA.md)、デプロイ手順は [docs/INFRA.md](docs/INFRA.md)、Claude.ai との OAuth の手順は [docs/OAUTH_FLOW.md](docs/OAUTH_FLOW.md)。

本番で動くプロセスは 2 つ。MCP とクイズ UI は同じプロセス、管理 Web は別の Cloud Run。語彙・クイズ・話題・クイズ入口の資格情報は Firestore に一つで、行ごとに所有者（学習者のログインメール）を持つ。プロンプト YAML と FastMCP のホームは GCS のバケットに一つで、全学習者が共有する。

## 全体（本番）

リージョンは `asia-northeast1`。MCP の Cloud Run は `allUsers` に `roles/run.invoker` を付けた公開のままで、学習者の判断はアプリが行う。管理 Web だけ IAP を付け、`allUsers` は外している。IAP のメンバーは管理者 1 人。

```mermaid
flowchart LR
  Claude["Claude.ai"]
  Learner["学習者のブラウザ"]
  AdminUser["管理者のブラウザ"]
  Google["Google OAuth"]

  subgraph GCP["GCP"]
    MCP["Cloud Run\ndynamic-prompt\n最大 1"]
    IAP["IAP\nメンバーは管理者 1 人"]
    Admin["Cloud Run\ndynamic-prompt-admin\n最大 5"]
    FS[("Firestore\n(default)")]
    GCS[("GCS\nproject_id-dp-data")]
  end

  Claude -->|"外側 OAuth のあと Bearer /mcp"| MCP
  Claude -->|"内側 OAuth"| Google
  MCP -->|"/auth/callback"| Google
  Learner -->|"/q/{slug}"| MCP
  AdminUser --> IAP
  IAP -->|"Google サインイン"| Google
  IAP -->|"署名付き JWT"| Admin
  Admin -->|"Bearer /admin/api"| MCP
  MCP --> FS
  MCP --> GCS
  Admin --> GCS
```

MCP サービスのランタイム SA は `dynamic-prompt`。管理 Web は `dynamic-prompt-admin`。バケットは GCS ボリュームとして MCP の `/data` にマウントされる。管理 Web にそのマウントは無く、Firestore も開かない（語彙とクイズは管理 API 経由）。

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

手元の stdio と、`GOOGLE_CLIENT_ID` の無い HTTP にはメールが無い。所有者は空のままで、そのプロセスの利用者は一人として扱う。クイズは `open`。

管理 Web を手元で動かすときは HTTP モードにする。手元に IAP は無く、管理 Web は NextAuth の Google サインインで `ADMIN_EMAIL` と一致するメールだけを入れる。語彙とクイズ一覧は MCP が見ているデータを出す。エミュレータの中身を見るには、MCP を `DATA_BACKEND=firestore` かつ `FIRESTORE_EMULATOR_HOST=127.0.0.1:8085` で起動する。管理画面は Firestore を開かない。手順は [admin-web/README.md](admin-web/README.md)。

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

`GOOGLE_CLIENT_ID` と `GOOGLE_CLIENT_SECRET` が両方あるときだけ `/mcp` に Google OAuth が付く。手元で未設定なら `/mcp` は認証なしで、許可リストも見ない。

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

`max_instance_count = 1` は Firestore の都合ではない。`FASTMCP_HOME=/data/.fastmcp` が GCS マウント上の単一書き込みだから、インスタンスは 1 のままにする。学習者の分離も台数には依らない。ツールは呼び出し元のメールを所有者として `get_repo()` に渡し、学習言語は呼び出しごとに `language` 引数で受け取る。`ConfigStore` はプロセスに 1 つで共有。

## 認証境界

MCP の Cloud Run は IAM で公開呼び出しにし、次の境界をアプリの中に持つ。管理 Web の境界は IAP とアプリの二段（「管理 Web」の節）。

```mermaid
flowchart TD
  Req["dynamic-prompt への HTTP"] --> Path{"パス"}

  Path -->|"/mcp"| McpAuth["Google OAuth 2.1\n外側は FastMCP のクライアント\n内側は Google ログイン"]
  Path -->|"/health と /static"| Open["アプリ認証なし"]
  Path -->|"/admin/api/*"| Bearer["Authorization: Bearer\nMCP_ADMIN_TOKEN"]
  Path -->|"クイズ"| Mode{"access_mode"}

  McpAuth --> Allow{"ALLOWED_EMAILS"}
  Allow -->|"空"| Nobody["誰も通さない\n起動時にエラーを出す"]
  Allow -->|"メール一覧"| Listed["一覧のメールだけ通す\nツールはそのメールの行だけ"]

  Mode -->|"open"| QuizOpen["問題 JSON を返す"]
  Mode -->|"gated"| QuizGated["一時キーと所有者のパスワード\n通過後は所有者の署名クッキー"]
  Mode -->|"closed"| QuizClosed["問題を返さない"]
```

| 入口                 | 要求するもの                                                                                                                                          |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/mcp`               | FastMCP が発行した Bearer。内側で Google のトークンを検証し、メールが `ALLOWED_EMAILS` にあるときだけ通す。空なら誰も通さない                         |
| `/health`、`/static` | なし                                                                                                                                                  |
| `/admin/api/*`       | `MCP_ADMIN_TOKEN` と一致する Bearer。`hmac.compare_digest`。`X-User-Email` はログだけで、認可には使わない。全所有者の全件を返すので学習者には渡さない |
| クイズ（`open`）     | なし。stdio と SQLite（ゲート条件の外）                                                                                                               |
| クイズ（`gated`）    | そのスラッグの生きている一時キーと、スラッグの所有者のパスワード。通過後は所有者・世代・期限を `QUIZ_COOKIE_SECRET` で署名した httpOnly クッキー      |
| クイズ（`closed`）   | 問題を返さない。所有者のパスワードが未設定か失効、または署名鍵が無いとき                                                                              |

学習者と管理者は別の変数で決める。

| 変数                                 | 使う場所                                                                  | 空のとき                                                  |
| ------------------------------------ | ------------------------------------------------------------------------- | --------------------------------------------------------- |
| `ALLOWED_EMAILS`（`allowed_emails`） | MCP の `/mcp` だけ。管理 Web には渡さない                                 | OAuth 有効な MCP は誰も通さない                           |
| `ADMIN_EMAIL`（`admin_email`）       | 管理 Web の入場（IAP のメンバーとアプリの照合）と、MCP の `reload_config` | 管理 Web は誰も入れない。`reload_config` は誰も成功しない |

管理者が MCP も使うなら、同じメールを `allowed_emails` にも書く。MCP ツール `reload_config` は、メールのある呼び出しでは `ADMIN_EMAIL` と一致したときだけ設定を読み直す。stdio と OAuth 無しの HTTP は今までどおり実行できる。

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

内側のリダイレクト URI は `{SERVICE_URL}/auth/callback`。アプリが使う Google クライアントは本番では一つで、管理 Web の `{admin_service_url}/api/auth/callback/google` と手元の `http://localhost:3000/api/auth/callback/google` も同じクライアントに足す。Terraform の `google_client_*` と `admin_google_*` は別変数で、本番では同じクライアントの値を入れている。これとは別に、管理 Web の IAP 用のカスタム OAuth クライアントが一つ要る（Console で作る。Terraform の変数にしない）。

スコープは基本の `openid`、`email`、`profile` だけ。同意画面のテストユーザーでは学習者を絞れないので、絞りは `ALLOWED_EMAILS` で行う。

### クイズ入口

ゲートの判定は `TRANSPORT=http` かつ `DATA_BACKEND=firestore` のときだけ行う。それ以外（stdio、SQLite）は資格情報の中身に関わらず `open`。条件の内側には `open` も共有パスワードも無い。クイズはスラッグから引いた所有者の資格情報で判定する。ログインは要らない。

```mermaid
stateDiagram-v2
  state "ゲート条件の外（stdio、SQLite）" as Outside
  state "ゲート条件の内側（所有者ごと）" as Inside {
    [*] --> Closed
    Closed --> Gated: その所有者のパスワード設定かつ署名鍵あり
    Gated --> Gated: パスワード更新で世代が上がる
    Gated --> Closed: パスワード失効
  }
  [*] --> Outside
  [*] --> Inside
  Outside --> Open
```

| 状態     | 条件                                                           | ブラウザから見えるもの                                                             |
| -------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `open`   | ゲート条件の外                                                 | いままでのクイズ UI。SSE も `/api/pending` も動く                                  |
| `gated`  | 所有者のハッシュあり、かつ `QUIZ_COOKIE_SECRET` あり           | `?k=` が生きているキーのときだけパスワード欄。通過後のクッキーは所有者・世代・期限 |
| `closed` | 所有者のパスワードが未設定（行が無い）か失効、または署名鍵なし | 問題 JSON を返さない。`send_quiz` は保存し、このアカウントにパスワードが無いと返す |

一時キーの期限は 24 時間、クッキーは 12 時間。失敗は所有者ごとに数え、5 回で 1 分、10 回で 15 分、20 回で 1 時間ロックする。ある学習者の失敗が他人のクイズを止めることはない。平文のパスワードと生の一時キーは保存しない。ハッシュは scrypt、キーは SHA-256。生のキーが返るのはリンク発行の応答と、ツールが返す URL の一度だけ。

`gated` のあとで問題 JSON を返すのは `GET /api/quizzes/{slug}` と `POST /api/quizzes/{slug}/submit` だけで、クッキーの所有者がスラッグの所有者と同じで、世代がその所有者の今の世代と一致し、そのスラッグに生きているキーが残っているとき。ある所有者のクッキーで他人のスラッグは開かない。`POST /api/save_words` はクッキーだけで、生きているキーは要らない。語はクッキーの所有者の語彙へ入る。`/`、`/events`、`/api/pending`、整数 ID の `POST /api/submit` はゲート条件の内側ではクッキーがあっても問題を返さない。SSE は `open` のときだけ。

### 管理 Web

管理者 1 人の、全所有者の全件を扱う画面。学習者は入れない。各自が設定を管理する画面も無い。

本番は二段。まず IAP がメンバー（`admin_email` の 1 人）以外を止める。次にアプリが `x-goog-iap-jwt-assertion` を検証し（ES256、`iss` は `https://cloud.google.com/iap`、`aud` は `IAP_AUDIENCE`）、JWT の `email` が `ADMIN_EMAIL` と一致したときだけ Auth.js のセッションを作る。Google のサインイン画面を二度は出さない。署名のない `x-goog-authenticated-user-email` では判定しない。手元は JWT が無いので NextAuth の Google サインインで、`ADMIN_EMAIL` と一致するメールだけ。`email_verified === false` は拒否する。`ADMIN_EMAIL` が空なら誰も入れない。許可リストは使わない。

`login` と `/api/auth` 以外は Auth.js のセッションが要る。API はセッションが無いと 401、画面は `/login` へ戻す。レイアウト、データを読むページ、管理 Web の API も同じメールで照合する。セッションは JWT。

```mermaid
flowchart TB
  Browser["管理者のブラウザ"]
  IAP["IAP（本番だけ）\nメンバーは管理者 1 人"]

  subgraph Admin["dynamic-prompt-admin"]
    Proxy["proxy.ts\nlogin と api/auth 以外"]
    SignIn["IAP の JWT か Google サインイン\nADMIN_EMAIL と一致だけ"]
    Vocab["語彙"]
    Yaml["プロンプト YAML"]
    Quizzes["クイズ入口"]
  end

  FS[("Firestore")]
  GCS[("GCS prompts/")]
  MCP["dynamic-prompt\n/admin/api"]

  Browser --> IAP --> Proxy --> SignIn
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

| 画面           | 読み                                                                    | 書き                                                                                    |
| -------------- | ----------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| 語彙           | 管理 API `GET /admin/api/vocab`。所有者の列付き                         | `PATCH` と `DELETE` の `/admin/api/vocab/{id}`。画面は `/api/vocab/[id]`                |
| プロンプト     | GCS `prompts/`（全学習者で共有）                                        | 同じオブジェクト。成功後に `POST /admin/api/reload-config`                              |
| クイズ         | 管理 API `GET /admin/api/quizzes`。所有者の列と、所有者ごとの入口カード | パスワードは所有者を指定して `/admin/api/quiz-gate/*`。リンクはスラッグから所有者を引く |
| ダッシュボード | イメージビルド時に焼いた URL。件数は語彙一覧                            | なし                                                                                    |

ダッシュボードの接続先（サービス URL、MCP、管理 Web、イメージ）は管理イメージをビルドしたときの terraform output。実行中の環境変数では更新されない。URL を変えたあとは管理イメージを作り直す。

## データの置き場

呼び出し側は `get_repo()` の `vocab` / `quiz` / `topic` / `gate` だけを見る。本番は `DATA_BACKEND=firestore`。Cloud Run に `DB_PATH` は付けない。既定の SQLite は手元用。

| 置き場                    | 中身                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Firestore `(default)`     | `unknown_words`（文書 ID は `v2__{所有者}__{言語}__{語}`）、`quiz_sessions` とサブコレクション `questions`、`story_topics`、`counters`（全所有者で共通の採番）、`quiz_gate/owner__{所有者}`、`quiz_temp_keys`。所有者の無い旧データ（旧 `quiz_gate/credential` を含む）は学習者に出ない。消すなら [docs/INFRA.md](docs/INFRA.md#one-time-cleanup-of-pre-owner-data) の一度きりの手順 |
| GCS `prompts/`            | `user_config.yaml`、`app_config.yaml`、`instructions.yaml`、`languages/`                                                                                                                                                                                                                                                                                                             |
| GCS を `/data` にマウント | `.fastmcp/`（OAuth のクライアント登録）、`_backup/` と `_archived/`（切替前の SQLite）                                                                                                                                                                                                                                                                                               |
| 手元の `vocab.db`         | `DATA_BACKEND` 未設定の SQLite。本番プロセスは開かない                                                                                                                                                                                                                                                                                                                               |

設定の読み込みは `PROMPTS_URI`。未設定ならパッケージルートの `prompts/`、`gs://` ならそのプレフィックス。TTL 切れで裏読みし、失敗した回は直前のキャッシュを出し続ける。`reload-config` と MCP ツール `reload_config` は TTL を待たずに読み直す。

## インフラ

Terraform が作る実行面は Cloud Run 二つ、Artifact Registry、GCS バケット、Firestore。管理 Web の IAP（`iap_enabled` と IAM）も Terraform。有効化する API は Cloud Run、Artifact Registry、Cloud Build、Firestore、IAP。OAuth クライアントは Console で作り、Terraform の外にある。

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
  OAuth["Google Auth Platform\nアプリの Web クライアント 1 つ"]
  IAPClient["Google Auth Platform\nIAP 用のカスタムクライアント"]
  IAP["IAP\nroles/iap.httpsResourceAccessor\n管理者 1 人"]

  CB -->|"server と admin"| AR
  AR --> MCP
  AR --> Admin
  Bucket -->|"ボリューム /data"| MCP
  MCP --> FS
  Admin -->|"objectAdmin"| Bucket
  MCP --> OAuth
  Admin --> OAuth
  IAP -->|"roles/run.invoker（IAP のサービスエージェント）"| Admin
  IAP --> IAPClient
```

イメージのパスは `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/server` と、同じリポジトリの `admin`。ビルドコンテキストは `mcps/` のルート。

| ランタイム SA          | 付与                                                                                |
| ---------------------- | ----------------------------------------------------------------------------------- |
| `dynamic-prompt`       | プロジェクトの `roles/datastore.user`。データバケットの `roles/storage.objectUser`  |
| `dynamic-prompt-admin` | プロジェクトの `roles/datastore.user`。データバケットの `roles/storage.objectAdmin` |

バケットと Firestore は `prevent_destroy`。Firestore は delete protection も有効。管理 Web の `deletion_protection` は false で、このサービスだけ消せる。MCP サービスはプロバイダ既定の削除保護が残る。

秘密は `terraform.tfvars` だけに置く。`mcp_admin_token`、`quiz_cookie_secret`、`nextauth_secret`、Google クライアントシークレット。イメージには焼かない。本番の管理 Web に `FIRESTORE_EMULATOR_HOST` は付けない。
