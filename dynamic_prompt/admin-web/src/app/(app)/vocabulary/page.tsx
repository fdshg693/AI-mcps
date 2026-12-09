import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { listVocab, vocabErrorMessage } from "@/lib/vocab";
import { STATUS_LABEL, VOCAB_STATUSES, isVocabStatus } from "@/lib/vocab-status";

import { VocabRow } from "./vocab-row";

export const dynamic = "force-dynamic";

export default async function VocabularyPage({
  searchParams,
}: {
  searchParams: Promise<{ lang?: string; status?: string }>;
}) {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) redirect("/login");

  const params = await searchParams;
  const lang = params.lang?.trim() ?? "";
  const status = params.status && isVocabStatus(params.status) ? params.status : "";

  let rows: Awaited<ReturnType<typeof listVocab>>;
  try {
    rows = await listVocab(email, {
      lang,
      status,
    });
  } catch (err) {
    const message = vocabErrorMessage(err);
    return (
      <section className="card">
        <h1>語彙</h1>
        <p className="bad">{message}</p>
      </section>
    );
  }

  return (
    <section>
      <h1>語彙</h1>
      <form className="filters" method="get">
        <label>
          言語
          <input name="lang" defaultValue={lang} placeholder="en" />
        </label>
        <label>
          状態
          <select name="status" defaultValue={status}>
            <option value="">すべて</option>
            {VOCAB_STATUSES.map((item) => (
              <option key={item} value={item}>
                {STATUS_LABEL[item]}
              </option>
            ))}
          </select>
        </label>
        <button type="submit">絞り込み</button>
      </form>
      <p className="note">{rows.length} 件。変更できるのは状態と文脈だけです。</p>
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>言語</th>
              <th>所有者</th>
              <th>単語</th>
              <th>状態</th>
              <th>文脈</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <VocabRow key={row.id} row={row} />
            ))}
          </tbody>
        </table>
        {rows.length === 0 ? <p className="note">該当する語彙はありません。</p> : null}
      </div>
    </section>
  );
}
