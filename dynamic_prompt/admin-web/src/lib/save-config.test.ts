import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { saveConfigText } from "./save-config";

describe("saveConfigText", () => {
  it("does not write invalid yaml and returns 400", async () => {
    let writes = 0;
    const result = await saveConfigText(["user_config.yaml"], ":\n  -", "a@example.com", {
      write: async () => {
        writes += 1;
      },
      reload: async () => true,
    });
    assert.deepEqual(result, { ok: false, status: 400, error: "invalid yaml" });
    assert.equal(writes, 0);
  });

  it("does not write a rejected path", async () => {
    let writes = 0;
    const result = await saveConfigText(["..", "user_config.yaml"], "a: 1\n", "a@example.com", {
      write: async () => {
        writes += 1;
      },
      reload: async () => true,
    });
    assert.deepEqual(result, { ok: false, status: 400, error: "invalid path" });
    assert.equal(writes, 0);
  });

  it("keeps the save successful when reload fails", async () => {
    const written: string[] = [];
    const result = await saveConfigText(["languages", "en.yaml"], "code: en\n", "a@example.com", {
      write: async (relative) => {
        written.push(relative);
      },
      reload: async () => false,
    });
    assert.deepEqual(written, ["languages/en.yaml"]);
    assert.deepEqual(result, { ok: true, reloadOk: false });
  });
});
