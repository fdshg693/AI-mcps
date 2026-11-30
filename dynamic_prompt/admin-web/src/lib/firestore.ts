import { getApps, initializeApp } from "firebase-admin/app";
import { getFirestore, type Firestore } from "firebase-admin/firestore";

import { getEnv } from "@/env";
import { assertSafeFirestoreTarget, formatTimestamp } from "@/lib/firestore-format";
import { isVocabStatus, type VocabRecord, type VocabStatus } from "@/lib/vocab-status";

const COLLECTION = "unknown_words";

export class VocabIdError extends Error {
  constructor() {
    super("invalid vocab id");
    this.name = "VocabIdError";
  }
}

export function assertVocabId(id: string): string {
  if (id.length === 0 || id.includes("/") || id.includes("\\") || id.includes("..") || id.includes("\0")) {
    throw new VocabIdError();
  }
  return id;
}

/** 開発サーバのエミュレータ検査を通した Firestore。語彙とクイズ一覧が共有する。 */
export function openFirestore(): Firestore {
  const env = getEnv();
  assertSafeFirestoreTarget(process.env.NODE_ENV, env.FIRESTORE_EMULATOR_HOST ?? process.env.FIRESTORE_EMULATOR_HOST);
  if (getApps().length === 0) {
    initializeApp({ projectId: env.GOOGLE_CLOUD_PROJECT });
  }
  return getFirestore();
}

function database(): Firestore {
  return openFirestore();
}

function asRecord(id: string, data: Record<string, unknown>): VocabRecord {
  const statusValue = data.status;
  const status: VocabRecord["status"] =
    typeof statusValue === "string" && isVocabStatus(statusValue) ? statusValue : "other";
  return {
    id,
    lang: typeof data.lang === "string" ? data.lang : "",
    word: typeof data.word === "string" ? data.word : "",
    context: typeof data.context === "string" ? data.context : null,
    status,
    reviewedAt: formatTimestamp(data.reviewed_at),
    createdAt: formatTimestamp(data.created_at),
  };
}

/** コレクションを全件読んでから絞り込む。複合クエリは投げない。 */
export async function listVocab(filter?: { lang?: string; status?: string }): Promise<VocabRecord[]> {
  const snapshot = await database().collection(COLLECTION).get();
  const lang = filter?.lang?.trim().toLowerCase() ?? "";
  const status = filter?.status?.trim() ?? "";
  const rows: VocabRecord[] = [];
  for (const doc of snapshot.docs) {
    const row = asRecord(doc.id, doc.data());
    if (lang && row.lang.toLowerCase() !== lang) continue;
    if (status && row.status !== status) continue;
    rows.push(row);
  }
  rows.sort((a, b) => a.lang.localeCompare(b.lang) || a.word.localeCompare(b.word));
  return rows;
}

export async function countByStatus(): Promise<Record<VocabStatus | "other", number>> {
  const rows = await listVocab();
  const counts: Record<VocabStatus | "other", number> = {
    unlearned: 0,
    wrong: 0,
    memory_test: 0,
    other: 0,
  };
  for (const row of rows) {
    counts[row.status] += 1;
  }
  return counts;
}

export type VocabPatch = {
  status?: VocabStatus;
  context?: string | null;
};

/** `status` と `context` だけを更新する。`created_at` は書き直さない。 */
export async function updateVocab(id: string, patch: VocabPatch): Promise<VocabRecord | null> {
  const docId = assertVocabId(id);
  const ref = database().collection(COLLECTION).doc(docId);
  const snap = await ref.get();
  if (!snap.exists) return null;
  const update: Record<string, unknown> = {};
  if (patch.status !== undefined) update.status = patch.status;
  if (patch.context !== undefined) update.context = patch.context === "" ? null : patch.context;
  if (Object.keys(update).length === 0) {
    throw new Error("empty patch");
  }
  await ref.update(update);
  const next = await ref.get();
  return asRecord(next.id, next.data() ?? {});
}

export async function deleteVocab(id: string): Promise<boolean> {
  const docId = assertVocabId(id);
  const ref = database().collection(COLLECTION).doc(docId);
  const snap = await ref.get();
  if (!snap.exists) return false;
  await ref.delete();
  return true;
}
