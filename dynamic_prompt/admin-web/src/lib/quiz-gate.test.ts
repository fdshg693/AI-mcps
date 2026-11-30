import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { proxyQuizGate } from "./quiz-gate";

const env = {
  MCP_SERVICE_URL: "http://127.0.0.1:8080/",
  MCP_ADMIN_TOKEN: "token-value",
};

describe("proxyQuizGate", () => {
  it("calls the admin API with the bearer and does not return the token", async () => {
    const calls: { url: string; init: RequestInit | undefined }[] = [];
    const result = await proxyQuizGate("password", {
      email: "a@example.com",
      body: { password: "secret-value" },
      env,
      fetchImpl: async (url, init) => {
        calls.push({ url, init });
        return new Response(
          JSON.stringify({
            state: "active",
            generation: 1,
            updated_at: "2024-06-01 00:00:00",
            failure_count: 0,
            locked_until: null,
          }),
          { status: 200 },
        );
      },
    });

    assert.equal(calls.length, 1);
    assert.equal(calls[0]?.url, "http://127.0.0.1:8080/admin/api/quiz-gate/password");
    const headers = calls[0]?.init?.headers as Record<string, string>;
    assert.equal(headers.Authorization, "Bearer token-value");
    assert.equal(headers["X-User-Email"], "a@example.com");
    assert.equal(calls[0]?.init?.body, JSON.stringify({ password: "secret-value" }));
    assert.equal(JSON.stringify(result).includes("token-value"), false);
    assert.equal(JSON.stringify(result).includes("secret-value"), false);
    assert.equal(result.status, 200);
  });

  it("passes admin error statuses through without the response text when it is not json", async () => {
    const denied = await proxyQuizGate("state", {
      email: "a@example.com",
      env,
      fetchImpl: async () => new Response(JSON.stringify({ error: "unauthorized" }), { status: 401 }),
    });
    assert.deepEqual(denied, { status: 401, body: { error: "unauthorized" } });

    const junk = await proxyQuizGate("link", {
      email: "a@example.com",
      body: { slug: "slug-new" },
      env,
      fetchImpl: async () => new Response("<html>secret-value</html>", { status: 500 }),
    });
    assert.deepEqual(junk, { status: 502, body: { error: "bad_gateway" } });
    assert.equal(JSON.stringify(junk).includes("secret-value"), false);
  });

  it("reports an unreachable admin API", async () => {
    const result = await proxyQuizGate("revoke", {
      email: "a@example.com",
      env,
      fetchImpl: async () => {
        throw new Error("connect ECONNREFUSED");
      },
    });
    assert.deepEqual(result, { status: 502, body: { error: "mcp_unreachable" } });
    assert.equal(JSON.stringify(result).includes("ECONNREFUSED"), false);
  });
});
