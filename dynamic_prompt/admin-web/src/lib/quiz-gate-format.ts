import { z } from "zod";

import { formatTimestamp } from "@/lib/firestore-format";

/** 管理画面に出してよい資格情報。ハッシュと平文は持たない。 */
export const GATE_STATES = ["unset", "active", "revoked"] as const;

export type GateState = (typeof GATE_STATES)[number];

export type GateStatus = {
  state: GateState;
  generation: number;
  updated_at: string | null;
  failure_count: number;
  locked_until: string | null;
};

export type QuizKeyView = {
  expiresAt: string | null;
  revoked: boolean;
};

export type QuizRow = {
  id: string;
  lang: string;
  title: string;
  slug: string;
  createdAt: string | null;
  keys: QuizKeyView[];
};

export type IssuedLink = {
  url: string;
  expires_at: string;
  slug: string;
};

export const GATE_STATE_LABEL: Record<GateState, string> = {
  unset: "未設定",
  active: "設定済み",
  revoked: "失効",
};

const gateStatusSchema = z.object({
  state: z.enum(GATE_STATES),
  generation: z.number().int().nonnegative(),
  updated_at: z.string().nullable(),
  failure_count: z.number().int().nonnegative(),
  locked_until: z.string().nullable(),
});

const issuedLinkSchema = z
  .object({
    url: z.string().min(1),
    expires_at: z.string().min(1),
    slug: z.string().min(1),
  })
  .refine((value) => value.url.startsWith("https://") || value.url.startsWith("http://"), {
    message: "url must be http(s)",
  });

const revokedLinkSchema = z.object({
  slug: z.string().min(1),
  revoked: z.number().int().nonnegative(),
});

export type DocLike = { id: string; data: Record<string, unknown> };

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function textTime(value: unknown): string | null {
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed.length > 0 ? trimmed : null;
  }
  return formatTimestamp(value);
}

export function gateExplanation(state: GateState): string {
  switch (state) {
    case "unset":
      return "パスワードは未設定です。公開 HTTP のクイズは、いまは認証なしで開けます。設定したあと、スラッグ付き URL は固定パスワードと一時キーの両方が必要になります。";
    case "active":
      return "パスワードは設定済みです。更新しても失効しても世代が上がり、発行済みのクッキーは期限前に無効になります。パスワードは保存後に再表示しません。";
    case "revoked":
      return "パスワードは失効しています。公開 HTTP はクイズデータを返しません。新しいパスワードを設定すると、再び開けるようになります。";
  }
}

export function gateErrorMessage(code: string): string {
  switch (code) {
    case "password_required":
      return "パスワードを入力してください";
    case "unauthorized":
      return "管理 API が拒否しました";
    case "slug_required":
      return "スラッグがありません";
    case "not_found":
      return "そのクイズはありません";
    case "gate_inactive":
      return "パスワードが設定済みのときだけリンクを発行できます";
    case "mcp_unreachable":
      return "管理 API に接続できません";
    case "bad_gateway":
      return "管理 API の応答を読めませんでした";
    default:
      return "操作できませんでした";
  }
}

export function errorCode(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const error = (body as { error?: unknown }).error;
  return typeof error === "string" && error.trim() ? error : null;
}

export function passwordBody(input: unknown): { password: string } | null {
  if (!input || typeof input !== "object") return null;
  const password = (input as { password?: unknown }).password;
  if (typeof password !== "string" || password.trim() === "") return null;
  return { password: password.trim() };
}

export function slugBody(input: unknown): { slug: string } | null {
  if (!input || typeof input !== "object") return null;
  const slug = (input as { slug?: unknown }).slug;
  if (typeof slug !== "string" || slug.trim() === "") return null;
  return { slug: slug.trim() };
}

/** 余分なフィールド（ハッシュなど）は落とす。形が違えば null。 */
export function parseGateStatus(body: unknown): GateStatus | null {
  const parsed = gateStatusSchema.safeParse(body);
  return parsed.success ? parsed.data : null;
}

export function parseIssuedLink(body: unknown): IssuedLink | null {
  const parsed = issuedLinkSchema.safeParse(body);
  return parsed.success ? parsed.data : null;
}

export function parseRevokedLink(body: unknown): { slug: string; revoked: number } | null {
  const parsed = revokedLinkSchema.safeParse(body);
  return parsed.success ? parsed.data : null;
}

export function publicError(body: unknown): { error: string } {
  return { error: errorCode(body) ?? "request_failed" };
}

/**
 * セッションと一時キーを全件受け取って、画面用の行にする。
 * `key_hash` や正答フィールドはコピーしない。複合クエリは呼び出し側で投げない。
 */
export function quizRowsFromDocs(sessions: DocLike[], keys: DocLike[]): QuizRow[] {
  const keysBySlug = new Map<string, QuizKeyView[]>();
  for (const key of keys) {
    const slug = text(key.data.slug);
    if (!slug) continue;
    const view: QuizKeyView = {
      expiresAt: textTime(key.data.expires_at),
      revoked: text(key.data.revoked_at).length > 0,
    };
    const list = keysBySlug.get(slug) ?? [];
    list.push(view);
    keysBySlug.set(slug, list);
  }

  const rows: QuizRow[] = sessions.map((session) => {
    const slug = text(session.data.slug);
    const keyViews = slug ? (keysBySlug.get(slug) ?? []) : [];
    keyViews.sort((a, b) => (b.expiresAt ?? "").localeCompare(a.expiresAt ?? ""));
    return {
      id: session.id,
      lang: text(session.data.lang),
      title: text(session.data.title),
      slug,
      createdAt: textTime(session.data.created_at),
      keys: keyViews,
    };
  });

  rows.sort(
    (a, b) =>
      (b.createdAt ?? "").localeCompare(a.createdAt ?? "") ||
      a.lang.localeCompare(b.lang) ||
      a.title.localeCompare(b.title),
  );
  return rows;
}
