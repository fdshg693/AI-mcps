import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { deleteConfigText, saveConfigText, type SaveDeps } from "./save-config";

function harness(
  validate: SaveDeps["validate"],
  reload: SaveDeps["reload"] = async () => true,
) {
  const writes: string[] = [];
  const removes: string[] = [];
  const deps: SaveDeps = {
    write: async (relative) => {
      writes.push(relative);
    },
    remove: async (relative) => {
      removes.push(relative);
    },
    reload,
    validate,
  };
  return { writes, removes, deps };
}

const rejected = {
  ok: false as const,
  status: 400 as const,
  errors: ["languages/en.yaml: code だけでは読めません"],
};
const unreachable = {
  ok: false as const,
  status: 502 as const,
  errors: ["検証サービスに到達できません"],
};

describe("saveConfigText", () => {
  it("does not write or delete when validation returns 400", async () => {
    const { writes, removes, deps } = harness(async () => rejected);
    const result = await saveConfigText(["languages", "en.yaml"], "code: en\n", "a@example.com", deps);
    assert.deepEqual(result, { ok: false, status: 400, errors: rejected.errors });
    assert.deepEqual(writes, []);
    assert.deepEqual(removes, []);
  });

  it("does not write or delete when validation is unreachable", async () => {
    const { writes, removes, deps } = harness(async () => unreachable);
    const result = await saveConfigText(["user_config.yaml"], "native_language: ja\n", "a@example.com", deps);
    assert.equal(result.ok, false);
    assert.deepEqual(writes, []);
    assert.deepEqual(removes, []);
  });

  it("does not validate or write when content is missing", async () => {
    let validations = 0;
    const { writes, removes, deps } = harness(async () => {
      validations += 1;
      return { ok: true };
    });
    const result = await saveConfigText(["user_config.yaml"], undefined, "a@example.com", deps);
    assert.deepEqual(result, { ok: false, status: 400, error: "content required" });
    assert.equal(validations, 0);
    assert.deepEqual(writes, []);
    assert.deepEqual(removes, []);
  });

  it("does not write a rejected path", async () => {
    let validations = 0;
    const { writes, removes, deps } = harness(async () => {
      validations += 1;
      return { ok: true };
    });
    const result = await saveConfigText(["..", "user_config.yaml"], "a: 1\n", "a@example.com", deps);
    assert.deepEqual(result, { ok: false, status: 400, error: "invalid path" });
    assert.equal(validations, 0);
    assert.deepEqual(writes, []);
    assert.deepEqual(removes, []);
  });

  it("writes only after validation returns 200, and keeps the save successful when reload fails", async () => {
    const order: string[] = [];
    const { writes, removes, deps } = harness(
      async (request) => {
        order.push("validate");
        assert.deepEqual(request, { path: "languages/en.yaml", content: "code: en\nname: English\n" });
        return { ok: true };
      },
      async () => {
        order.push("reload");
        return false;
      },
    );
    deps.write = async (relative) => {
      order.push("write");
      writes.push(relative);
    };
    const result = await saveConfigText(["languages", "en.yaml"], "code: en\nname: English\n", "a@example.com", deps);
    assert.deepEqual(order, ["validate", "write", "reload"]);
    assert.deepEqual(writes, ["languages/en.yaml"]);
    assert.deepEqual(removes, []);
    assert.deepEqual(result, { ok: true, reloadOk: false });
  });
});

describe("deleteConfigText", () => {
  it("does not delete protected files even when validation would pass", async () => {
    const protectedPaths = [
      ["user_config.yaml"],
      ["app_config.yaml"],
      ["instructions.yaml"],
      ["languages", "_default.yaml"],
    ];
    let validations = 0;
    const { writes, removes, deps } = harness(async () => {
      validations += 1;
      return { ok: true };
    });
    for (const segments of protectedPaths) {
      const result = await deleteConfigText(segments, "a@example.com", deps);
      assert.equal(result.ok, false);
      assert.ok(!result.ok && "errors" in result);
      if (!result.ok && "errors" in result) {
        assert.equal(result.status, 400);
        assert.match(result.errors[0], /削除できません$/);
      }
    }
    assert.equal(validations, 0);
    assert.deepEqual(writes, []);
    assert.deepEqual(removes, []);
  });

  it("does not delete when validation returns 400 or is unreachable", async () => {
    for (const verdict of [rejected, unreachable]) {
      const { writes, removes, deps } = harness(async () => verdict);
      const result = await deleteConfigText(["languages", "en.yaml"], "a@example.com", deps);
      assert.equal(result.ok, false);
      assert.deepEqual(writes, []);
      assert.deepEqual(removes, []);
    }
  });

  it("deletes only after validation returns 200, then reloads", async () => {
    const order: string[] = [];
    const { removes, deps } = harness(
      async (request) => {
        order.push("validate");
        assert.deepEqual(request, { path: "languages/en.yaml", delete: true });
        return { ok: true };
      },
      async () => {
        order.push("reload");
        return true;
      },
    );
    deps.remove = async (relative) => {
      order.push("remove");
      removes.push(relative);
    };
    const result = await deleteConfigText(["languages", "en.yaml"], "a@example.com", deps);
    assert.deepEqual(order, ["validate", "remove", "reload"]);
    assert.deepEqual(removes, ["languages/en.yaml"]);
    assert.deepEqual(result, { ok: true, reloadOk: true });
  });
});
