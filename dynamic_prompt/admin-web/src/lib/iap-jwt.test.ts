import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  createLocalJWKSet,
  exportJWK,
  generateKeyPair,
  SignJWT,
  type JWTVerifyGetKey,
} from "jose";
import { decode } from "next-auth/jwt";

import {
  emailFromIapJwt,
  encodeAdminSession,
  iapAssertion,
  IAP_ISSUER,
  sessionCookieName,
} from "./iap-jwt";

const AUDIENCE = "/projects/123/locations/asia-northeast1/services/dynamic-prompt-admin";
const SECRET = "0123456789abcdef0123456789abcdef";

async function es256Keys(): Promise<{ privateKey: CryptoKey; keys: JWTVerifyGetKey }> {
  const { publicKey, privateKey } = await generateKeyPair("ES256", { extractable: true });
  const jwk = await exportJWK(publicKey);
  jwk.kid = "test-key";
  jwk.alg = "ES256";
  jwk.use = "sig";
  return { privateKey, keys: createLocalJWKSet({ keys: [jwk] }) };
}

async function sign(
  privateKey: CryptoKey,
  payload: Record<string, unknown>,
  overrides: { issuer?: string; audience?: string; alg?: string } = {},
): Promise<string> {
  return new SignJWT(payload)
    .setProtectedHeader({ alg: overrides.alg ?? "ES256", kid: "test-key" })
    .setIssuer(overrides.issuer ?? IAP_ISSUER)
    .setAudience(overrides.audience ?? AUDIENCE)
    .setIssuedAt()
    .setExpirationTime("2m")
    .sign(privateKey);
}

describe("iapAssertion", () => {
  it("reads only the signed IAP header", () => {
    const headers = new Headers();
    headers.set("x-goog-authenticated-user-email", "accounts.google.com:a@example.com");
    assert.equal(iapAssertion(headers), null);
    headers.set("x-goog-iap-jwt-assertion", "signed-token");
    assert.equal(iapAssertion(headers), "signed-token");
  });
});

describe("emailFromIapJwt", () => {
  it("returns the email when the signature, issuer, and audience match", async () => {
    const { privateKey, keys } = await es256Keys();
    const token = await sign(privateKey, { email: "Admin@Example.com", sub: "sub" });
    assert.equal(await emailFromIapJwt(token, AUDIENCE, keys), "Admin@Example.com");
  });

  it("rejects a wrong audience, issuer, algorithm, or missing email", async () => {
    const { privateKey, keys } = await es256Keys();
    const ok = await sign(privateKey, { email: "a@example.com" });
    assert.equal(await emailFromIapJwt(ok, "/projects/999/locations/x/services/other", keys), null);
    assert.equal(
      await emailFromIapJwt(await sign(privateKey, { email: "a@example.com" }, { issuer: "https://evil.example" }), AUDIENCE, keys),
      null,
    );
    assert.equal(await emailFromIapJwt(await sign(privateKey, { sub: "sub" }), AUDIENCE, keys), null);
    assert.equal(await emailFromIapJwt(await sign(privateKey, { email: "  " }), AUDIENCE, keys), null);

    const rsa = await generateKeyPair("RS256", { extractable: true });
    const rsaJwk = await exportJWK(rsa.publicKey);
    rsaJwk.kid = "test-key";
    rsaJwk.alg = "RS256";
    rsaJwk.use = "sig";
    const rsaToken = await new SignJWT({ email: "a@example.com" })
      .setProtectedHeader({ alg: "RS256", kid: "test-key" })
      .setIssuer(IAP_ISSUER)
      .setAudience(AUDIENCE)
      .setIssuedAt()
      .setExpirationTime("2m")
      .sign(rsa.privateKey);
    assert.equal(await emailFromIapJwt(rsaToken, AUDIENCE, createLocalJWKSet({ keys: [rsaJwk] })), null);
  });

  it("does not fetch keys when the audience is empty", async () => {
    const keys = (() => {
      throw new Error("keys should not be read");
    }) as JWTVerifyGetKey;
    assert.equal(await emailFromIapJwt("header.payload.sig", "  ", keys), null);
  });
});

describe("encodeAdminSession", () => {
  it("round-trips the admin email with the Auth.js cookie salt", async () => {
    const authUrl = "http://localhost:3000";
    const token = await encodeAdminSession("A@Example.com", SECRET, authUrl);
    const payload = await decode({ token, secret: SECRET, salt: sessionCookieName(authUrl) });
    assert.equal(payload?.email, "a@example.com");
    assert.equal(sessionCookieName("https://admin.example.run.app"), "__Secure-authjs.session-token");
    assert.equal(sessionCookieName(authUrl), "authjs.session-token");
  });
});
