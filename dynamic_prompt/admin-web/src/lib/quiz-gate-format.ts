import { z } from "zod";

/** 管理画面に出してよい、所有者 1 人分の資格情報。ハッシュと平文は持たない。 */
export const GATE_STATES = ["unset", "active", "revoked"] as const;

export type GateState = (typeof GATE_STATES)[number];

export type GateStatus = {
  owner: string;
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
  owner: string;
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
  owner: z.string(),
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

export function gateExplanation(state: GateState): string {
  switch (state) {
    case "unset":
      return "この所有者のパスワードは未設定です。公開 HTTP は、この所有者のクイズデータを返しません。設定すると、スラッグ付き URL は固定パスワードと一時キーの両方で開けます。";
    case "active":
      return "パスワードは設定済みです。更新しても失効しても、この所有者の世代だけが上がり、その人の発行済みクッキーは期限前に無効になります。パスワードは保存後に再表示しません。";
    case "revoked":
      return "パスワードは失効しています。公開 HTTP は、この所有者のクイズデータを返しません。新しいパスワードを設定すると、再び開けるようになります。";
  }
}

export function ownerLabel(owner: string): string {
  return owner || "（所有者なし）";
}

export function gateErrorMessage(code: string): string {
  switch (code) {
    case "owner_required":
      return "所有者のメールを指定してください";
    case "password_required":
      return "パスワードを入力してください";
    case "unauthorized":
      return "管理 API が拒否しました";
    case "slug_required":
      return "スラッグがありません";
    case "not_found":
      return "そのクイズはありません";
    case "gate_inactive":
      return "所有者のパスワードが設定済みのときだけリンクを発行できます";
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

/** 所有者メールは小文字。空文字は、メールの無い手元のプロセスの利用者。許可リストとは照合しない。 */
export function ownerBody(input: unknown): { owner: string } | null {
  if (!input || typeof input !== "object") return null;
  const owner = (input as { owner?: unknown }).owner;
  if (typeof owner !== "string") return null;
  return { owner: owner.trim().toLowerCase() };
}

export function passwordBody(input: unknown): { owner: string; password: string } | null {
  const owner = ownerBody(input);
  if (!owner) return null;
  const password = (input as { password?: unknown }).password;
  if (typeof password !== "string" || password.trim() === "") return null;
  return { owner: owner.owner, password: password.trim() };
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

/** 管理 API の全所有者の一覧。1 件でも形が違えば null。 */
export function parseGateStatuses(body: unknown): GateStatus[] | null {
  const parsed = z.array(gateStatusSchema).safeParse(body);
  return parsed.success ? parsed.data : null;
}

export function unsetGateStatus(owner: string): GateStatus {
  return { owner, state: "unset", generation: 0, updated_at: null, failure_count: 0, locked_until: null };
}

/** 資格情報のある所有者と、クイズの所有者の和。資格情報の無い所有者は未設定として並べる。 */
export function ownerStatuses(statuses: GateStatus[], owners: string[]): GateStatus[] {
  const byOwner = new Map(statuses.map((status) => [status.owner, status]));
  for (const owner of owners) {
    if (!byOwner.has(owner)) byOwner.set(owner, unsetGateStatus(owner));
  }
  return [...byOwner.values()].sort((a, b) => a.owner.localeCompare(b.owner));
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

const quizKeySchema = z.object({
  expires_at: z.string().nullable(),
  revoked: z.boolean(),
});

const quizItemSchema = z.object({
  id: z.union([z.string().min(1), z.number().int()]),
  lang: z.string(),
  title: z.string(),
  slug: z.string(),
  created_at: z.string().nullable(),
  owner: z.string(),
  keys: z.array(quizKeySchema),
});

function emptyToNull(value: string | null): string | null {
  if (value == null) return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

/**
 * 管理 API の一覧 JSON を画面用の行にする。
 * 知っている列だけを残し、ハッシュと正答はコピーしない。
 */
export function parseQuizRows(body: unknown): QuizRow[] | null {
  const parsed = z.array(quizItemSchema).safeParse(body);
  if (!parsed.success) return null;
  const rows: QuizRow[] = parsed.data.map((item) => {
    const keys: QuizKeyView[] = item.keys.map((key) => ({
      expiresAt: emptyToNull(key.expires_at),
      revoked: key.revoked,
    }));
    keys.sort((a, b) => (b.expiresAt ?? "").localeCompare(a.expiresAt ?? ""));
    return {
      id: String(item.id),
      lang: item.lang,
      title: item.title,
      slug: item.slug,
      createdAt: emptyToNull(item.created_at),
      owner: item.owner,
      keys,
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
