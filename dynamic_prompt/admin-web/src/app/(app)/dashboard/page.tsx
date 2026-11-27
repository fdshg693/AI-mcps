import Link from "next/link";

import { getEnv } from "@/env";
import { countByStatus } from "@/lib/firestore";
import { serviceLinks } from "@/lib/service-links";
import { STATUS_LABEL, VOCAB_STATUSES } from "@/lib/vocab-status";

import { EndpointList } from "./endpoint-list";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  const links = serviceLinks(getEnv());
  let counts: Awaited<ReturnType<typeof countByStatus>> | undefined;
  let countError: string | undefined;
  try {
    counts = await countByStatus();
  } catch (err) {
    countError = err instanceof Error ? err.message : "Firestore に接続できません";
  }

  return (
    <section>
      <h1>ダッシュボード</h1>
      <EndpointList links={links} />
      {countError || !counts ? (
        <article className="card">
          <p className="bad">{countError ?? "Firestore に接続できません"}</p>
        </article>
      ) : (
        <VocabCounts counts={counts} />
      )}
    </section>
  );
}

function VocabCounts({ counts }: { counts: Awaited<ReturnType<typeof countByStatus>> }) {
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
