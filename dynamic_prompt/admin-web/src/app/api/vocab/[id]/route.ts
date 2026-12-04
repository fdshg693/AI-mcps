import { NextResponse } from "next/server";
import { z } from "zod";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { adminSessionEmail } from "@/lib/allowlist";
import { deleteVocab, updateVocab } from "@/lib/vocab";
import { isVocabStatus } from "@/lib/vocab-status";

const patchSchema = z
  .object({
    status: z.enum(["unlearned", "wrong", "memory_test"]).optional(),
    context: z.string().nullable().optional(),
  })
  .refine((value) => value.status !== undefined || value.context !== undefined, {
    message: "empty patch",
  });

function invalidVocabId(id: string): boolean {
  return id.length === 0 || id.includes("/") || id.includes("\\") || id.includes("..") || id.includes("\0");
}

async function requireEmail(): Promise<string | NextResponse> {
  const session = await auth();
  const email = adminSessionEmail(session?.user?.email, getEnv().ADMIN_EMAIL);
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return email;
}

function browserError(status: number, error: string): NextResponse {
  if (status === 404) {
    return NextResponse.json({ error: "not found" }, { status: 404 });
  }
  if (status === 400) {
    return NextResponse.json({ error: error === "invalid_id" ? "invalid id" : "invalid patch" }, { status: 400 });
  }
  if (status === 401) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  if (status === 502) {
    return NextResponse.json({ error: error === "mcp_unreachable" ? "mcp_unreachable" : "bad_gateway" }, { status: 502 });
  }
  return NextResponse.json({ error: error || "request_failed" }, { status });
}

export async function PATCH(request: Request, context: { params: Promise<{ id: string }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { id } = await context.params;
  if (invalidVocabId(id)) {
    return NextResponse.json({ error: "invalid id" }, { status: 400 });
  }
  const body: unknown = await request.json().catch(() => null);
  const parsed = patchSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: "invalid patch" }, { status: 400 });
  }
  if (parsed.data.status !== undefined && !isVocabStatus(parsed.data.status)) {
    return NextResponse.json({ error: "invalid patch" }, { status: 400 });
  }
  const patch: { status?: "unlearned" | "wrong" | "memory_test"; context?: string | null } = {};
  if (parsed.data.status !== undefined) patch.status = parsed.data.status;
  if (parsed.data.context !== undefined) patch.context = parsed.data.context;
  const result = await updateVocab(email, id, patch);
  if (result.status === 200) {
    return NextResponse.json(result.record);
  }
  return browserError(result.status, result.error);
}

export async function DELETE(_request: Request, context: { params: Promise<{ id: string }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { id } = await context.params;
  if (invalidVocabId(id)) {
    return NextResponse.json({ error: "invalid id" }, { status: 400 });
  }
  const result = await deleteVocab(email, id);
  if (result.status === 200) {
    return NextResponse.json({ status: "deleted" });
  }
  return browserError(result.status, result.error);
}
