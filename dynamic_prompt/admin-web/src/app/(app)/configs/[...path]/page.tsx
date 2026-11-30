import { notFound } from "next/navigation";

import { ConfigNotFoundError, readConfig } from "@/lib/gcs";
import { ConfigPathError, resolveConfigPath } from "@/lib/config-path";

import { YamlEditor } from "./yaml-editor";

export const dynamic = "force-dynamic";

export default async function ConfigEditorPage({
  params,
}: {
  params: Promise<{ path: string[] }>;
}) {
  const { path } = await params;
  let relative: string;
  try {
    relative = resolveConfigPath(path);
  } catch (err) {
    if (err instanceof ConfigPathError) notFound();
    throw err;
  }

  let initial = "";
  let missing = false;
  try {
    initial = await readConfig(relative);
  } catch (err) {
    if (err instanceof ConfigNotFoundError) {
      missing = true;
    } else {
      const message = err instanceof Error ? err.message : "GCS から読めません";
      return (
        <section className="card">
          <h1>{relative}</h1>
          <p className="bad">{message}</p>
        </section>
      );
    }
  }

  return (
    <section>
      {missing ? <p className="note">まだオブジェクトがありません。保存すると作成します。</p> : null}
      <YamlEditor path={relative} initial={initial} />
    </section>
  );
}
