"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { gateErrorMessage, parseIssuedLink, type QuizRow } from "@/lib/quiz-gate-format";

import { CopyButton } from "../dashboard/copy-button";

export function QuizRow({ row, gateActive }: { row: QuizRow; gateActive: boolean }) {
  const router = useRouter();
  return <QuizRowForm row={row} gateActive={gateActive} onRefresh={() => router.refresh()} />;
}

export function QuizRowForm({
  row,
  gateActive,
  onRefresh,
}: {
  row: QuizRow;
  gateActive: boolean;
  onRefresh: () => void;
}) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [issued, setIssued] = useState<{ url: string; expiresAt: string } | null>(null);

  async function issue() {
    setPending(true);
    setMessage(null);
    const response = await fetch("/api/quiz-gate/links", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ slug: row.slug }),
    });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    const link = parseIssuedLink(body);
    if (!response.ok || !link || link.slug !== row.slug) {
      setFailed(true);
      setIssued(null);
      setMessage(gateErrorMessage(readError(body)));
      return;
    }
    setFailed(false);
    setIssued({ url: link.url, expiresAt: link.expires_at });
    setMessage(null);
    onRefresh();
  }

  async function revokeLink() {
    if (!window.confirm("このクイズの一時キーを止めます。パスワードは変わりません。")) return;
    setPending(true);
    setMessage(null);
    const response = await fetch("/api/quiz-gate/links/revoke", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ slug: row.slug }),
    });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      setMessage(gateErrorMessage(readError(body)));
      return;
    }
    setIssued(null);
    setFailed(false);
    setMessage("このクイズの一時キーを止めました");
    onRefresh();
  }

  return (
    <tr>
      <td>{row.lang}</td>
      <td>{row.owner || "（なし）"}</td>
      <td>
        <div>{row.title || "（無題）"}</div>
        <div className="note">{row.createdAt ?? ""}</div>
      </td>
      <td className="slug">{row.slug || "（なし）"}</td>
      <td>
        {row.keys.length === 0 ? (
          <span className="note">発行なし</span>
        ) : (
          <ul className="key-list">
            {row.keys.map((key, index) => (
              <li key={`${key.expiresAt ?? "none"}-${index}`}>
                {key.revoked ? "失効" : "未失効"} · 期限 {key.expiresAt ?? "不明"}
              </li>
            ))}
          </ul>
        )}
        {issued ? (
          <div className="issued">
            <div className="note">この URL はここにだけ表示します。読み直すと出ません。期限 {issued.expiresAt}</div>
            <div className="endpoint-value">
              <code>{issued.url}</code>
              <CopyButton value={issued.url} />
            </div>
          </div>
        ) : null}
      </td>
      <td>
        <div className="row-actions">
          <button
            type="button"
            disabled={pending || !gateActive || row.slug.length === 0}
            title={gateActive ? "一時キー付きの URL を発行します" : "所有者のパスワードが設定済みのときだけ発行できます"}
            onClick={() => void issue()}
          >
            リンクを発行
          </button>
          <button
            className="secondary"
            type="button"
            disabled={pending || row.slug.length === 0}
            onClick={() => void revokeLink()}
          >
            リンクを止める
          </button>
        </div>
        {message ? <div className={failed ? "bad" : "ok"}>{message}</div> : null}
      </td>
    </tr>
  );
}

function readError(body: unknown): string {
  if (!body || typeof body !== "object") return "request_failed";
  const error = (body as { error?: unknown }).error;
  return typeof error === "string" ? error : "request_failed";
}
