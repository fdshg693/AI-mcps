import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { ConfigPathError, resolveConfigPath } from "./config-path";

describe("resolveConfigPath", () => {
  it("allows the root configs and language files", () => {
    assert.equal(resolveConfigPath(["user_config.yaml"]), "user_config.yaml");
    assert.equal(resolveConfigPath(["app_config.yaml"]), "app_config.yaml");
    assert.equal(resolveConfigPath(["instructions.yaml"]), "instructions.yaml");
    assert.equal(resolveConfigPath(["languages", "en.yaml"]), "languages/en.yaml");
    assert.equal(resolveConfigPath(["languages", "_default.yaml"]), "languages/_default.yaml");
  });

  it("rejects traversal and anything outside the allow list", () => {
    const rejected = [
      ["..", "user_config.yaml"],
      ["languages", "..", "user_config.yaml"],
      ["languages", "../user_config.yaml"],
      ["foo.yaml"],
      ["languages", "en.yml"],
      ["languages", "a", "b.yaml"],
      ["languages", ".yaml"],
    ];
    for (const segments of rejected) {
      assert.throws(() => resolveConfigPath(segments), ConfigPathError);
    }
  });
});
