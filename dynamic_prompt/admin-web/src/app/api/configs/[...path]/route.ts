import { NextResponse } from "next/server";

import { auth } from "@/auth";
import { writeConfig } from "@/lib/gcs";
import { requestReload } from "@/lib/mcp-client";
import { saveConfigText } from "@/lib/save-config";

export async function PUT(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const session = await auth();
  const email = session?.user?.email;
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  const { path } = await context.params;
  const body: unknown = await request.json().catch(() => null);
  const content =
    body !== null && typeof body === "object" && "content" in body
      ? (body as { content: unknown }).content
      : undefined;
  const result = await saveConfigText(path, content, email, {
    write: writeConfig,
    reload: requestReload,
  });
  if (!result.ok) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json({ status: "saved", reload: result.reloadOk ? "ok" : "failed" });
}
