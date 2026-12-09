import { NextResponse } from "next/server";

import { proxyQuizGate } from "@/lib/quiz-gate";
import { parseGateStatuses, publicError } from "@/lib/quiz-gate-format";

import { requireEmail } from "./guard";

export async function GET() {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const result = await proxyQuizGate("state", { email });
  if (result.status !== 200) {
    return NextResponse.json(publicError(result.body), { status: result.status });
  }
  const statuses = parseGateStatuses(result.body);
  if (!statuses) {
    return NextResponse.json({ error: "bad_gateway" }, { status: 502 });
  }
  return NextResponse.json(statuses);
}
