import Link from "next/link";
import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { serviceLinks } from "@/lib/service-links";
import { countByStatus, vocabErrorMessage, type VocabStatusCounts } from "@/lib/vocab";
import { STATUS_LABEL, VOCAB_STATUSES } from "@/lib/vocab-status";

import { EndpointList } from "./endpoint-list";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) redirect("/login");

  const links = serviceLinks(getEnv());
  let counts: VocabStatusCounts | undefined;
  let countError: string | undefined;
  try {
    counts = await countByStatus(email);
  } catch (err) {
    countError = vocabErrorMessage(err);
  }

  return (
    <section>
      <h1>ダッシュボード</h1>
      <EndpointList links={links} />
      {countError || !counts ? (
        <article className="card">
          <p className="bad">{countError ?? "管理 API に接続できません"}</p>
        </article>
      ) : (
        <VocabCounts counts={counts} />
      )}
    </section>
  );
}

function VocabCounts({ counts }: { counts: VocabStatusCounts }) {
  const total = counts.unlearned + counts.wrong + counts.memory_test + counts.other;

  return (
    <>
      <p className="note">語彙 {total} 件。件数は全件取得してから数えています。</p>
      <div className="counts">
        {VOCAB_STATUSES.map((status) => (
          <Link key={status} href={`/vocabulary?status=${status}`}>
            <article className="card stat">
              <span>{STATUS_LABEL[status]}</span>
              <b>{counts[status]}</b>
            </article>
          </Link>
        ))}
        {counts.other > 0 ? (
          <article className="card stat">
            <span>その他</span>
            <b>{counts.other}</b>
          </article>
        ) : null}
      </div>
    </>
  );
}
