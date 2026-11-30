# memo の構成

サービスがどう分かれて、どこでつながっているかの概要。起動手順は [README.md](./README.md)、ツールの引数は [TOOLS.md](./TOOLS.md)。

メモ・カテゴリ・ユーザーの決まりは、MCP と管理画面で同じものを使う。入口が違うだけで、保存先は一つの SQLite。

## 全体

動いているのは次の三つ。MCP サーバーと管理画面は別プロセスで、同時に動かしてよい。意味検索のときだけ MCP サーバーが OpenAI を呼ぶ。管理画面は外に出ない。

```mermaid
flowchart LR
  MCPClient["MCP クライアント\nClaude Desktop / VS Code など"]
  Browser["ブラウザ"]

  MCP["memo\nMCP サーバー"]
  Admin["memo-admin\n管理画面"]
  Migrate["memo-migrate\nスキーマ移行だけ"]

  DB[("memo.db")]
  OpenAI["OpenAI\n埋め込み"]

  MCPClient -->|"stdio または HTTP /mcp"| MCP
  Browser -->|"127.0.0.1:8090"| Admin
  MCP --> DB
  Admin --> DB
  Migrate --> DB
  MCP -->|"意味検索のときだけ"| OpenAI
```

`memo` と `memo-admin` は起動のたびに、スキーマ作成・未適用の移行・初期データ（管理者 `admin` と各ユーザーの `OTHERS`）まで同じ手順で揃える。サーバーを立ち上げずにそれだけ行いたいときは `memo-migrate`。

## MCP サーバー

クライアントから見ると一つのサーバー。中では「誰として接続しているか」を決めてから、その人の範囲だけでツールが動く。

```mermaid
flowchart TB
  Client["MCP クライアント"]

  subgraph Server["memo（1プロセス）"]
    Entry["受け口\nstdio または HTTP /mcp"]
    Who["接続ユーザーの識別"]
    Gate["台帳にいるか"]
    MemoTools["メモ\n作成・取得・一覧・検索・更新・削除"]
    CatTools["カテゴリ\n追加と一覧だけ"]
    Switch["ユーザー切替\nswitch_user"]
    AdminTools["ユーザー管理\n普段は見えない"]
    Audit["監査ログ\nstderr"]
  end

  DB[("memo.db")]
  OpenAI["OpenAI"]

  Client --> Entry --> Who --> Gate
  Gate --> MemoTools
  Gate --> CatTools
  Gate --> Switch
  Switch -->|"管理者なら、この接続だけ見える"| AdminTools
  MemoTools --> DB
  CatTools --> DB
  AdminTools --> DB
  Switch --> DB
  MemoTools -->|"意味検索だけ"| OpenAI
  Entry -.-> Audit
```

未登録、またはユーザーが分からない接続は、すべてのツールが拒否される。メモとカテゴリは常に接続中のユーザー自身のものだけで、管理者でも他人の分は触れない。

ユーザー管理（登録・閲覧・更新・削除の 5 つ）は起動時に隠してある。`switch_user` で管理者（`is_admin`）へ切り替えた接続だけ、その接続に限って現れる。一般ユーザーに戻すと再び隠れる。この自動表示は環境変数で止められる。止めても管理画面からはユーザーを操作できる。

呼び出しは 1 行ずつ監査ログに残る。stdio ではプロトコル本体が stdout を使うので、ログは stderr。

### 誰として接続しているか

```mermaid
flowchart TD
  Start["接続"] --> Kind{"受け口"}
  Kind -->|"stdio"| Stdio["起動時の --user が現在のユーザー\nswitch_user でプロセス内の現在ユーザーを書き換える"]
  Kind -->|"HTTP + client_id"| HttpId["client_id ごとに現在のユーザーを記憶する\n接続を張り替えても維持される\nサーバー再起動で ?user= に戻る"]
  Kind -->|"HTTP で client_id なし"| HttpUser["毎回 ?user= が現在のユーザー\nswitch_user の結果は残せない"]
```

記憶はプロセスのメモリ上だけ。DB には「いま誰で接続しているか」は残さない。

## 管理画面

MCP を経由しない、別プロセスのローカル画面。認証はなく、開いたユーザーの行だけを読み書きする。

```mermaid
flowchart TB
  Browser["ブラウザ"]

  subgraph Admin["memo-admin"]
    Users["ユーザー台帳\n追加・表示名・備考・管理者フラグ・削除"]
    Memos["そのユーザーのメモ\n一覧・作成・編集・削除"]
    Cats["そのユーザーのカテゴリ\n追加・改名・削除"]
  end

  DB[("memo.db")]

  Browser --> Users
  Users -->|"メモを開く"| Memos
  Memos -->|"カテゴリ管理"| Cats
  Users --> DB
  Memos --> DB
  Cats --> DB
```

画面はユーザー一覧が起点。行の「メモ」からその人のメモ一覧へ進み、そこから編集とカテゴリ管理へ進む。操作対象は表示中のユーザーに固定される。

## 入口でできることの違い

決まり（タイトル必須、未登録カテゴリは拒否、最後の管理者は消せない、など）は共通。入口ごとに出せる操作だけが違う。

```mermaid
flowchart LR
  subgraph MCP["MCP"]
    M1["自分のメモ一式\nタイトル検索と意味検索を含む"]
    M2["自分のカテゴリの追加と一覧"]
    M3["接続ユーザーの切り替え"]
    M4["管理者に切り替えた接続だけ\nユーザーの登録と削除"]
  end

  subgraph Web["管理画面"]
    W1["選んだユーザーのメモ一式\n検索はない"]
    W2["そのユーザーのカテゴリの追加・改名・削除"]
    W3["ユーザー台帳そのもの\n管理者フラグもここだけ"]
  end

  DB[("memo.db")]

  M1 --> DB
  M2 --> DB
  M3 --> DB
  M4 --> DB
  W1 --> DB
  W2 --> DB
  W3 --> DB
```

| やりたいこと                     | MCP                        | 管理画面                 |
| -------------------------------- | -------------------------- | ------------------------ |
| メモの作成・閲覧・更新・削除     | 接続中の自分だけ           | 画面で開いたユーザー     |
| タイトルの部分一致検索・意味検索 | 自分のメモだけ             | なし                     |
| カテゴリの追加・一覧             | できる                     | できる                   |
| カテゴリの改名・削除             | できない                   | できる。メモ側も追従する |
| ユーザーの登録・削除             | 管理者に切り替えた接続だけ | いつでも                 |
| 管理者フラグの付与・剥奪         | できない                   | ここだけ                 |

## データの持ち主

ユーザーがメモとカテゴリを所有する。カテゴリはユーザーごとに別物で、メモは自分が登録済みのカテゴリにだけ紐づく。

```mermaid
erDiagram
  USER ||--|{ CATEGORY : "所有する"
  USER ||--o{ MEMO : "所有する"
  CATEGORY ||--o{ MEMO : "分類する"
  MEMO ||--o| EMBEDDING : "概要の埋め込みを持つ"
```

- 新しいユーザーは `OTHERS` だけを持つ。メモのカテゴリを空にすると `OTHERS` になる。`OTHERS` は改名・削除できない。
- カテゴリを改名すると、そのカテゴリのメモも追いかけて名前が変わる。削除すると、紐づいていたメモは `OTHERS` に移る。
- ユーザーを消すと、その人のカテゴリ・メモ・埋め込みも一緒に消える。最後の 1 人の管理者は削除も降格もできない。
- 埋め込みは意味検索のためのキャッシュ。メモを消すと一緒に消える。

## 意味検索

タイトル検索は DB の部分一致だけで完結する。意味検索だけが概要の近さで並べ、そのときだけ OpenAI を使う。

```mermaid
flowchart LR
  Query["検索文"] --> Embed["検索文をベクトルにする"]
  Embed --> OpenAI["OpenAI"]
  OpenAI --> Rank["自分のメモの概要と比べて近い順"]
  Cache[("埋め込みキャッシュ\nmemo.db")] --> Rank
  Rank -->|"未計算の概要だけ追加で埋め込む"| OpenAI
  Rank --> Hits["近いメモ"]
```

API キーが無くても他の操作は動き、意味検索だけが失敗する。比べる相手は接続ユーザー自身のメモに限られる。
