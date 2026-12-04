"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { STATUS_LABEL, VOCAB_STATUSES, type VocabRecord, type VocabStatus } from "@/lib/vocab-status";

export function VocabRow({ row }: { row: VocabRecord }) {
  const router = useRouter();
  const [status, setStatus] = useState<VocabStatus | "other">(row.status);
  const [context, setContext] = useState(row.context ?? "");
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function save() {
    setPending(true);
    setMessage(null);
    const body: { status?: VocabStatus; context: string } = { context };
    if (status !== "other") body.status = status;
    const response = await fetch(`/api/vocab/${encodeURIComponent(row.id)}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      setMessage("保存できませんでした");
      return;
    }
    setFailed(false);
    setMessage("保存しました");
    router.refresh();
  }

  async function remove() {
    if (!window.confirm(`「${row.word}」を削除しますか？`)) return;
    setPending(true);
    const response = await fetch(`/api/vocab/${encodeURIComponent(row.id)}`, { method: "DELETE" });
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      setMessage("削除できませんでした");
      return;
    }
    router.refresh();
  }

  return (
    <tr>
      <td>{row.lang}</td>
      <td>{row.owner || "（なし）"}</td>
      <td>
        <div>{row.word}</div>
        <div className="note">{row.createdAt ?? ""}</div>
      </td>
      <td>
        <select
          aria-label={`${row.word} の状態`}
          value={status}
          onChange={(event) => setStatus(event.target.value as VocabStatus | "other")}
        >
          {status === "other" ? <option value="other">不明</option> : null}
          {VOCAB_STATUSES.map((item) => (
            <option key={item} value={item}>
              {STATUS_LABEL[item]}
            </option>
          ))}
        </select>
      </td>
      <td>
        <textarea
          aria-label={`${row.word} の文脈`}
          className="context"
          value={context}
          onChange={(event) => setContext(event.target.value)}
        />
      </td>
      <td>
        <div className="row-actions">
          <button type="button" disabled={pending} onClick={() => void save()}>
            保存
          </button>
          <button className="danger" type="button" disabled={pending} onClick={() => void remove()}>
            削除
          </button>
        </div>
        {message ? <div className={failed ? "bad" : "ok"}>{message}</div> : null}
      </td>
    </tr>
  );
}
