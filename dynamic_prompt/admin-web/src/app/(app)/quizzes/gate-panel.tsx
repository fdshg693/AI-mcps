"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  GATE_STATE_LABEL,
  gateErrorMessage,
  gateExplanation,
  type GateStatus,
} from "@/lib/quiz-gate-format";

export function GatePanel({ status }: { status: GateStatus }) {
  const router = useRouter();
  return <GateForm status={status} onRefresh={() => router.refresh()} />;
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
    const response = await fetch("/api/quiz-gate/password", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ password }),
    });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      setMessage(gateErrorMessage(readError(body)));
      return;
    }
    setPassword("");
    setFailed(false);
    setMessage(status.state === "active" ? "パスワードを更新しました" : "パスワードを設定しました");
    onRefresh();
  }

  async function revoke() {
    if (!window.confirm("固定パスワードを失効します。世代が上がり、今のクッキーでは問題を開けなくなります。")) {
      return;
    }
    setPending(true);
    setMessage(null);
    const response = await fetch("/api/quiz-gate/revoke", { method: "POST" });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      setMessage(gateErrorMessage(readError(body)));
      return;
    }
    setPassword("");
    setFailed(false);
    setMessage("パスワードを失効しました");
    onRefresh();
  }

  return (
    <article className="card">
      <h2>固定パスワード</h2>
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

function readError(body: unknown): string {
  if (!body || typeof body !== "object") return "request_failed";
  const error = (body as { error?: unknown }).error;
  return typeof error === "string" ? error : "request_failed";
}
