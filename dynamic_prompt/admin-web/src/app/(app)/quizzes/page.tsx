import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { getGateStatuses, listQuizzes } from "@/lib/quiz-gate";
import { gateErrorMessage, ownerStatuses, type GateStatus, type QuizRow } from "@/lib/quiz-gate-format";

import { GatePanel } from "./gate-panel";
import { QuizRow as QuizRowView } from "./quiz-row";

export const dynamic = "force-dynamic";

function explainStatusError(err: unknown): string {
  if (!(err instanceof Error) || !err.message) return "管理 API に接続できません";
  const mapped = gateErrorMessage(err.message);
  if (mapped !== "操作できませんでした") return mapped;
  return err.message;
}

export default async function QuizzesPage() {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) redirect("/login");

  let stored: GateStatus[] | undefined;
  let statusError: string | undefined;
  try {
    stored = await getGateStatuses(email);
  } catch (err) {
    statusError = explainStatusError(err);
  }

  let rows: QuizRow[] | undefined;
  let listError: string | undefined;
  try {
    rows = await listQuizzes(email);
  } catch (err) {
    listError = explainStatusError(err);
  }

  const statuses = stored ? ownerStatuses(stored, (rows ?? []).map((row) => row.owner)) : undefined;
  const activeOwners = new Set(
    (statuses ?? []).filter((status) => status.state === "active").map((status) => status.owner),
  );

  return (
    <section>
      <h1>クイズ</h1>
      <p className="note">
        パスワード・失敗回数・世代はクイズの所有者ごとです。ある人のパスワードは、その人のクイズだけを開きます。
      </p>
      {statuses ? (
        <GatePanel statuses={statuses} />
      ) : (
        <article className="card">
          <h2>固定パスワード</h2>
          <p className="bad">{statusError ?? "管理 API に接続できません"}</p>
        </article>
      )}
      <h2 className="section-gap">一覧</h2>
      <p className="note">
        行に出すのはスラッグまでです。発行した URL の一時キーは、その場の表示だけに残り、ここには保存しません。
      </p>
      {listError || !rows ? (
        <article className="card">
          <p className="bad">{listError ?? "管理 API に接続できません"}</p>
        </article>
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>言語</th>
                <th>所有者</th>
                <th>タイトル</th>
                <th>スラッグ</th>
                <th>一時キー</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <QuizRowView key={row.id} row={row} gateActive={activeOwners.has(row.owner)} />
              ))}
            </tbody>
          </table>
          {rows.length === 0 ? <p className="note">クイズはまだありません。</p> : null}
        </div>
      )}
    </section>
  );
}
