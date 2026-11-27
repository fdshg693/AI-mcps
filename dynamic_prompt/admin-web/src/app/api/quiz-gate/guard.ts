import { NextResponse } from "next/server";

import { auth } from "@/auth";

export async function requireEmail(): Promise<string | NextResponse> {
  const session = await auth();
  const email = session?.user?.email;
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return email;
}
