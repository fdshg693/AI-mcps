import Link from "next/link";
import { redirect } from "next/navigation";

import { listLanguageConfigs } from "@/lib/gcs";
import { ROOT_CONFIGS } from "@/lib/config-path";

export const dynamic = "force-dynamic";

async function openLanguage(formData: FormData) {
  "use server";
  const code = String(formData.get("code") ?? "").trim();
  if (!/^[A-Za-z0-9_][A-Za-z0-9._-]*$/.test(code)) {
    redirect("/configs?error=code");
  }
  redirect(`/configs/languages/${code}.yaml`);
}

export default async function ConfigsPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  const { error } = await searchParams;
  let languages: string[] = [];
  let listError: string | null = null;
  try {
    languages = await listLanguageConfigs();
  } catch (err) {
    listError = err instanceof Error ? err.message : "言語ファイルを一覧できません";
  }
  const paths = [...ROOT_CONFIGS, ...languages.filter((item) => !ROOT_CONFIGS.includes(item as (typeof ROOT_CONFIGS)[number]))];

  return (
    <section>
      <h1>設定 YAML</h1>
      <p className="note">保存すると MCP の設定キャッシュを破棄します。破棄に失敗しても保存自体は残ります。</p>
      {error === "code" ? <p className="bad">言語コードの形式が違います。</p> : null}
      {listError ? <p className="bad">{listError}</p> : null}
      <div className="file-list">
        {paths.map((path) => (
          <Link key={path} href={`/configs/${path}`}>
            {path}
          </Link>
        ))}
      </div>
      <form className="filters" action={openLanguage}>
        <label>
          言語ファイルを開く
          <input name="code" placeholder="de" />
        </label>
        <button type="submit">開く</button>
      </form>
    </section>
  );
}
