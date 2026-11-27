import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import type { GateStatus, QuizRow } from "@/lib/quiz-gate-format";

import { GateForm } from "./gate-panel";
import { QuizRowForm } from "./quiz-row";

const active: GateStatus = {
  state: "active",
  generation: 3,
  updated_at: "2024-06-01 00:00:00",
  failure_count: 0,
  locked_until: null,
};

const noop = () => {};

describe("GateForm", () => {
  it("says public HTTP stays open while the password is unset", () => {
    const html = renderToStaticMarkup(
      <GateForm
        onRefresh={noop}
        status={{
          state: "unset",
          generation: 0,
          updated_at: null,
          failure_count: 0,
          locked_until: null,
        }}
      />,
    );
    assert.match(html, /未設定/);
    assert.match(html, /認証なし/);
    assert.match(html, /設定する/);
    assert.doesNotMatch(html, /失効する/);
  });

  it("offers update and revoke only after a password is set", () => {
    const html = renderToStaticMarkup(<GateForm status={active} onRefresh={noop} />);
    assert.match(html, /設定済み/);
    assert.match(html, /世代 3/);
    assert.match(html, /更新する/);
    assert.match(html, /失効する/);
    assert.doesNotMatch(html, /type="password"[^>]*value="[^"]+"/);
  });

  it("does not offer revoke when the password is already revoked", () => {
    const html = renderToStaticMarkup(
      <GateForm status={{ ...active, state: "revoked", generation: 4 }} onRefresh={noop} />,
    );
    assert.match(html, /クイズデータを返しません/);
    assert.match(html, /設定する/);
    assert.doesNotMatch(html, /失効する/);
  });
});

describe("QuizRowForm", () => {
  it("shows the slug and key expiry without a raw key", () => {
    const row: QuizRow = {
      id: "9",
      lang: "fr",
      title: "Newer",
      slug: "slug-new",
      createdAt: "2024-06-01 00:00:00",
      keys: [{ expiresAt: "2024-06-02 00:00:00", revoked: false }],
    };
    const html = renderToStaticMarkup(<QuizRowForm row={row} gateActive onRefresh={noop} />);
    assert.match(html, /slug-new/);
    assert.match(html, /未失効/);
    assert.match(html, /2024-06-02 00:00:00/);
    assert.match(html, /リンクを発行/);
    assert.doesNotMatch(html, /key_hash|raw-key|\?k=/);
  });

  it("disables issuing when the gate is not active", () => {
    const row: QuizRow = {
      id: "1",
      lang: "en",
      title: "T",
      slug: "slug-old",
      createdAt: null,
      keys: [],
    };
    const html = renderToStaticMarkup(<QuizRowForm row={row} gateActive={false} onRefresh={noop} />);
    assert.match(html, /発行なし/);
    assert.match(html, /disabled=""/);
    assert.match(html, /パスワードが設定済みのときだけ発行できます/);
  });
});
