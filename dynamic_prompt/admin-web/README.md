# dynamic_prompt 管理 Web

管理者 1 人（`ADMIN_EMAIL`）だけが入れる管理画面です。学習者は入りません。全学習者（所有者）の全件を扱い、語彙とクイズの一覧には所有者の列があります。ダッシュボード、語彙の編集と削除、クイズの入口、GCS 上の YAML 編集ができます。ダッシュボードの接続先は、管理イメージをビルドしたときの `terraform output`（サービス、MCP、管理画面、コンテナイメージ）です。YAML を保存したあとに、MCP の `POST /admin/api/reload-config` を呼びます。

ローカルでエミュレータのデータを見るには、MCP をそのエミュレータに向ける。管理画面は Firestore を開かない。本番のプロジェクトへは書かないでください。本番の出し方は [docs/INFRA.md](../docs/INFRA.md) の Admin web です。

## 準備

1. `.env.example` を `.env` にコピーする（`.env.local` でもよい。どちらも gitignore）。
2. `NEXTAUTH_SECRET` を 16 文字以上で入れる。
3. Google OAuth クライアントの ID とシークレットを `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` に入れる。今の環境は MCP 本体と同じ Web クライアントを使い、そのクライアントにリダイレクト URI `http://localhost:3000/api/auth/callback/google` を足している。管理 Web 専用に分けてもよい。
4. `ADMIN_EMAIL` に管理者 1 人のメールを入れる。入れるのはこのメールだけ。空のままだと誰も入れない。`ALLOWED_EMAILS`（学習者の一覧）では入れない。
5. `IAP_AUDIENCE` は空のまま。手元には IAP が無いので、Google サインインになる。
6. `MCP_ADMIN_TOKEN` は、これから起動する MCP と同じ値にする。
7. `PROMPTS_BUCKET` は開発用バケットにする。本番バケットは入れない。

OAuth の層の違いは [docs/OAUTH_FLOW.md](../docs/OAUTH_FLOW.md)。本番は IAP が先に管理者以外を止め、アプリは IAP の署名付き JWT のメールを `ADMIN_EMAIL` と照合する。手順は [docs/INFRA.md の IAP for the admin web](../docs/INFRA.md#iap-for-the-admin-web)。

## 起動

Firestore エミュレータ（ポート 8085、プロジェクト `dynamic-prompt-mcp-test`）:

```powershell
cd mcps/dynamic_prompt/infra
docker compose -f firestore-emulator.compose.yml up -d --wait
```

Docker が無いときは、Java 21 を用意して firebase-tools で同じポートを開く。

```powershell
firebase emulators:start --only firestore --project dynamic-prompt-mcp-test
```

ポートを 8085 にするには、作業用ディレクトリの `firebase.json` で `emulators.firestore.port` を `8085` にする。

MCP（アンブレラのルート。管理ルートは `MCP_ADMIN_TOKEN` があるときだけ載る）:

```powershell
$env:TRANSPORT = "http"
$env:PORT = "8080"
$env:DATA_BACKEND = "firestore"
$env:FIRESTORE_EMULATOR_HOST = "127.0.0.1:8085"
$env:GOOGLE_CLOUD_PROJECT = "dynamic-prompt-mcp-test"
$env:MCP_ADMIN_TOKEN = "<.env と同じ値>"
uv run --package dynamic_prompt dynamic_prompt
```

管理 Web:

```powershell
cd mcps/dynamic_prompt/admin-web
pnpm install
pnpm dev
```

ブラウザは `http://localhost:3000`。開発サーバは Firestore を開かない。語彙とクイズ一覧は、MCP が見ているデータを出す。エミュレータに入れた語彙を見るには、上のとおり MCP をそのエミュレータに向ける。

## 設定 YAML

一覧（`/configs`）は、直下の 3 ファイルと `languages/*.yaml` について、意味・必須項目・削除できるかを示す。言語コードを開くと編集画面になる。未作成の言語ファイルには、必須キーが入った初期文面が入る。`code` はファイル名と一致している。

保存と削除の前にサーバが検証する。不合格、または検証に届かないときは GCS に書かないし消さない。削除できるのは `languages/_default.yaml` 以外の言語ファイル。`user_config.yaml`、`app_config.yaml`、`instructions.yaml`、`languages/_default.yaml` は削除できない。

画面が書くのは起動中のバケットだけ。バケットだけに作った言語ファイルは、次の `task cloud:prompts:upload` で消える。残すには同じ相対パスを手元の `prompts/` に置いてから upload する。作り方の全文は [prompts/README.md](../prompts/README.md)。

## 確認

```powershell
pnpm test
```

`ADMIN_EMAIL` のアカウントはダッシュボードへ入れる。それ以外はサインイン後に拒否される。設定 YAML は、一覧で意味・必須項目・削除できる範囲が読める。未作成の言語ファイルを開くと初期文面が入る。検証に不合格の保存と削除は 400 で、GCS には残らない。語彙の状態と文脈の変更、削除は、MCP が見ているバックエンド（上の起動ならエミュレータ）に残る。

本番（パッケージルートで `task cloud:admin:open`）では次を見る。

- 管理者のアカウントで IAP のサインインを通ると、二度目のサインイン無しでダッシュボードが開く
- YAML を保存すると MCP の設定が追従する
- 語彙を 1 件編集できる。所有者の列が出る
- 他の Google アカウントは IAP が拒否する

未認証の疎通だけなら、パッケージルートで `task cloud:admin:check`（ログイン・画面・API のどれも、アプリより前に IAP がサインインを求める）。

## クイズの入口

MCP は上の起動に加え、`QUIZ_COOKIE_SECRET` を入れる（`openssl rand -hex 32`。見本はパッケージの `.env.example`）。管理画面の「クイズ」は `/quizzes`。

HTTP かつ Firestore の MCP では、パスワードはクイズの所有者（学習者のメール）ごと。共有パスワードは無い。パスワードの無い所有者のクイズは開かない（`closed`）。上の手元の起動は Google ログインが無いので、クイズの所有者は空文字になる。

1. 管理者のアカウントで `/quizzes` を開く。資格情報のある所有者と、クイズのある所有者が、所有者ごとのカードで並ぶ。クイズがまだ無い学習者は「所有者を指定して設定」で入れる。「（所有者なし）」のカードは、手元のメール無しの利用者。
2. 所有者にパスワードを設定する。その所有者のスラッグ URL は、その所有者のパスワードと一時キーを要求する。他の所有者のクイズは変わらない。パスワードは保存後に再表示しない。学習者へは画面の外で渡す。
3. 「リンクを発行」は、その行の所有者が有効なときだけ押せる。URL はその場だけ出る。ページを読み直しても、生の一時キーは出ない。
4. 所有者の「失効する」でその所有者の世代が上がり、その所有者の古いクッキーでは問題 JSON が取れなくなる。他の所有者には影響しない。
5. 「リンクを止める」はそのスラッグの一時キーだけを止める。パスワードは変わらない。

管理 API の形は [docs/SCHEMA.md の Quiz gate admin API](../docs/SCHEMA.md#quiz-gate-admin-api)。`GET /admin/api/quiz-gate` は全所有者の配列で、パスワードの設定と失効は本文に `owner` を入れる。

開発サーバは Firestore を開かない。語彙とクイズ一覧は、MCP が見ているデータを出す。本番の Cloud Run と本番の Firestore へ、この開発サーバから直接は書かない。
