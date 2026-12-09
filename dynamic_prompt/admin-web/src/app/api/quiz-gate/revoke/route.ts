import { NextResponse } from "next/server";

import { proxyQuizGate } from "@/lib/quiz-gate";
import { ownerBody, parseGateStatus, publicError } from "@/lib/quiz-gate-format";

import { requireEmail } from "../guard";

export async function POST(request: Request) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const body: unknown = await request.json().catch(() => null);
  const owner = ownerBody(body);
  if (!owner) {
    return NextResponse.json({ error: "owner_required" }, { status: 400 });
  }
  const result = await proxyQuizGate("revoke", { email, body: owner });
  if (result.status !== 200) {
    return NextResponse.json(publicError(result.body), { status: result.status });
  }
  const status = parseGateStatus(result.body);
  if (!status) {
    return NextResponse.json({ error: "bad_gateway" }, { status: 502 });
  }
  return NextResponse.json(status);
}
