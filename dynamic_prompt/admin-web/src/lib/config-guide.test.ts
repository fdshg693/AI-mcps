import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { canDeleteConfig } from "./save-config";
import {
  BUCKET_NOTE,
  LANGUAGE_STEPS,
  configGuide,
  guideLines,
  languageCode,
  languageDraft,
} from "./config-guide";

describe("configGuide", () => {
  it("matches the undeletable set used by save", () => {
    const protectedPaths = [
      "user_config.yaml",
      "app_config.yaml",
      "instructions.yaml",
      "languages/_default.yaml",
    ];
    for (const path of protectedPaths) {
      assert.equal(configGuide(path).deletable, false);
      assert.equal(canDeleteConfig(path), false);
      assert.match(guideLines(path, "list").join("\n"), /削除できません/);
    }
    assert.equal(configGuide("languages/en.yaml").deletable, true);
    assert.match(guideLines("languages/fr.yaml", "list").join("\n"), /削除できます/);
  });

  it("names the keys the validator requires", () => {
    const user = guideLines("user_config.yaml", "list").join("\n");
    assert.match(user, /native_language/);
    assert.match(user, /memory_test_period_hours/);
    assert.match(user, /この 1 枚を編集する/);

    const app = guideLines("app_config.yaml", "editor").join("\n");
    assert.match(app, /vocab_get_limit/);
    assert.match(app, /quiz_server_port/);
    assert.match(app, /quiz_server_port_pool_size/);
    assert.match(app, /true や false は書けません/);

    const instructions = guideLines("instructions.yaml", "editor").join("\n");
    assert.match(instructions, /各指示の必須: description/);
    assert.match(instructions, /template/);
    assert.match(instructions, /requires_language/);
    assert.match(instructions, /variables/);
    assert.match(instructions, /\{\{native_language\}\}/);
    assert.doesNotMatch(guideLines("instructions.yaml", "list").join("\n"), /\{\{native_language\}\}/);

    const language = guideLines("languages/de.yaml", "list").join("\n");
    assert.match(language, /code/);
    assert.match(language, /label/);
    assert.match(language, /user_level/);
    assert.match(language, /teaching_guide/);
    assert.match(language, /aliases/);
    assert.match(language, /_default\.yaml では埋まらない/);

    const fallback = guideLines("languages/_default.yaml", "list").join("\n");
    assert.match(fallback, /未登録の言語コード/);
    assert.match(fallback, /欠けた項目は埋めない/);
  });

  it("builds a short language draft whose code matches the filename", () => {
    assert.equal(languageCode("languages/de.yaml"), "de");
    assert.equal(languageCode("languages/_default.yaml"), "_default");
    assert.equal(languageCode("user_config.yaml"), null);
    assert.equal(
      languageDraft("de"),
      'code: "de"\nlabel: ""\nuser_level: ""\nteaching_guide: ""\n',
    );
    assert.match(languageDraft("true"), /^code: "true"\n/);
    assert.match(LANGUAGE_STEPS.join("\n"), /初期文面/);
    assert.match(BUCKET_NOTE, /task cloud:prompts:upload/);
    assert.match(BUCKET_NOTE, /手元の prompts\//);
  });
});
