export const VOCAB_STATUSES = ["unlearned", "wrong", "memory_test"] as const;

export type VocabStatus = (typeof VOCAB_STATUSES)[number];

export const STATUS_LABEL: Record<VocabStatus, string> = {
  unlearned: "未学習",
  wrong: "要練習",
  memory_test: "復習待ち",
};

export type VocabRecord = {
  id: string;
  lang: string;
  word: string;
  context: string | null;
  status: VocabStatus | "other";
  reviewedAt: string | null;
  createdAt: string | null;
  owner: string;
};

export function isVocabStatus(value: string): value is VocabStatus {
  return (VOCAB_STATUSES as readonly string[]).includes(value);
}
