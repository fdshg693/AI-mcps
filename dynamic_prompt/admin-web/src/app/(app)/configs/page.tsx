import { redirect } from "next/navigation";

import { ROOT_CONFIGS } from "@/lib/config-path";
import { listLanguageConfigs } from "@/lib/gcs";

import { ConfigCatalog } from "./config-catalog";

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
  const paths = [
    ...ROOT_CONFIGS,
    ...languages.filter((item) => !ROOT_CONFIGS.includes(item as (typeof ROOT_CONFIGS)[number])),
  ];

  return (
    <ConfigCatalog
      paths={paths}
      codeError={error === "code"}
      listError={listError}
      openLanguage={openLanguage}
    />
  );
}
