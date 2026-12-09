"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  GATE_STATE_LABEL,
  gateErrorMessage,
  gateExplanation,
  ownerLabel,
  type GateStatus,
} from "@/lib/quiz-gate-format";

export function GatePanel({ statuses }: { statuses: GateStatus[] }) {
  const router = useRouter();
  const refresh = () => router.refresh();
  return (
    <>
      {statuses.map((status) => (
        <GateForm key={status.owner} status={status} onRefresh={refresh} />
      ))}
      <NewOwnerForm onRefresh={refresh} />
    </>
  );
}

type Outcome = { ok: true } | { ok: false; message: string };

async function postGate(path: string, body: unknown): Promise<Outcome> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const parsed: unknown = await response.json().catch(() => null);
  if (!response.ok) return { ok: false, message: gateErrorMessage(readError(parsed)) };
  return { ok: true };
}

export function GateForm({ status, onRefresh }: { status: GateStatus; onRefresh: () => void }) {
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (password.trim() === "") {
      setFailed(true);
      setMessage(gateErrorMessage("password_required"));
      return;
    }
    setPending(true);
    setMessage(null);
    const outcome = await postGate("/api/quiz-gate/password", { owner: status.owner, password });
    setPending(false);
    if (!outcome.ok) {
      setFailed(true);
      setMessage(outcome.message);
      return;
    }
    setPassword("");
    setFailed(false);
    setMessage(status.state === "active" ? "パスワードを更新しました" : "パスワードを設定しました");
    onRefresh();
  }

  async function revoke() {
    if (
      !window.confirm(
        `${ownerLabel(status.owner)} の固定パスワードを失効します。この所有者の世代が上がり、その人の今のクッキーでは問題を開けなくなります。`,
      )
    ) {
      return;
    }
    setPending(true);
    setMessage(null);
    const outcome = await postGate("/api/quiz-gate/revoke", { owner: status.owner });
    setPending(false);
    if (!outcome.ok) {
      setFailed(true);
      setMessage(outcome.message);
      return;
    }
    setPassword("");
    setFailed(false);
    setMessage("パスワードを失効しました");
    onRefresh();
  }

  return (
    <article className="card">
      <h2>固定パスワード · {ownerLabel(status.owner)}</h2>
      <p>
        {GATE_STATE_LABEL[status.state]}
        <span className="note"> · 世代 {status.generation}</span>
        <span className="note"> · 最終更新 {status.updated_at ?? "なし"}</span>
      </p>
      <p className="note">{gateExplanation(status.state)}</p>
      {status.failure_count > 0 ? <p className="note">連続失敗 {status.failure_count}</p> : null}
      {status.locked_until ? <p className="note">ロック期限 {status.locked_until}</p> : null}
      <form className="stack" onSubmit={(event) => void save(event)}>
        <label>
          パスワード
          <input
            type="password"
            name="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button type="submit" disabled={pending}>
          {status.state === "active" ? "更新する" : "設定する"}
        </button>
        {status.state === "active" ? (
          <button className="danger" type="button" disabled={pending} onClick={() => void revoke()}>
            失効する
          </button>
        ) : null}
      </form>
      {message ? <p className={failed ? "bad" : "ok"}>{message}</p> : null}
    </article>
  );
}

/** まだクイズも資格情報も無い所有者へ、先にパスワードを置く。メールは許可リストと照合しない。 */
export function NewOwnerForm({ onRefresh }: { onRefresh: () => void }) {
  const [owner, setOwner] = useState("");
  const [password, setPassword] = useState("");
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (owner.trim() === "") {
      setFailed(true);
      setMessage(gateErrorMessage("owner_required"));
      return;
    }
    if (password.trim() === "") {
      setFailed(true);
      setMessage(gateErrorMessage("password_required"));
      return;
    }
    setPending(true);
    setMessage(null);
    const outcome = await postGate("/api/quiz-gate/password", { owner, password });
    setPending(false);
    if (!outcome.ok) {
      setFailed(true);
      setMessage(outcome.message);
      return;
    }
    setOwner("");
    setPassword("");
    setFailed(false);
    setMessage("パスワードを設定しました");
    onRefresh();
  }

  return (
    <article className="card">
      <h2>所有者を指定して設定</h2>
      <p className="note">
        学習者が MCP にログインするメールを入れます。許可リストとは照合しません。綴りが違うと、その人は自分のクイズを開けません。
      </p>
      <form className="stack" onSubmit={(event) => void save(event)}>
        <label>
          所有者のメール
          <input
            type="email"
            name="owner"
            autoComplete="off"
            value={owner}
            onChange={(event) => setOwner(event.target.value)}
          />
        </label>
        <label>
          パスワード
          <input
            type="password"
            name="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button type="submit" disabled={pending}>
          設定する
        </button>
      </form>
      {message ? <p className={failed ? "bad" : "ok"}>{message}</p> : null}
    </article>
  );
}

function readError(body: unknown): string {
  if (!body || typeof body !== "object") return "request_failed";
  const error = (body as { error?: unknown }).error;
  return typeof error === "string" ? error : "request_failed";
}
