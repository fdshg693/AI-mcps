import { NextResponse } from "next/server";

import { auth } from "@/auth";
import { getEnv } from "@/env";
import { isAdminEmail } from "@/lib/allowlist";
import {
  emailFromIapJwt,
  encodeAdminSession,
  iapAssertion,
  SESSION_MAX_AGE,
  sessionCookieName,
} from "@/lib/iap-jwt";

function deny(pathname: string) {
  if (pathname.startsWith("/api/")) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return new NextResponse("Forbidden", { status: 403 });
}

export const proxy = auth(async (req) => {
  const env = getEnv();
  const pathname = req.nextUrl.pathname;
  const assertion = iapAssertion(req.headers);
  if (assertion) {
    const email = await emailFromIapJwt(assertion, env.IAP_AUDIENCE);
    if (!email || !isAdminEmail(email, env.ADMIN_EMAIL)) {
      return deny(pathname);
    }
    const normalized = email.trim().toLowerCase();
    const current = req.auth?.user?.email?.trim().toLowerCase() ?? "";
    if (current === normalized) {
      if (pathname === "/login") {
        return NextResponse.redirect(new URL("/dashboard", req.nextUrl.origin));
      }
      return NextResponse.next();
    }
    // 画面の auth() は届いたクッキーしか見ない。付けたセッションは次のリクエストで読む。
    const dest = pathname === "/login" ? new URL("/dashboard", req.nextUrl.origin) : req.nextUrl;
    const response = NextResponse.redirect(dest);
    const name = sessionCookieName(env.NEXTAUTH_URL);
    response.cookies.set(name, await encodeAdminSession(normalized, env.NEXTAUTH_SECRET, env.NEXTAUTH_URL), {
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      secure: name.startsWith("__Secure-"),
      maxAge: SESSION_MAX_AGE,
    });
    return response;
  }

  if (isAdminEmail(req.auth?.user?.email, env.ADMIN_EMAIL)) {
    return NextResponse.next();
  }
  if (pathname === "/login") {
    return NextResponse.next();
  }
  if (pathname.startsWith("/api/")) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }
  return NextResponse.redirect(new URL("/login", req.nextUrl.origin));
});

export const config = {
  matcher: ["/((?!api/auth|_next/static|_next/image|favicon.ico).*)"],
};
