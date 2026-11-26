import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { assertSafeFirestoreTarget, formatTimestamp } from "./firestore-format";

describe("assertSafeFirestoreTarget", () => {
  it("requires the emulator host in development", () => {
    assert.throws(() => assertSafeFirestoreTarget("development", undefined));
    assert.doesNotThrow(() => assertSafeFirestoreTarget("development", "127.0.0.1:8085"));
    assert.doesNotThrow(() => assertSafeFirestoreTarget("production", undefined));
  });
});

describe("formatTimestamp", () => {
  it("formats UTC like the Python repository", () => {
    assert.equal(formatTimestamp(new Date(Date.UTC(2020, 0, 2, 3, 4, 5))), "2020-01-02 03:04:05");
    assert.equal(formatTimestamp(null), null);
    assert.equal(
      formatTimestamp({ toDate: () => new Date(Date.UTC(2024, 5, 1, 0, 0, 0)) }),
      "2024-06-01 00:00:00",
    );
  });
});
