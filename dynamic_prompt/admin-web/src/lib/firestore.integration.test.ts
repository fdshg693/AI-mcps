import assert from "node:assert/strict";
import { describe, it } from "node:test";

const PROJECT = "dynamic-prompt-mcp-test";
const DOC_ID = "en__zz_admin_web_probe";

async function emulatorIsUp(): Promise<boolean> {
  try {
    const response = await fetch("http://127.0.0.1:8085/", { signal: AbortSignal.timeout(1000) });
    return response.ok;
  } catch {
    return false;
  }
}

describe("vocab against the firestore emulator", () => {
  it("updates status and context without rewriting created_at", async (t) => {
    if (!(await emulatorIsUp())) {
      t.skip("firestore emulator is not running on 127.0.0.1:8085");
      return;
    }
    process.env.FIRESTORE_EMULATOR_HOST = "127.0.0.1:8085";
    process.env.GOOGLE_CLOUD_PROJECT = PROJECT;
    process.env.NEXTAUTH_URL = "http://localhost:3000";
    process.env.NEXTAUTH_SECRET = "local-dev-secret-16";
    process.env.GOOGLE_CLIENT_ID = "local-client";
    process.env.GOOGLE_CLIENT_SECRET = "local-secret";
    process.env.ALLOWED_EMAILS = "a@example.com";
    process.env.MCP_SERVICE_URL = "http://127.0.0.1:8080";
    process.env.MCP_ADMIN_TOKEN = "local-admin-token";
    process.env.PROMPTS_BUCKET = "local-prompts";
    process.env.PROMPTS_PREFIX = "prompts";

    const { initializeApp, getApps } = await import("firebase-admin/app");
    const { getFirestore } = await import("firebase-admin/firestore");
    if (getApps().length === 0) {
      initializeApp({ projectId: PROJECT });
    }
    const createdAt = new Date(Date.UTC(2020, 0, 2, 3, 4, 5));
    const db = getFirestore();
    const ref = db.collection("unknown_words").doc(DOC_ID);
    await ref.set({
      lang: "en",
      word: "zz_admin_web_probe",
      context: "before",
      status: "unlearned",
      reviewed_at: null,
      created_at: createdAt,
    });

    const { updateVocab, deleteVocab, listVocab } = await import("./firestore");
    const updated = await updateVocab(DOC_ID, { status: "wrong", context: "after" });
    assert.ok(updated);
    assert.equal(updated.status, "wrong");
    assert.equal(updated.context, "after");
    assert.equal(updated.createdAt, "2020-01-02 03:04:05");

    const raw = await ref.get();
    const stored = raw.data();
    assert.equal(stored?.status, "wrong");
    assert.equal(stored?.context, "after");
    assert.equal(stored?.reviewed_at ?? null, null);
    const storedCreated = stored?.created_at?.toDate?.() as Date | undefined;
    assert.equal(storedCreated?.toISOString(), createdAt.toISOString());

    const listed = await listVocab({ lang: "en", status: "wrong" });
    assert.ok(listed.some((row) => row.id === DOC_ID));

    assert.equal(await deleteVocab(DOC_ID), true);
    assert.equal((await ref.get()).exists, false);
    assert.equal(await updateVocab(DOC_ID, { status: "unlearned" }), null);
  });
});
