import { NextResponse } from "next/server";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { deleteConfig, writeConfig } from "@/lib/gcs";
import { requestReload, requestValidateConfig } from "@/lib/mcp-client";
import { deleteConfigText, saveConfigText, type SaveDeps, type SaveResult } from "@/lib/save-config";

async function requireEmail(): Promise<string | NextResponse> {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return email;
}

function mutationDeps(email: string): SaveDeps {
  return {
    write: writeConfig,
    remove: deleteConfig,
    reload: requestReload,
    validate: (request) => requestValidateConfig(email, request),
  };
}

function mutationResponse(result: SaveResult, done: "saved" | "deleted") {
  if (!result.ok) {
    if ("errors" in result) {
      return NextResponse.json({ errors: result.errors }, { status: result.status });
    }
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json({ status: done, reload: result.reloadOk ? "ok" : "failed" });
}

export async function PUT(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { path } = await context.params;
  const body: unknown = await request.json().catch(() => null);
  const content =
    body !== null && typeof body === "object" && "content" in body
      ? (body as { content: unknown }).content
      : undefined;
  const result = await saveConfigText(path, content, email, mutationDeps(email));
  return mutationResponse(result, "saved");
}

export async function DELETE(_request: Request, context: { params: Promise<{ path: string[] }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { path } = await context.params;
  const result = await deleteConfigText(path, email, mutationDeps(email));
  return mutationResponse(result, "deleted");
}
