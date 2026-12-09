import { redirect } from "next/navigation";

import { auth, signIn } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";

const ERROR_TEXT: Record<string, string> = {
  AccessDenied: "このアカウントは管理者ではありません。",
  Configuration: "Google クライアントの設定を確認してください。",
};

export const dynamic = "force-dynamic";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ error?: string }>;
}) {
  const session = await auth();
  if (adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL)) redirect("/dashboard");
  const { error } = await searchParams;
  const message = error ? (ERROR_TEXT[error] ?? "サインインできませんでした。") : null;

  return (
    <main className="login">
      <section className="card">
        <h1>dynamic_prompt 管理</h1>
        <p className="note">管理者の Google アカウントだけが入れます。</p>
        {message ? <p className="bad">{message}</p> : null}
        <form
          action={async () => {
            "use server";
            await signIn("google", { redirectTo: "/dashboard" });
          }}
        >
          <button type="submit">Google でサインイン</button>
        </form>
      </section>
    </main>
  );
}
