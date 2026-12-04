import { z } from "zod";

const trimmed = (value: unknown) => (typeof value === "string" ? value.trim() : value);

const optionalText = z.preprocess(trimmed, z.string().optional());

const schema = z.object({
  NEXTAUTH_URL: z.preprocess(trimmed, z.url()),
  NEXTAUTH_SECRET: z.preprocess(trimmed, z.string().min(16)),
  GOOGLE_CLIENT_ID: z.preprocess(trimmed, z.string().min(1)),
  GOOGLE_CLIENT_SECRET: z.preprocess(trimmed, z.string().min(1)),
  ADMIN_EMAIL: z.preprocess(trimmed, z.string().optional().default("")),
  // 本番の IAP JWT の aud。手元は空。空のまま JWT が来たら拒否する。
  IAP_AUDIENCE: z.preprocess(trimmed, z.string().optional().default("")),
  MCP_SERVICE_URL: z.preprocess(trimmed, z.url()),
  MCP_ADMIN_TOKEN: z.preprocess(trimmed, z.string().min(1)),
  GOOGLE_CLOUD_PROJECT: z.preprocess(trimmed, z.string().min(1)),
  PROMPTS_BUCKET: z.preprocess(trimmed, z.string().min(1)),
  PROMPTS_PREFIX: z.preprocess(trimmed, z.string().optional().default("prompts")),
  // ダッシュボードの接続先。イメージビルド時の terraform output。無くても起動する。
  SERVICE_URL: optionalText,
  MCP_ENDPOINT: optionalText,
  ADMIN_SERVICE_URL: optionalText,
  IMAGE_REPO: optionalText,
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

/** 最初の利用時に検証する。失敗したらキャッシュせず、次の呼び出しでやり直す。 */
export function getEnv(): Env {
  if (cached) return cached;
  const parsed = schema.parse(process.env);
  process.env.AUTH_SECRET = parsed.NEXTAUTH_SECRET;
  process.env.AUTH_URL = parsed.NEXTAUTH_URL;
  process.env.NEXTAUTH_SECRET = parsed.NEXTAUTH_SECRET;
  process.env.NEXTAUTH_URL = parsed.NEXTAUTH_URL;
  cached = parsed;
  return parsed;
}
