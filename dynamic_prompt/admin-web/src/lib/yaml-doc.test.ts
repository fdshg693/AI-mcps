import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { YamlDocError, assertYamlMapping } from "./yaml-doc";

describe("assertYamlMapping", () => {
  it("accepts a mapping", () => {
    assert.doesNotThrow(() => assertYamlMapping("native_language: ja\n"));
  });

  it("rejects empty, invalid, scalar, and sequence documents", () => {
    for (const text of ["", "   ", ":\n  -", "just a string", "- 1\n", "[]"]) {
      assert.throws(() => assertYamlMapping(text), YamlDocError);
    }
  });
});
