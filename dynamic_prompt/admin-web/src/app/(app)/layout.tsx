import Link from "next/link";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";

import { auth, signOut } from "@/auth";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: ReactNode }) {
  const session = await auth();
  const email = session?.user?.email;
  if (!email) redirect("/login");

  return (
    <div className="shell">
      <header className="top">
        <nav>
          <Link href="/dashboard">ダッシュボード</Link>
          <Link href="/configs">設定 YAML</Link>
          <Link href="/vocabulary">語彙</Link>
          <Link href="/quizzes">クイズ</Link>
        </nav>
        <div className="who">
          <span>{email}</span>
          <form
            action={async () => {
              "use server";
              await signOut({ redirectTo: "/login" });
            }}
          >
            <button className="secondary" type="submit">
              サインアウト
            </button>
          </form>
        </div>
      </header>
      {children}
    </div>
  );
}
