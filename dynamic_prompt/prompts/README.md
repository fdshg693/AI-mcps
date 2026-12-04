# 設定 YAML の作り方

プロセスが読むのは次の 4 種だけ。それ以外のパスは保存できない。

| ファイル                | 役割                                                    |
| ----------------------- | ------------------------------------------------------- |
| `user_config.yaml`      | 母語と、再出題まで隠す時間。この 1 枚を編集する         |
| `app_config.yaml`       | 取得語数と、クイズサーバーのポート。この 1 枚を編集する |
| `instructions.yaml`     | AI に渡す指示。指示名をこの 1 ファイルに足す            |
| `languages/<code>.yaml` | その言語の表示名と教え方                                |

見本の粒度は `languages/en.yaml` と `languages/fr.yaml`。

手元のファイルを検査するコマンドは、パッケージの `prompts/` だけを見る。`PROMPTS_URI` があっても GCS は見ない。

```bash
uv run --package dynamic_prompt python mcps/dynamic_prompt/server/validate.py
```

管理画面の保存と削除も、同じ条件でサーバが検証する。不合格の文面はストレージに残らない。

## `user_config.yaml`

この 1 枚を編集する。

| キー                       | 制約                                           |
| -------------------------- | ---------------------------------------------- |
| `native_language`          | 文字列。ユーザーの母語                         |
| `memory_test_period_hours` | 0 以上の整数。間違えた単語を再出題まで隠す時間 |

両方必須。未知のキーは拒否される。整数の欄に `true` や `false` は書けない。

## `app_config.yaml`

この 1 枚を編集する。

| キー                         | 制約                               |
| ---------------------------- | ---------------------------------- |
| `vocab_get_limit`            | 1 以上の整数。一度に取得する単語数 |
| `quiz_server_port`           | 1 以上 65535 以下の整数            |
| `quiz_server_port_pool_size` | 1 以上の整数                       |

3 つとも必須。未知のキーは拒否される。整数の欄に `true` や `false` は書けない。

## `languages/<code>.yaml`

ファイル名は `languages/<code>.yaml`。`code` はそのファイル名（拡張子なし）と一致させる。

| キー             | 制約                               |
| ---------------- | ---------------------------------- |
| `code`           | 文字列。ファイル名と一致           |
| `label`          | 文字列。表示名                     |
| `user_level`     | 文字列                             |
| `teaching_guide` | 文字列                             |
| `aliases`        | 任意。文字列の配列。言語名の別表記 |

`code`、`label`、`user_level`、`teaching_guide` は必須。欠けた項目は、他の言語ファイルからも `_default.yaml` からも埋まらない。各ファイルが自分の項目を持つ。未知のキーは拒否される。`code` の重複も拒否される。

### `_default.yaml`

未登録の言語コードが選ばれたとき、`determine_language` はこのファイルの `user_level` と `teaching_guide` を使う。登録済みの言語ファイルの欠けた項目を埋めるファイルではない。削除できない。

### 言語ファイルを足す

1. `languages/<code>.yaml` を作る。管理画面では言語コードを開く。未作成なら、必須キーが入った短い初期文面が出る。`code` は開いたファイル名と一致している。
2. `label`、`user_level`、`teaching_guide` を書く。`aliases` は任意。
3. 保存する。手元だけを直したときは、上の `validate.py` を走らせる。

## `instructions.yaml`

指示名をキーにした 1 枚のマップ。指示名は追加・削除できる。拒否される未知キーは、各指示の中のフィールドである。

各指示に次の 4 つが必要。

| フィールド          | 制約                                                                      |
| ------------------- | ------------------------------------------------------------------------- |
| `description`       | 文字列                                                                    |
| `template`          | 文字列。`{変数名}` がプレースホルダ                                       |
| `requires_language` | `true` または `false`。`1` や `0` は不可                                  |
| `variables`         | マッピング。グループは `user_config` と `language` だけ。値は文字列の配列 |

宣言した変数はテンプレートで使い、テンプレートが使った変数は宣言する。過不足は拒否される。

`user_config` で使える名前:

- `native_language`
- `memory_test_period_hours`
- `available_learning_languages`（YAML の項目ではない。登録済み言語のコードを並べた値）

`language` で使える名前:

- `label`
- `user_level`
- `teaching_guide`

リテラルの `{` と `}` は `{{` と `}}` と書く。`{{native_language}}` は置換ではなく、出力が `{native_language}` になる。この形は使用変数に数えない。変数として宣言したままテンプレートに `{{native_language}}` だけを書くと、宣言した変数が未使用として拒否される。

### 指示を足す

1. `instructions.yaml` に新しい指示名のエントリを足す。
2. 上の 4 フィールドを書く。
3. テンプレートの `{name}` と `variables` を一致させる。
4. 保存する。手元だけを直したときは `validate.py` を走らせる。

## 削除してよいファイル

削除できるのは `languages/_default.yaml` 以外の言語ファイル。

削除できないもの:

- `user_config.yaml`
- `app_config.yaml`
- `instructions.yaml`
- `languages/_default.yaml`

画面で言語ファイルを消しても、手元の `prompts/` に同じ相対パスが残っていれば、次の upload で戻る。

## 保存時に拒否されるもの

- YAML として読めない、マッピングでない、キーが文字列でない
- 必須キーの欠落、未知のキー（指示名そのものは閉じていない）
- 型の不一致。整数欄の bool、`requires_language` の bool 以外
- 整数の範囲外
- `code` がファイル名と違う、`code` の重複
- テンプレートの未宣言変数、宣言したが未使用の変数、使えない変数グループ、不正な波括弧
- 読み込まれる 4 種以外のパス
- 上の保護ファイルの削除
- 兄弟ファイルがすでに不合格のとき、他のファイルの保存（理由に原因のファイル名が入る）

## バケットと手元

管理画面が書くのは、起動中のバケットだけである。`task cloud:prompts:upload` の `gsutil rsync -r -d` は外さない。手元の `prompts/` に無いオブジェクトは、次の upload で消える。

画面で足した言語ファイルを残すには、同じ相対パスを手元の `prompts/` に置いてから upload する。
