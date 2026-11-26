import Link from "next/link";

import { countByStatus } from "@/lib/firestore";
import { STATUS_LABEL, VOCAB_STATUSES } from "@/lib/vocab-status";

export const dynamic = "force-dynamic";

export default async function DashboardPage() {
  let counts: Awaited<ReturnType<typeof countByStatus>>;
  try {
    counts = await countByStatus();
  } catch (err) {
    const message = err instanceof Error ? err.message : "Firestore に接続できません";
    return (
      <section className="card">
        <h1>ダッシュボード</h1>
        <p className="bad">{message}</p>
      </section>
    );
  }
  const total = counts.unlearned + counts.wrong + counts.memory_test + counts.other;

  return (
    <section>
      <h1>ダッシュボード</h1>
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
    </section>
  );
}
