import { NextResponse } from "next/server";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";

export async function requireEmail(): Promise<string | NextResponse> {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return email;
}
