import { NextResponse } from "next/server";

import { proxyQuizGate } from "@/lib/quiz-gate";
import { parseGateStatus, publicError } from "@/lib/quiz-gate-format";

import { requireEmail } from "../guard";

export async function POST() {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const result = await proxyQuizGate("revoke", { email, body: {} });
  if (result.status !== 200) {
    return NextResponse.json(publicError(result.body), { status: result.status });
  }
  const status = parseGateStatus(result.body);
  if (!status) {
    return NextResponse.json({ error: "bad_gateway" }, { status: 502 });
  }
  return NextResponse.json(status);
}
