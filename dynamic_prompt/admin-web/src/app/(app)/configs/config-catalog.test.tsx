import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import { ConfigCatalog } from "./config-catalog";
import { ConfigFacts } from "./config-facts";

const paths = [
  "user_config.yaml",
  "app_config.yaml",
  "instructions.yaml",
  "languages/_default.yaml",
  "languages/en.yaml",
];

describe("ConfigCatalog", () => {
  it("shows each file's meaning, required keys, delete rule, and how to add a language", () => {
    const html = renderToStaticMarkup(
      <ConfigCatalog paths={paths} codeError={false} listError={null} openLanguage={() => undefined} />,
    );

    assert.match(html, /href="\/configs\/user_config.yaml"/);
    assert.match(html, /この 1 枚を編集する/);
    assert.match(html, /native_language/);
    assert.match(html, /memory_test_period_hours/);
    assert.match(html, /vocab_get_limit/);
    assert.match(html, /各指示の必須/);
    assert.match(html, /未登録の言語コード/);
    assert.match(html, /欠けた項目は埋めない/);
    assert.match(html, /削除できます/);
    assert.match(html, /言語ファイルを足す/);
    assert.match(html, /初期文面/);
    assert.match(html, /task cloud:prompts:upload/);
    assert.match(html, /prompts\/README.md/);
    assert.match(html, /name="code"/);
    assert.match(html, /placeholder="de"/);
    assert.doesNotMatch(html, /\{\{native_language\}\}/);
  });

  it("rejects a bad language code with the existing message", () => {
    const html = renderToStaticMarkup(
      <ConfigCatalog paths={paths} codeError listError="言語ファイルを一覧できません" openLanguage={() => undefined} />,
    );
    assert.match(html, /言語コードの形式が違います/);
    assert.match(html, /言語ファイルを一覧できません/);
  });
});

describe("ConfigFacts", () => {
  it("puts the brace rule on the instruction editor and keeps _default undeletable", () => {
    const editor = renderToStaticMarkup(<ConfigFacts path="instructions.yaml" where="editor" />);
    assert.match(editor, /\{\{native_language\}\}/);
    assert.match(editor, /出力が \{native_language\} になる/);

    const fallback = renderToStaticMarkup(<ConfigFacts path="languages/_default.yaml" where="editor" />);
    assert.match(fallback, /削除できません/);
    assert.doesNotMatch(fallback, /削除できます/);

    const language = renderToStaticMarkup(<ConfigFacts path="languages/de.yaml" where="editor" />);
    assert.match(language, /削除できます/);
    assert.match(language, /code はファイル名/);
  });
});
