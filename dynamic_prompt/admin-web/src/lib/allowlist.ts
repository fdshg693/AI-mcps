/** 管理者は `ADMIN_EMAIL` 1 人。空なら誰も入れない。比較は小文字。リストには分割しない。 */
export function isAdminEmail(email: string | null | undefined, adminEmailRaw: string): boolean {
  const admin = adminEmailRaw.trim().toLowerCase();
  if (!admin || !email) return false;
  return email.trim().toLowerCase() === admin;
}

/** セッションに載せる管理者メール。管理者でなければ null。 */
export function adminSessionEmail(
  email: string | null | undefined,
  adminEmailRaw: string,
): string | null {
  if (!isAdminEmail(email, adminEmailRaw)) return null;
  return email!.trim().toLowerCase();
}

/** Google サインイン。`email_verified === false` は拒否。未設定はメールの一致だけを見る。 */
export function canSignIn(
  email: string | null | undefined,
  emailVerified: unknown,
  adminEmailRaw: string,
): boolean {
  if (emailVerified === false) return false;
  return isAdminEmail(email, adminEmailRaw);
}
