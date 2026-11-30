"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import Editor from "@monaco-editor/react";

export function YamlEditor({ path, initial }: { path: string; initial: string }) {
  const router = useRouter();
  const [text, setText] = useState(initial);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  async function save() {
    setPending(true);
    setMessage(null);
    const response = await fetch(`/api/configs/${path.split("/").map(encodeURIComponent).join("/")}`, {
      method: "PUT",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ content: text }),
    });
    const body: unknown = await response.json().catch(() => null);
    setPending(false);
    if (!response.ok) {
      setFailed(true);
      const error =
        body !== null && typeof body === "object" && "error" in body ? String((body as { error: unknown }).error) : "";
      setMessage(error === "invalid yaml" ? "YAML として読めないため保存しませんでした" : "保存できませんでした");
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

  return (
    <div>
      <div className="editor-head">
        <h1>{path}</h1>
        <button type="button" disabled={pending} onClick={() => void save()}>
          保存
        </button>
      </div>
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
