"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import Editor from "@monaco-editor/react";

import { ConfigFacts } from "../config-facts";

function configUrl(path: string): string {
  return `/api/configs/${path.split("/").map(encodeURIComponent).join("/")}`;
}

function reasonsFrom(body: unknown): string[] {
  if (body !== null && typeof body === "object" && "errors" in body) {
    const errors = (body as { errors: unknown }).errors;
    if (Array.isArray(errors)) {
      return errors.filter((item): item is string => typeof item === "string" && item !== "");
    }
  }
  return [];
}

function fallbackMessage(body: unknown, fallback: string): string {
  if (body !== null && typeof body === "object" && "error" in body) {
    const error = String((body as { error: unknown }).error);
    if (error === "invalid path") return "このパスは保存できません";
    if (error === "content required") return "本文がありません";
  }
  return fallback;
}

export function YamlEditor({
  path,
  initial,
  deletable,
}: {
  path: string;
  initial: string;
  deletable: boolean;
}) {
  const router = useRouter();
  const [text, setText] = useState(initial);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [reasons, setReasons] = useState<string[]>([]);
  const [failed, setFailed] = useState(false);

  function showFailure(body: unknown, fallback: string) {
    const next = reasonsFrom(body);
    setFailed(true);
    if (next.length > 0) {
      setReasons(next);
      setMessage(null);
      return;
    }
    setReasons([]);
    setMessage(fallbackMessage(body, fallback));
  }

  async function save() {
    setPending(true);
    setMessage(null);
    setReasons([]);
    const response = await fetch(configUrl(path), {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ content: text }),
    });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      showFailure(body, "保存できませんでした");
      return;
    }
    const reloadFailed =
      body !== null && typeof body === "object" && "reload" in body && (body as { reload: unknown }).reload === "failed";
    setFailed(reloadFailed);
    setMessage(
      reloadFailed
        ? "保存しました。キャッシュの即時破棄は失敗したので、TTL で更新されます。"
        : "保存しました",
    );
    router.refresh();
  }

  async function remove() {
    if (!window.confirm(`${path} を削除しますか？`)) return;
    setPending(true);
    setMessage(null);
    setReasons([]);
    const response = await fetch(configUrl(path), { method: "DELETE" });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      showFailure(body, "削除できませんでした");
      return;
    }
    const reloadFailed =
      body !== null && typeof body === "object" && "reload" in body && (body as { reload: unknown }).reload === "failed";
    setFailed(reloadFailed);
    setMessage(
      reloadFailed
        ? "削除しました。キャッシュの即時破棄は失敗したので、TTL で更新されます。"
        : "削除しました",
    );
    router.refresh();
  }

  return (
    <div>
      <div className="editor-head">
        <h1>{path}</h1>
        <div className="row-actions">
          {deletable ? (
            <button className="danger" type="button" disabled={pending} onClick={() => void remove()}>
              削除
            </button>
          ) : null}
          <button type="button" disabled={pending} onClick={() => void save()}>
            保存
          </button>
        </div>
      </div>
      <ConfigFacts path={path} where="editor" />
      {reasons.length > 0 ? (
        <div className="bad">
          {reasons.map((reason, index) => (
            <p key={index}>{reason}</p>
          ))}
        </div>
      ) : null}
      {message ? <p className={failed ? "bad" : "ok"}>{message}</p> : null}
      <Editor
        height="70vh"
        defaultLanguage="yaml"
        value={text}
        onChange={(value) => setText(value ?? "")}
        options={{ minimap: { enabled: false }, fontSize: 14, wordWrap: "on" }}
      />
    </div>
  );
}
