import { getEnv } from "@/env";
import { openFirestore } from "@/lib/firestore";
import {
  errorCode,
  parseGateStatus,
  quizRowsFromDocs,
  type GateStatus,
  type QuizRow,
} from "@/lib/quiz-gate-format";

const ADMIN_PATH = {
  state: "/admin/api/quiz-gate",
  password: "/admin/api/quiz-gate/password",
  revoke: "/admin/api/quiz-gate/revoke",
  link: "/admin/api/quiz-gate/links",
  linkRevoke: "/admin/api/quiz-gate/links/revoke",
} as const;

export type QuizGateAction = keyof typeof ADMIN_PATH;

export type ProxyEnv = {
  MCP_SERVICE_URL: string;
  MCP_ADMIN_TOKEN: string;
};

type FetchImpl = (input: string, init?: RequestInit) => Promise<Response>;

export type ProxyOptions = {
  email: string;
  body?: unknown;
  env?: ProxyEnv;
  fetchImpl?: FetchImpl;
};

export type ProxyResult = { status: number; body: unknown };

/** 書き込みも状態取得も MCP の管理 API だけ。ブラウザへトークンは渡さない。 */
export async function proxyQuizGate(action: QuizGateAction, options: ProxyOptions): Promise<ProxyResult> {
  const env = options.env ?? {
    MCP_SERVICE_URL: getEnv().MCP_SERVICE_URL,
    MCP_ADMIN_TOKEN: getEnv().MCP_ADMIN_TOKEN,
  };
  const method = action === "state" ? "GET" : "POST";
  const headers: Record<string, string> = {
    Authorization: `Bearer ${env.MCP_ADMIN_TOKEN}`,
    "X-User-Email": options.email,
  };
  if (method === "POST") headers["content-type"] = "application/json";
  const fetchImpl = options.fetchImpl ?? fetch;
  const url = `${env.MCP_SERVICE_URL.replace(/\/$/, "")}${ADMIN_PATH[action]}`;
  try {
    const response = await fetchImpl(url, {
      method,
      headers,
      body: method === "POST" ? JSON.stringify(options.body ?? {}) : undefined,
      signal: AbortSignal.timeout(10_000),
    });
    const text = await response.text();
    let body: unknown = {};
    if (text) {
      try {
        body = JSON.parse(text) as unknown;
      } catch {
        console.error(`quiz-gate ${action} returned non-json: ${response.status}`);
        return { status: 502, body: { error: "bad_gateway" } };
      }
    }
    if (!response.ok) {
      console.error(`quiz-gate ${action} failed: ${response.status} ${errorCode(body) ?? ""}`);
    }
    return { status: response.status, body };
  } catch (err) {
    console.error(`quiz-gate ${action} request failed`, err instanceof Error ? err.name : "error");
    return { status: 502, body: { error: "mcp_unreachable" } };
  }
}

export async function getGateStatus(email: string, options?: Omit<ProxyOptions, "email" | "body">): Promise<GateStatus> {
  const result = await proxyQuizGate("state", { email, ...options });
  if (result.status !== 200) {
    throw new Error(errorCode(result.body) ?? "gate_status_failed");
  }
  const status = parseGateStatus(result.body);
  if (!status) throw new Error("bad_gateway");
  return status;
}

/** 一覧は Firestore を直接読む。`where` は重ねない。ハッシュは返さない。 */
export async function listQuizzes(): Promise<QuizRow[]> {
  const db = openFirestore();
  const [sessions, keys] = await Promise.all([
    db.collection("quiz_sessions").get(),
    db.collection("quiz_temp_keys").get(),
  ]);
  return quizRowsFromDocs(
    sessions.docs.map((doc) => ({ id: doc.id, data: doc.data() })),
    keys.docs.map((doc) => ({ id: doc.id, data: doc.data() })),
  );
}
