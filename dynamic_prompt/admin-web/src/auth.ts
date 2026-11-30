import NextAuth from "next-auth";
import Google from "next-auth/providers/google";

import { getEnv } from "@/env";
import { canSignIn } from "@/lib/allowlist";

const env = getEnv();

export const { handlers, auth, signIn, signOut } = NextAuth({
  secret: env.NEXTAUTH_SECRET,
  trustHost: true,
  session: { strategy: "jwt" },
  pages: {
    signIn: "/login",
    error: "/login",
  },
  providers: [
    Google({
      clientId: env.GOOGLE_CLIENT_ID,
      clientSecret: env.GOOGLE_CLIENT_SECRET,
    }),
  ],
  callbacks: {
    async signIn({ profile, user }) {
      const email =
        (typeof profile?.email === "string" && profile.email) ||
        (typeof user?.email === "string" && user.email) ||
        null;
      return canSignIn(email, profile?.email_verified, getEnv().ALLOWED_EMAILS);
    },
    async jwt({ token, profile }) {
      if (typeof profile?.email === "string") {
        token.email = profile.email.toLowerCase();
      }
      return token;
    },
    async session({ session, token }) {
      if (session.user && typeof token.email === "string") {
        session.user.email = token.email;
      }
      return session;
    },
  },
});
