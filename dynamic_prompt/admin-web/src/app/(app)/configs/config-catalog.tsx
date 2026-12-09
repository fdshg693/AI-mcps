import Link from "next/link";

import { BUCKET_NOTE, LANGUAGE_STEPS } from "@/lib/config-guide";

import { ConfigFacts } from "./config-facts";

export function ConfigCatalog({
  paths,
  codeError,
  listError,
  openLanguage,
}: {
  paths: string[];
  codeError: boolean;
  listError: string | null;
  openLanguage: (formData: FormData) => void | Promise<void>;
}) {
  return (
    <section>
      <h1>設定 YAML</h1>
      <p className="note">
        保存すると MCP の設定キャッシュを破棄します。破棄に失敗しても保存自体は残ります。検証に通らない文面は保存されません。
      </p>
      {codeError ? <p className="bad">言語コードの形式が違います。</p> : null}
      {listError ? <p className="bad">{listError}</p> : null}
      <div className="file-list">
        {paths.map((path) => (
          <div key={path} className="file-entry">
            <Link href={`/configs/${path}`}>{path}</Link>
            <ConfigFacts path={path} where="list" />
          </div>
        ))}
      </div>
      <h2>言語ファイルを足す</h2>
      <ol>
        {LANGUAGE_STEPS.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <p className="note">{BUCKET_NOTE}</p>
      <p className="note">作り方の全文は、リポジトリの prompts/README.md にあります。</p>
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
