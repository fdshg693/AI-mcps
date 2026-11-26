import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { canSignIn, isAllowedEmail } from "./allowlist";

describe("isAllowedEmail", () => {
  it("rejects everyone when the list is empty", () => {
    assert.equal(isAllowedEmail("a@example.com", ""), false);
    assert.equal(isAllowedEmail("a@example.com", "  ,  "), false);
  });

  it("matches case-insensitively and trims", () => {
    assert.equal(isAllowedEmail("A@Example.com", " a@example.com , b@example.com "), true);
    assert.equal(isAllowedEmail("c@example.com", "a@example.com"), false);
    assert.equal(isAllowedEmail(null, "a@example.com"), false);
  });
});

describe("canSignIn", () => {
  it("rejects an unverified email even when it is listed", () => {
    assert.equal(canSignIn("a@example.com", false, "a@example.com"), false);
  });

  it("allows a listed email when verification is true or absent", () => {
    assert.equal(canSignIn("a@example.com", true, "a@example.com"), true);
    assert.equal(canSignIn("a@example.com", undefined, "a@example.com"), true);
  });
});
