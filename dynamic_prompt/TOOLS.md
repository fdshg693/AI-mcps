# MCP ツール一覧

dynamic_prompt が公開している 14 個の MCP ツールと、それらの呼び出し順・依存関係をまとめる。引数の細かい仕様は変わりやすいので、ここではツールの**役割**と**他ツールとの関係**だけを扱う。実際のシグネチャは [tools/](server/src/dynamic_prompt/tools/) 各モジュールの docstring を参照すること。

## カテゴリ別早見表

| カテゴリ         | ツール                                                                             |
| ---------------- | ---------------------------------------------------------------------------------- |
| セッション初期化 | `determine_language`, `get_instruction`                                            |
| 語彙管理         | `get_words`, `save_words`, `answer_words`                                          |
| 選択式クイズ     | `send_quiz`, `get_quiz_results`                                                    |
| 自由回答クイズ   | `send_free_quiz`, `get_unscored_quizzes`, `score_free_answers`, `get_quiz_results` |
| 話題管理         | `get_past_topics`, `save_story_topic`                                              |

## 全体の依存関係

```
                     ┌────────────────────────┐
                     │  get_instruction(init) │  ← どの言語を学ぶか AI に判断させる
                     └───────────┬────────────┘
                                 │
                     ┌───────────▼────────────┐
                     │   determine_language   │  ← 対象言語のコードを得る
                     └───────────┬────────────┘
                                 │ (これ以降は language 引数でコードを渡す)
          ┌──────────────────────┼──────────────────────┐
          │                      │                      │
  ┌───────▼──────┐      ┌────────▼────────┐    ┌────────▼────────┐
  │  語彙ループ   │      │   クイズループ    │    │   話題ループ     │
  └──────────────┘      └─────────────────┘    └─────────────────┘
```

サーバーは学習言語を覚えない。語彙・クイズ・話題系のツールは `language` が必須の引数で、`determine_language` が返したコードを毎回渡す。セッション ID を取るツール（`score_free_answers`、`reissue_quiz_link`）には要らない。

## 複数の学習者（クラウドの HTTP）

- Google ログインのある MCP では、語彙・クイズ・話題のツールは呼び出し元のメールの行だけを読み書きする。他人の単語・クイズ・話題は取得にも更新にも出てこない。
- セッション ID を取るツール（`score_free_answers`、`reissue_quiz_link`）に他人のセッション ID を渡すと、存在しないときと同じ「No quiz session」が返る。
- 学習言語は呼び出しごとの引数なので、別の学習者や、同じ人の別の会話とは混ざらない。
- 設定 YAML と `vocab_get_limit` などは全員で共有する。
- stdio と、Google ログインの無い HTTP にはメールが無い。絞りは掛からず、一人用のまま。

---

## セッション初期化

### `get_instruction(name, language)`

YAML テンプレート ([instructions.yaml](prompts/instructions.yaml)) で定義された指示文を取得して AI に渡す。`init` / `general` などの instruction 名を引数に取る。

- **役割**: AI に「今このセッションで何をすべきか」をユーザー設定 (母語など) や言語プロファイル (教え方ガイドなど) と一緒に渡す。
- **依存**: `requires_language: true` の指示 (`init` 以外) には `language` が要る。無いと、渡し方を案内する文が返る。
- **典型呼び出し順**: 会話冒頭で `get_instruction("init")` → AI が言語を判定して `determine_language` → 必要に応じて `get_instruction("general", language="fr")` などをその都度取得。

### `determine_language(language)`

学習対象言語を調べて、以降のツールに渡すコードを返す。言語コード (`en`)・正式名 (`English`)・別名 (`英語`) のいずれでも受け付ける。

- **役割**: 言語名をコードにそろえる。何も保存しない（理由は [ARCHITECTURE.md](docs/ARCHITECTURE.md)）。他のツールの `language` も名前や別名を受け付けるが、未登録の言語は渡した文字列がそのままコードになるので、返ってきたものを使う。
- **依存**: なし (最初に呼ぶべきツール)。
- **未登録言語**: `languages/` に YAML がない言語を渡すと `_default.yaml` のプロファイルにフォールバックする (動作はするが教え方ガイドは汎用)。

---

## 語彙管理

```
        save_words ──┐
                     ▼
                  unknown_words DB
                  (状態: new / needs practice / review)
                     ▲
        get_words ───┤      ← 復習対象の単語を取り出す
                     │
        answer_words ┘      ← 正誤を反映して状態遷移
```

### `save_words(language, words, context)`

会話で出てきた未知語を DB に登録する。既存単語は重複登録されず context だけ上書きされ、状態 (`status`) は維持される。

- **役割**: 語彙ループの入口。
- **典型シーン**: AI がユーザーの発言/物語で「ユーザーが知らなさそうな単語」を検出したとき。

### `get_words(language)`

復習対象の単語をランダムに取得する。返却件数は [app_config.yaml](prompts/app_config.yaml) の `vocab_get_limit`。

- **役割**: クイズ・復習のネタを AI に供給する。
- **絞り込みルール**: `new` と `needs practice` は常に対象。`review` は `reviewed_at` から `memory_test_period_hours` ([user_config.yaml](prompts/user_config.yaml)) 経過した単語のみ対象 (= 一度正解した単語は時間を置いて再出題)。
- **連携先**: ここで得た単語を AI が `send_quiz` / `send_free_quiz` のネタにする。

### `answer_words(language, correct, incorrect)`

クイズや会話の中で確認した単語の正誤を DB に反映する。状態遷移はツール内で自動。

- **役割**: 語彙ループの出口。忘却曲線を回す心臓部。
- **状態遷移**: `new` で正解 → 削除 / `new` で誤答 → `needs practice` / `needs practice` で正解 → `review` (隠す) / `review` で正解 → 削除。詳細は [docs/SCHEMA.md の Word status levels](docs/SCHEMA.md#word-status-levels)。
- **連携元**: 選択式クイズの結果 (`get_quiz_results`) や、AI とのフリーチャット中の口頭確認から呼ばれることを想定。

---

## 選択式クイズ (Multiple Choice)

```
  send_quiz ──> [DB + SSE で送出] ──> ブラウザで回答 ──> [Web server が即時採点]
                                                              │
                                              get_quiz_results ◀ (AI が結果を確認)
                                                              │
                                                      answer_words へ連携
```

### `send_quiz(language, title, questions)`

選択式クイズをブラウザに送信する。選択肢の順序はツール内でシャッフルされ、AI 側は「正解を先頭に置く」だけでよい。

- **役割**: 選択式クイズの出口。DB 保存と SSE プッシュを同時に行う。
- **戻り値**: その 1 件を開くフル URL（`/q/{スラッグ}`）。HTTP モードは `SERVICE_URL`、stdio は起動中ポートの `http://127.0.0.1:{port}`。セッション ID も残る。パスワードや正答は含まない。HTTP かつ Firestore で、呼び出し元にパスワードが設定済みのときだけ、URL に短命の一時キー（`?k=`）が付く。呼び出し元にパスワードが無いときは保存だけして、「このアカウントにパスワードが無いので、管理者が設定するまで開かない」という一文を足す。stdio にはキーは付かない。
- **採点**: ブラウザで回答送信した瞬間に Web サーバーが正誤判定して DB に書き込む (AI の介在不要)。
- **次に呼ぶべきツール**: ユーザーが回答した後 `get_quiz_results`。

### `get_quiz_results(language, limit)`

直近の採点済みクイズの結果を取得する。選択式・自由回答どちらも返ってくる (自由回答は AI が採点したものに限る)。

- **役割**: AI が「ユーザーが何を間違えたか」を把握するための窓口。
- **連携先**: ここで得た正誤情報を `answer_words` に流して語彙ループの状態遷移につなげる。

---

## 自由回答クイズ (Free Answer)

選択式と違い、AI 自身が後から採点する 2 段階フロー。

```
  send_free_quiz ─> [DB + SSE で送出] ─> ブラウザでテキスト回答 ─> [DB に未採点で保存]
                                                                          │
                                                  get_unscored_quizzes ◀──┘
                                                          │
                                              (AI が model_answer と比較して採点)
                                                          │
                                                  score_free_answers
                                                          │
                                                  get_quiz_results
                                                          │
                                                  answer_words へ連携
```

### `send_free_quiz(language, title, questions)`

自由回答クイズをブラウザに送信する。各問は `model_answer` (模範解答) をセットで持ち、後の採点時に AI が参照する。

- **役割**: 自由回答ループの入口。
- **戻り値**: 選択式と同じく、その 1 件のフル URL（`/q/{スラッグ}`）。呼び出し元がゲート中なら一時キーが付き、パスワードが無ければ開かない旨の一文が付く。模範解答はツール戻り値にもブラウザへの配信にも含めない。採点時は `get_unscored_quizzes` が模範解答を返す。

### `reissue_quiz_link(session_id)`

期限が切れたリンクを、同じセッションに新しい一時キーを足して開き直す。問題は複製しない。

- **役割**: 会話の側からリンクを再発行する。パスワードの設定や失効は管理 API の仕事で、このツールはパスワードを返さない。
- **戻り値**: ゲート中は `?k=` 付きの新しい URL。ゲートが無いとき（stdio、SQLite）はキー無しのスラッグ URL。呼び出し元にパスワードが無い（未設定または失効）ときは URL を返さない。他人のセッション ID は「No quiz session」。古いキーは期限か個別失効まで残ってよい。
- **重要**: 送信した直後は採点されない。**必ず後で** `get_unscored_quizzes` → `score_free_answers` を呼ぶこと (ツールの返却メッセージにも次手順が書かれている)。

### `get_unscored_quizzes(language, limit)`

ユーザーが提出済みで AI 採点がまだのセッションを返す。

- **役割**: AI が「自分が採点すべき宿題」を引き取るための窓口。
- **返却内容**: 問題文 + 模範解答 + ユーザーの回答テキスト。これらを AI が比較して採点を判断する。

### `score_free_answers(session_id, scores)`

AI が下した正誤判定を DB に書き込む。

- **役割**: 自由回答ループの締め。書き込み後は `get_quiz_results` で結果が見えるようになり、選択式と同じ流れで `answer_words` に繋げられる。

---

## 話題管理 (Story Topics)

AI が物語生成タスク (instructions.yaml の story 系指示) で同じ話題を繰り返さないようにするための補助ツール。AI 自身がこの 2 つを「前後でペアで呼ぶ」運用。

```
  get_past_topics  ──>  (AI が新しい話題を選ぶ)  ──>  物語生成  ──>  save_story_topic
```

### `get_past_topics(language, limit)`

過去に使った話題を新しい順に取得する。

- **役割**: 物語生成**前**に呼んで、話題の重複を AI に避けさせる。

### `save_story_topic(language, topic, summary)`

今回採用した話題を記録する。

- **役割**: 物語生成**後**に呼ぶ。次回以降の `get_past_topics` で表示される。

---

## 設定の再読み込み

### `reload_config()`

外部 YAML を TTL を待たずに読み直す。設定のキャッシュは全学習者で共有なので、Google ログインのある MCP では `ADMIN_EMAIL` と一致する呼び出し元だけが成功する。それ以外は「restricted to the administrator」と返し、読み直さない（`ADMIN_EMAIL` が空なら誰も成功しない）。ツール一覧には全員に出る。stdio と Google ログインの無い HTTP は今までどおり実行できる。

---

## 典型的なフルセッション

語彙学習を一通り回すときの呼び出し順の例（3 以降の `language="fr"` は省略。`score_free_answers` 以外のすべてに渡す）:

```
1. get_instruction("init")              ← 会話冒頭で AI が初期指示を取得
2. determine_language("French")         ← 学習言語のコード (fr) を得る
3. get_instruction("general")           ← (必要なら) 一般的な進行指示を取得
   ─── ここから自由会話・物語生成など ───
4. save_words("pomme, lire", ...)       ← 出てきた未知語を保存
5. get_past_topics(20)                  ← (物語を作るなら) 過去話題を取得
6. (AI が物語を生成)
7. save_story_topic("weekend picnic")   ← 話題を記録
8. get_words()                          ← 復習対象の単語を取得
9. send_quiz(...) または send_free_quiz(...)
   ─── ユーザーがブラウザで回答 ───
10. (自由回答の場合) get_unscored_quizzes → score_free_answers
11. get_quiz_results(5)                 ← 結果を AI が確認
12. answer_words(correct=..., incorrect=...)  ← 状態遷移を反映
```

この一連の流れはツールが直接強制しているわけではなく、`get_instruction` で返される指示文 ([instructions.yaml](prompts/instructions.yaml)) が AI に守らせる前提になっている。
