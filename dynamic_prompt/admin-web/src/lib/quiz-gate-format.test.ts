import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  gateExplanation,
  parseGateStatus,
  parseIssuedLink,
  passwordBody,
  quizRowsFromDocs,
  slugBody,
} from "./quiz-gate-format";

describe("quizRowsFromDocs", () => {
  it("joins keys in memory and drops hashes and answers", () => {
    const rows = quizRowsFromDocs(
      [
        {
          id: "2",
          data: {
            lang: "en",
            title: "Older",
            slug: "slug-old",
            created_at: "2024-01-01 00:00:00",
            password_hash: "scrypt$secret",
            correct_index: 1,
            model_answer: "hidden-answer",
          },
        },
        {
          id: "9",
          data: {
            lang: "fr",
            title: "Newer",
            slug: "slug-new",
            created_at: { toDate: () => new Date(Date.UTC(2024, 5, 1, 0, 0, 0)) },
          },
        },
      ],
      [
        {
          id: "1",
          data: {
            slug: "slug-new",
            key_hash: "deadbeef",
            expires_at: "2024-06-02 00:00:00",
            revoked_at: null,
          },
        },
        {
          id: "2",
          data: {
            slug: "slug-new",
            key_hash: "cafebabe",
            expires_at: "2024-06-03 00:00:00",
            revoked_at: "2024-06-02 01:00:00",
          },
        },
      ],
    );

    const encoded = JSON.stringify(rows);
    assert.equal(encoded.includes("scrypt$secret"), false);
    assert.equal(encoded.includes("deadbeef"), false);
    assert.equal(encoded.includes("cafebabe"), false);
    assert.equal(encoded.includes("hidden-answer"), false);
    assert.equal(encoded.includes("correct_index"), false);
    assert.equal(encoded.includes("key_hash"), false);
    assert.deepEqual(
      rows.map((row) => ({
        id: row.id,
        slug: row.slug,
        createdAt: row.createdAt,
        keys: row.keys,
      })),
      [
        {
          id: "9",
          slug: "slug-new",
          createdAt: "2024-06-01 00:00:00",
          keys: [
            { expiresAt: "2024-06-03 00:00:00", revoked: true },
            { expiresAt: "2024-06-02 00:00:00", revoked: false },
          ],
        },
        {
          id: "2",
          slug: "slug-old",
          createdAt: "2024-01-01 00:00:00",
          keys: [],
        },
      ],
    );
  });
});

describe("gate payloads", () => {
  it("explains that an unset password leaves public HTTP open", () => {
    assert.match(gateExplanation("unset"), /認証なし/);
  });

  it("keeps only the public credential fields", () => {
    const status = parseGateStatus({
      state: "active",
      generation: 2,
      updated_at: "2024-06-01 00:00:00",
      failure_count: 0,
      locked_until: null,
      password_hash: "scrypt$nope",
      password: "plaintext",
    });
    assert.deepEqual(status, {
      state: "active",
      generation: 2,
      updated_at: "2024-06-01 00:00:00",
      failure_count: 0,
      locked_until: null,
    });
  });

  it("accepts an http(s) issued url and rejects other schemes", () => {
    const issued = parseIssuedLink({
      url: "http://127.0.0.1:8080/q/slug-new?k=raw-key",
      expires_at: "2024-06-02 00:00:00",
      slug: "slug-new",
    });
    assert.equal(issued?.url.includes("raw-key"), true);
    assert.equal(
      parseIssuedLink({
        url: "javascript:alert(1)",
        expires_at: "2024-06-02 00:00:00",
        slug: "slug-new",
      }),
      null,
    );
  });

  it("rejects an empty password and trims surrounding spaces", () => {
    assert.equal(passwordBody({ password: "  " }), null);
    assert.deepEqual(passwordBody({ password: "  secret  " }), { password: "secret" });
    assert.deepEqual(slugBody({ slug: "  slug-new  " }), { slug: "slug-new" });
  });
});
