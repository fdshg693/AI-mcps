import { NextResponse } from "next/server";

import { proxyQuizGate } from "@/lib/quiz-gate";
import { parseIssuedLink, publicError, slugBody } from "@/lib/quiz-gate-format";

import { requireEmail } from "../guard";

export async function POST(request: Request) {
  const email = await requireEmail();
  if (email instanceof NextResponse) return email;
  const body: unknown = await request.json().catch(() => null);
  const slug = slugBody(body);
  if (!slug) {
    return NextResponse.json({ error: "slug_required" }, { status: 400 });
  }
  const result = await proxyQuizGate("link", { email, body: slug });
  if (result.status !== 200) {
    return NextResponse.json(publicError(result.body), { status: result.status });
  }
  const issued = parseIssuedLink(result.body);
  if (!issued) {
    return NextResponse.json({ error: "bad_gateway" }, { status: 502 });
  }
  return NextResponse.json(issued);
}
