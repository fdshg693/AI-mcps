import { NextResponse } from "next/server";
import { z } from "zod";

import { auth } from "@/auth";
import { deleteVocab, updateVocab, VocabIdError } from "@/lib/firestore";
import { isVocabStatus } from "@/lib/vocab-status";

const patchSchema = z
  .object({
    status: z.enum(["unlearned", "wrong", "memory_test"]).optional(),
    context: z.string().nullable().optional(),
  })
  .refine((value) => value.status !== undefined || value.context !== undefined, {
    message: "empty patch",
  });

async function requireEmail(): Promise<string | NextResponse> {
  const session = await auth();
  const email = session?.user?.email;
  if (!email) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return email;
}

export async function PATCH(request: Request, context: { params: Promise<{ id: string }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { id } = await context.params;
  const body: unknown = await request.json().catch(() => null);
  const parsed = patchSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json({ error: "invalid patch" }, { status: 400 });
  }
  if (parsed.data.status !== undefined && !isVocabStatus(parsed.data.status)) {
    return NextResponse.json({ error: "invalid patch" }, { status: 400 });
  }
  try {
    const updated = await updateVocab(id, {
      status: parsed.data.status,
      context: parsed.data.context,
    });
    if (!updated) {
      return NextResponse.json({ error: "not found" }, { status: 404 });
    }
    return NextResponse.json(updated);
  } catch (err) {
    if (err instanceof VocabIdError) {
      return NextResponse.json({ error: "invalid id" }, { status: 400 });
    }
    throw err;
  }
}

export async function DELETE(_request: Request, context: { params: Promise<{ id: string }> }) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const { id } = await context.params;
  try {
    const deleted = await deleteVocab(id);
    if (!deleted) {
      return NextResponse.json({ error: "not found" }, { status: 404 });
    }
    return NextResponse.json({ status: "deleted" });
  } catch (err) {
    if (err instanceof VocabIdError) {
      return NextResponse.json({ error: "invalid id" }, { status: 400 });
    }
    throw err;
  }
}
