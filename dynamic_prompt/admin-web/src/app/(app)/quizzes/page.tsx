import { redirect } from "next/navigation";

import { auth } from "@/auth";
import { getGateStatus, listQuizzes } from "@/lib/quiz-gate";
import { gateErrorMessage, type GateStatus, type QuizRow } from "@/lib/quiz-gate-format";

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
  const email = session?.user?.email;
  if (!email) redirect("/login");

  let status: GateStatus | undefined;
  let statusError: string | undefined;
  try {
    status = await getGateStatus(email);
  } catch (err) {
    statusError = explainStatusError(err);
  }

  let rows: QuizRow[] | undefined;
  let listError: string | undefined;
  try {
    rows = await listQuizzes();
  } catch (err) {
    listError = err instanceof Error ? err.message : "Firestore に接続できません";
  }

  return (
    <section>
      <h1>クイズ</h1>
      {status ? (
        <GatePanel status={status} />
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
          <p className="bad">{listError ?? "Firestore に接続できません"}</p>
        </article>
      ) : (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>言語</th>
                <th>タイトル</th>
                <th>スラッグ</th>
                <th>一時キー</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <QuizRowView key={row.id} row={row} gateActive={status?.state === "active"} />
              ))}
            </tbody>
          </table>
          {rows.length === 0 ? <p className="note">クイズはまだありません。</p> : null}
        </div>
      )}
    </section>
  );
}
