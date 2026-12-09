import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import type { GateStatus, QuizRow } from "@/lib/quiz-gate-format";

import { GateForm, NewOwnerForm } from "./gate-panel";
import { QuizRowForm } from "./quiz-row";

const active: GateStatus = {
  owner: "b@example.com",
  state: "active",
  generation: 3,
  updated_at: "2024-06-01 00:00:00",
  failure_count: 0,
  locked_until: null,
};

const noop = () => {};

describe("GateForm", () => {
  it("says an owner without a password gets no quiz data", () => {
    const html = renderToStaticMarkup(
      <GateForm
        onRefresh={noop}
        status={{
          owner: "",
          state: "unset",
          generation: 0,
          updated_at: null,
          failure_count: 0,
          locked_until: null,
        }}
      />,
    );
    assert.match(html, /未設定/);
    assert.match(html, /（所有者なし）/);
    assert.match(html, /クイズデータを返しません/);
    assert.doesNotMatch(html, /認証なし/);
    assert.match(html, /設定する/);
    assert.doesNotMatch(html, /失効する/);
  });

  it("offers update and revoke only after a password is set", () => {
    const html = renderToStaticMarkup(<GateForm status={active} onRefresh={noop} />);
    assert.match(html, /b@example.com/);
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

describe("NewOwnerForm", () => {
  it("asks for the owner email and a password", () => {
    const html = renderToStaticMarkup(<NewOwnerForm onRefresh={noop} />);
    assert.match(html, /所有者のメール/);
    assert.match(html, /type="email"/);
    assert.match(html, /許可リストとは照合しません/);
    assert.match(html, /type="password"/);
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
      owner: "b@example.com",
      keys: [{ expiresAt: "2024-06-02 00:00:00", revoked: false }],
    };
    const html = renderToStaticMarkup(<QuizRowForm row={row} gateActive onRefresh={noop} />);
    assert.match(html, /slug-new/);
    assert.match(html, /b@example.com/);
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
      owner: "",
      keys: [],
    };
    const html = renderToStaticMarkup(<QuizRowForm row={row} gateActive={false} onRefresh={noop} />);
    assert.match(html, /発行なし/);
    assert.match(html, /（なし）/);
    assert.match(html, /disabled=""/);
    assert.match(html, /所有者のパスワードが設定済みのときだけ発行できます/);
  });
});
