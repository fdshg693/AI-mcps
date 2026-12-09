import { notFound, redirect } from "next/navigation";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { languageCode, languageDraft } from "@/lib/config-guide";
import { ConfigPathError, resolveConfigPath } from "@/lib/config-path";
import { ConfigNotFoundError, readConfig } from "@/lib/gcs";
import { canDeleteConfig } from "@/lib/save-config";

import { YamlEditor } from "./yaml-editor";

export const dynamic = "force-dynamic";

export default async function ConfigEditorPage({
  params,
}: {
  params: Promise<{ path: string[] }>;
}) {
  const session = await auth();
  if (!adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL)) redirect("/login");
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
  const code = languageCode(relative);
  try {
    initial = await readConfig(relative);
  } catch (err) {
    if (err instanceof ConfigNotFoundError) {
      missing = true;
      if (code !== null) initial = languageDraft(code);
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
      {missing ? (
        <p className="note">
          {code !== null
            ? "まだオブジェクトがありません。必須項目を入れた初期文面です。保存すると作成します。"
            : "まだオブジェクトがありません。保存すると作成します。"}
        </p>
      ) : null}
      <YamlEditor path={relative} initial={initial} deletable={!missing && canDeleteConfig(relative)} />
    </section>
  );
}
