import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  gateExplanation,
  ownerBody,
  ownerStatuses,
  parseGateStatus,
  parseGateStatuses,
  parseIssuedLink,
  parseQuizRows,
  passwordBody,
  slugBody,
} from "./quiz-gate-format";

describe("parseQuizRows", () => {
  it("sorts the admin list and drops hashes and answers", () => {
    const rows = parseQuizRows([
      {
        id: 2,
        lang: "en",
        title: "Older",
        slug: "slug-old",
        created_at: "2024-01-01 00:00:00",
        owner: "",
        password_hash: "scrypt$secret",
        correct_index: 1,
        model_answer: "hidden-answer",
        keys: [],
      },
      {
        id: 9,
        lang: "fr",
        title: "Newer",
        slug: "slug-new",
        created_at: "2024-06-01 00:00:00",
        owner: "b@example.com",
        question_text: "hidden-question",
        keys: [
          {
            expires_at: "2024-06-02 00:00:00",
            revoked: false,
            key_hash: "deadbeef",
          },
          {
            expires_at: "2024-06-03 00:00:00",
            revoked: true,
            key_hash: "cafebabe",
          },
        ],
      },
    ]);
    if (!rows) assert.fail("rows");

    const encoded = JSON.stringify(rows);
    assert.equal(encoded.includes("scrypt$secret"), false);
    assert.equal(encoded.includes("deadbeef"), false);
    assert.equal(encoded.includes("cafebabe"), false);
    assert.equal(encoded.includes("hidden-answer"), false);
    assert.equal(encoded.includes("hidden-question"), false);
    assert.equal(encoded.includes("correct_index"), false);
    assert.equal(encoded.includes("key_hash"), false);
    assert.deepEqual(
      rows.map((row) => ({
        id: row.id,
        slug: row.slug,
        createdAt: row.createdAt,
        owner: row.owner,
        keys: row.keys,
      })),
      [
        {
          id: "9",
          slug: "slug-new",
          createdAt: "2024-06-01 00:00:00",
          owner: "b@example.com",
          keys: [
            { expiresAt: "2024-06-03 00:00:00", revoked: true },
            { expiresAt: "2024-06-02 00:00:00", revoked: false },
          ],
        },
        {
          id: "2",
          slug: "slug-old",
          createdAt: "2024-01-01 00:00:00",
          owner: "",
          keys: [],
        },
      ],
    );
  });
});

describe("gate payloads", () => {
  it("explains that an unset password returns no quiz data for that owner", () => {
    assert.match(gateExplanation("unset"), /この所有者のクイズデータを返しません/);
    assert.doesNotMatch(gateExplanation("unset"), /認証なし/);
  });

  it("keeps only the public credential fields", () => {
    const status = parseGateStatus({
      owner: "a@example.com",
      state: "active",
      generation: 2,
      updated_at: "2024-06-01 00:00:00",
      failure_count: 0,
      locked_until: null,
      password_hash: "scrypt$nope",
      password: "plaintext",
    });
    assert.deepEqual(status, {
      owner: "a@example.com",
      state: "active",
      generation: 2,
      updated_at: "2024-06-01 00:00:00",
      failure_count: 0,
      locked_until: null,
    });
    assert.equal(parseGateStatus({ state: "active", generation: 1, updated_at: null, failure_count: 0, locked_until: null }), null);
  });

  it("parses the owner list and fills owners that only have quizzes", () => {
    const stored = parseGateStatuses([
      {
        owner: "b@example.com",
        state: "active",
        generation: 1,
        updated_at: "2024-06-01 00:00:00",
        failure_count: 2,
        locked_until: null,
        password_hash: "scrypt$nope",
      },
    ]);
    if (!stored) assert.fail("stored");
    assert.equal(JSON.stringify(stored).includes("scrypt$nope"), false);
    assert.equal(parseGateStatuses({ owner: "b@example.com" }), null);
    const merged = ownerStatuses(stored, ["c@example.com", "b@example.com", "c@example.com"]);
    assert.deepEqual(
      merged.map((status) => [status.owner, status.state, status.failure_count]),
      [
        ["b@example.com", "active", 2],
        ["c@example.com", "unset", 0],
      ],
    );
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
    assert.equal(passwordBody({ owner: "a@example.com", password: "  " }), null);
    assert.equal(passwordBody({ password: "secret" }), null);
    assert.deepEqual(passwordBody({ owner: " A@Example.com ", password: "  secret  " }), {
      owner: "a@example.com",
      password: "secret",
    });
    assert.deepEqual(slugBody({ slug: "  slug-new  " }), { slug: "slug-new" });
  });

  it("requires an owner string and keeps the empty owner for local use", () => {
    assert.equal(ownerBody({}), null);
    assert.equal(ownerBody({ owner: 3 }), null);
    assert.deepEqual(ownerBody({ owner: "" }), { owner: "" });
    assert.deepEqual(ownerBody({ owner: " B@Example.com " }), { owner: "b@example.com" });
  });
});
