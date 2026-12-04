import { z } from "zod";

import { getEnv } from "@/env";
import { isVocabStatus, type VocabRecord, type VocabStatus } from "@/lib/vocab-status";

const vocabItemSchema = z.object({
  id: z.string().min(1),
  lang: z.string(),
  word: z.string(),
  context: z.string().nullable(),
  status: z.string(),
  reviewed_at: z.string().nullable(),
  created_at: z.string().nullable(),
  owner: z.string(),
});

export type AdminClientOptions = {
  env?: { MCP_SERVICE_URL: string; MCP_ADMIN_TOKEN: string };
  fetchImpl?: (input: string, init?: RequestInit) => Promise<Response>;
};

export type VocabWriteResult = { status: 200; record: VocabRecord } | { status: number; error: string };

export type VocabDeleteResult = { status: 200 } | { status: number; error: string };

export type VocabStatusCounts = Record<VocabStatus | "other", number>;

function emptyToNull(value: string | null): string | null {
  if (value == null) return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function toRecord(item: z.infer<typeof vocabItemSchema>): VocabRecord {
  return {
    id: item.id,
    lang: item.lang,
    word: item.word,
    context: emptyToNull(item.context),
    status: isVocabStatus(item.status) ? item.status : "other",
    reviewedAt: emptyToNull(item.reviewed_at),
    createdAt: emptyToNull(item.created_at),
    owner: item.owner,
  };
}

/** 知っている列だけを残す。未知の status は `other`。形が違えば null。 */
export function parseVocabRecord(body: unknown): VocabRecord | null {
  const parsed = vocabItemSchema.safeParse(body);
  return parsed.success ? toRecord(parsed.data) : null;
}

export function parseVocabRecords(body: unknown): VocabRecord[] | null {
  const parsed = z.array(vocabItemSchema).safeParse(body);
  return parsed.success ? parsed.data.map(toRecord) : null;
}

function errorCode(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const error = (body as { error?: unknown }).error;
  return typeof error === "string" && error.trim() ? error : null;
}

async function adminFetch(
  email: string,
  path: string,
  init: { method: "GET" | "PATCH" | "DELETE"; body?: unknown },
  options?: AdminClientOptions,
): Promise<{ status: number; body: unknown }> {
  const env = options?.env ?? {
    MCP_SERVICE_URL: getEnv().MCP_SERVICE_URL,
    MCP_ADMIN_TOKEN: getEnv().MCP_ADMIN_TOKEN,
  };
  const headers: Record<string, string> = {
    Authorization: `Bearer ${env.MCP_ADMIN_TOKEN}`,
    "X-User-Email": email,
  };
  if (init.body !== undefined) headers["content-type"] = "application/json";
  const fetchImpl = options?.fetchImpl ?? fetch;
  const url = `${env.MCP_SERVICE_URL.replace(/\/$/, "")}${path}`;
  try {
    const response = await fetchImpl(url, {
      method: init.method,
      headers,
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      signal: AbortSignal.timeout(10_000),
    });
    const text = await response.text();
    let body: unknown = {};
    if (text) {
      try {
        body = JSON.parse(text) as unknown;
      } catch {
        console.error(`vocab ${init.method} ${path} returned non-json: ${response.status}`);
        return { status: 502, body: { error: "bad_gateway" } };
      }
    }
    if (!response.ok) {
      console.error(`vocab ${init.method} ${path} failed: ${response.status} ${errorCode(body) ?? ""}`);
    }
    return { status: response.status, body };
  } catch (err) {
    console.error(`vocab ${init.method} request failed`, err instanceof Error ? err.name : "error");
    return { status: 502, body: { error: "mcp_unreachable" } };
  }
}

function vocabPath(id: string): string {
  return `/admin/api/vocab/${encodeURIComponent(id)}`;
}

export function vocabErrorMessage(err: unknown): string {
  const code = err instanceof Error ? err.message : "";
  if (code === "bad_gateway") return "管理 API の応答を読めませんでした";
  if (code === "unauthorized") return "管理 API が拒否しました";
  return "管理 API に接続できません";
}

/** 一覧は管理 API。絞り込みの query は API に渡し、画面では数えない。 */
export async function listVocab(
  email: string,
  filter?: { lang?: string; status?: string },
  options?: AdminClientOptions,
): Promise<VocabRecord[]> {
  const params = new URLSearchParams();
  const lang = filter?.lang?.trim() ?? "";
  const status = filter?.status?.trim() ?? "";
  if (lang) params.set("lang", lang);
  if (status) params.set("status", status);
  const query = params.toString();
  const result = await adminFetch(email, `/admin/api/vocab${query ? `?${query}` : ""}`, { method: "GET" }, options);
  if (result.status !== 200) {
    throw new Error(errorCode(result.body) ?? "bad_gateway");
  }
  const rows = parseVocabRecords(result.body);
  if (!rows) throw new Error("bad_gateway");
  return rows;
}

export async function countByStatus(email: string, options?: AdminClientOptions): Promise<VocabStatusCounts> {
  const rows = await listVocab(email, undefined, options);
  const counts: VocabStatusCounts = {
    unlearned: 0,
    wrong: 0,
    memory_test: 0,
    other: 0,
  };
  for (const row of rows) {
    counts[row.status] += 1;
  }
  return counts;
}

export async function updateVocab(
  email: string,
  id: string,
  patch: { status?: VocabStatus; context?: string | null },
  options?: AdminClientOptions,
): Promise<VocabWriteResult> {
  const result = await adminFetch(email, vocabPath(id), { method: "PATCH", body: patch }, options);
  if (result.status !== 200) {
    return { status: result.status, error: errorCode(result.body) ?? "request_failed" };
  }
  const record = parseVocabRecord(result.body);
  if (!record) return { status: 502, error: "bad_gateway" };
  return { status: 200, record };
}

export async function deleteVocab(
  email: string,
  id: string,
  options?: AdminClientOptions,
): Promise<VocabDeleteResult> {
  const result = await adminFetch(email, vocabPath(id), { method: "DELETE" }, options);
  if (result.status !== 200) {
    return { status: result.status, error: errorCode(result.body) ?? "request_failed" };
  }
  return { status: 200 };
}
