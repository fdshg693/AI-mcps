import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { adminSessionEmail, canSignIn, isAdminEmail } from "./allowlist";

describe("isAdminEmail", () => {
  it("rejects everyone when the admin email is empty", () => {
    assert.equal(isAdminEmail("a@example.com", ""), false);
    assert.equal(isAdminEmail("a@example.com", "   "), false);
  });

  it("matches one address, case-insensitively", () => {
    assert.equal(isAdminEmail("A@Example.com", " a@example.com "), true);
    assert.equal(isAdminEmail("c@example.com", "a@example.com"), false);
    assert.equal(isAdminEmail(null, "a@example.com"), false);
  });

  it("does not split a comma-separated list", () => {
    assert.equal(isAdminEmail("a@example.com", "a@example.com,b@example.com"), false);
  });
});

describe("adminSessionEmail", () => {
  it("returns the normalized admin email", () => {
    assert.equal(adminSessionEmail("A@Example.com", "a@example.com"), "a@example.com");
    assert.equal(adminSessionEmail("b@example.com", "a@example.com"), null);
  });
});

describe("canSignIn", () => {
  it("rejects an unverified email even when it is the admin", () => {
    assert.equal(canSignIn("a@example.com", false, "a@example.com"), false);
  });

  it("allows the admin when verification is true or absent", () => {
    assert.equal(canSignIn("a@example.com", true, "a@example.com"), true);
    assert.equal(canSignIn("a@example.com", undefined, "a@example.com"), true);
  });

  it("rejects everyone when the admin email is empty", () => {
    assert.equal(canSignIn("a@example.com", true, ""), false);
  });
});
