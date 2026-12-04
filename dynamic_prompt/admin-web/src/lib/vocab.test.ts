import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { deleteVocab, listVocab, updateVocab } from "./vocab";

const env = {
  MCP_SERVICE_URL: "http://127.0.0.1:8080/",
  MCP_ADMIN_TOKEN: "token-value",
};

describe("listVocab", () => {
  it("maps admin columns, treats an unknown status as other, and does not return the token", async () => {
    const calls: { url: string; init: RequestInit | undefined }[] = [];
    const rows = await listVocab(
      "a@example.com",
      { lang: "EN", status: "wrong" },
      {
        env,
        fetchImpl: async (url, init) => {
          calls.push({ url, init });
          return new Response(
            JSON.stringify([
              {
                id: "word-1",
                lang: "en",
                word: "cat",
                context: "a cat",
                status: "legacy",
                reviewed_at: "2024-01-01 00:00:00",
                created_at: "2024-01-02 00:00:00",
                owner: "b@example.com",
                password: "secret-value",
                password_hash: "scrypt$secret",
              },
            ]),
            { status: 200 },
          );
        },
      },
    );

    assert.equal(calls.length, 1);
    assert.equal(calls[0]?.url, "http://127.0.0.1:8080/admin/api/vocab?lang=EN&status=wrong");
    const headers = calls[0]?.init?.headers as Record<string, string>;
    assert.equal(headers.Authorization, "Bearer token-value");
    assert.equal(headers["X-User-Email"], "a@example.com");
    assert.equal(calls[0]?.init?.method, "GET");
    const encoded = JSON.stringify(rows);
    assert.equal(encoded.includes("token-value"), false);
    assert.equal(encoded.includes("secret-value"), false);
    assert.equal(encoded.includes("scrypt$secret"), false);
    assert.equal(encoded.includes("password_hash"), false);
    assert.deepEqual(rows, [
      {
        id: "word-1",
        lang: "en",
        word: "cat",
        context: "a cat",
        status: "other",
        reviewedAt: "2024-01-01 00:00:00",
        createdAt: "2024-01-02 00:00:00",
        owner: "b@example.com",
      },
    ]);
  });

  it("does not return a non-json body", async () => {
    await assert.rejects(
      () =>
        listVocab("a@example.com", undefined, {
          env,
          fetchImpl: async () => new Response("<html>secret-value</html>", { status: 500 }),
        }),
      (err: unknown) => {
        assert.ok(err instanceof Error);
        assert.equal(err.message, "bad_gateway");
        assert.equal(err.message.includes("secret-value"), false);
        return true;
      },
    );
  });

  it("reports an unreachable admin API without the transport error", async () => {
    await assert.rejects(
      () =>
        listVocab("a@example.com", undefined, {
          env,
          fetchImpl: async () => {
            throw new Error("connect ECONNREFUSED");
          },
        }),
      (err: unknown) => {
        assert.ok(err instanceof Error);
        assert.equal(err.message, "mcp_unreachable");
        assert.equal(String(err).includes("ECONNREFUSED"), false);
        return true;
      },
    );
  });
});

describe("vocab writes", () => {
  it("patches through the admin API and drops fields the row does not show", async () => {
    const calls: { url: string; init: RequestInit | undefined }[] = [];
    const result = await updateVocab(
      "a@example.com",
      "word-1",
      { status: "wrong", context: "ctx" },
      {
        env,
        fetchImpl: async (url, init) => {
          calls.push({ url, init });
          return new Response(
            JSON.stringify({
              id: "word-1",
              lang: "en",
              word: "cat",
              context: "ctx",
              status: "wrong",
              reviewed_at: null,
              created_at: "2024-01-02 00:00:00",
              owner: "",
              password_hash: "scrypt$secret",
            }),
            { status: 200 },
          );
        },
      },
    );

    assert.equal(calls[0]?.url, "http://127.0.0.1:8080/admin/api/vocab/word-1");
    assert.equal(calls[0]?.init?.method, "PATCH");
    const headers = calls[0]?.init?.headers as Record<string, string>;
    assert.equal(headers.Authorization, "Bearer token-value");
    assert.equal(calls[0]?.init?.body, JSON.stringify({ status: "wrong", context: "ctx" }));
    assert.equal(JSON.stringify(result).includes("token-value"), false);
    assert.equal(JSON.stringify(result).includes("scrypt$secret"), false);
    assert.deepEqual(result, {
      status: 200,
      record: {
        id: "word-1",
        lang: "en",
        word: "cat",
        context: "ctx",
        status: "wrong",
        reviewedAt: null,
        createdAt: "2024-01-02 00:00:00",
        owner: "",
      },
    });
  });

  it("deletes through the admin API and keeps a not-found error code", async () => {
    const calls: { url: string; init: RequestInit | undefined }[] = [];
    const result = await deleteVocab("a@example.com", "missing", {
      env,
      fetchImpl: async (url, init) => {
        calls.push({ url, init });
        return new Response(JSON.stringify({ error: "not_found", password: "secret-value" }), { status: 404 });
      },
    });
    assert.equal(calls[0]?.url, "http://127.0.0.1:8080/admin/api/vocab/missing");
    assert.equal(calls[0]?.init?.method, "DELETE");
    assert.equal(JSON.stringify(result).includes("token-value"), false);
    assert.equal(JSON.stringify(result).includes("secret-value"), false);
    assert.deepEqual(result, { status: 404, error: "not_found" });
  });
});
