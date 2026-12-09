import { createRemoteJWKSet, jwtVerify, type JWTVerifyGetKey } from "jose";
import { encode } from "next-auth/jwt";

/** IAP が付ける署名付きヘッダー。署名の無い `x-goog-authenticated-user-email` は読まない。 */
export const IAP_ASSERTION_HEADER = "x-goog-iap-jwt-assertion";

export const IAP_ISSUER = "https://cloud.google.com/iap";

const IAP_JWKS = createRemoteJWKSet(new URL("https://www.gstatic.com/iap/verify/public_key-jwk"));

/** Auth.js のセッション JWT と同じ 30 日。1 枚のクッキーに収まる大きさにする。 */
export const SESSION_MAX_AGE = 30 * 24 * 60 * 60;
const SESSION_COOKIE_LIMIT = 3936;

export function iapAssertion(headers: { get(name: string): string | null }): string | null {
  const value = headers.get(IAP_ASSERTION_HEADER);
  if (!value || value.trim() === "") return null;
  return value;
}

/**
 * IAP JWT の `email`。ES256、`iss`、`aud` を検証してから返す。
 * `audience` が空、または検証に失敗したら null。鍵の取得は検証が必要なときだけ。
 */
export async function emailFromIapJwt(
  assertion: string,
  audience: string,
  keys: JWTVerifyGetKey = IAP_JWKS,
): Promise<string | null> {
  const expected = audience.trim();
  if (!assertion.trim() || !expected) return null;
  try {
    const { payload, protectedHeader } = await jwtVerify(assertion, keys, {
      issuer: IAP_ISSUER,
      audience: expected,
      algorithms: ["ES256"],
    });
    if (protectedHeader.alg !== "ES256") return null;
    const email = payload.email;
    if (typeof email !== "string" || email.trim() === "") return null;
    return email.trim();
  } catch {
    return null;
  }
}

/** `NEXTAUTH_URL` が https のとき、Auth.js と同じ `__Secure-` 付きの名前にする。 */
export function sessionCookieName(authUrl: string): string {
  let secure = false;
  try {
    secure = new URL(authUrl).protocol === "https:";
  } catch {
    secure = false;
  }
  return `${secure ? "__Secure-" : ""}authjs.session-token`;
}

/** 管理画面のセッションクッキー。salt はクッキー名（Auth.js が復号するときと同じ）。 */
export async function encodeAdminSession(email: string, secret: string, authUrl: string): Promise<string> {
  const normalized = email.trim().toLowerCase();
  const salt = sessionCookieName(authUrl);
  const token = await encode({
    token: { email: normalized, sub: normalized },
    secret,
    salt,
    maxAge: SESSION_MAX_AGE,
  });
  if (token.length > SESSION_COOKIE_LIMIT) {
    throw new Error("admin session cookie exceeds a single cookie");
  }
  return token;
}
