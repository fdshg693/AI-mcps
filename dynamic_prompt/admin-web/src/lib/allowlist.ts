/** 許可リストは小文字一致。空なら全員拒否する。 */
export function isAllowedEmail(email: string | null | undefined, allowlistRaw: string): boolean {
  if (!email) return false;
  const allowed = new Set(
    allowlistRaw
      .split(",")
      .map((item) => item.trim().toLowerCase())
      .filter((item) => item.length > 0),
  );
  if (allowed.size === 0) return false;
  return allowed.has(email.trim().toLowerCase());
}

/** `email_verified === false` は拒否。未設定は許可リストだけを見る。 */
export function canSignIn(
  email: string | null | undefined,
  emailVerified: unknown,
  allowlistRaw: string,
): boolean {
  if (emailVerified === false) return false;
  return isAllowedEmail(email, allowlistRaw);
}
