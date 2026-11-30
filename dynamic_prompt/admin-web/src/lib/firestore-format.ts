/** 開発サーバはエミュレータ以外の Firestore を開かない。 */
export function assertSafeFirestoreTarget(
  nodeEnv: string | undefined,
  emulatorHost: string | undefined,
): void {
  if (emulatorHost) return;
  if (nodeEnv === "development") {
    throw new Error("開発サーバは FIRESTORE_EMULATOR_HOST が無いと Firestore を開きません");
  }
}

/** Firestore の Timestamp を Python 側と同じ `YYYY-MM-DD HH:MM:SS`（UTC）にする。 */
export function formatTimestamp(value: unknown): string | null {
  if (value == null) return null;
  let date: Date | null = null;
  if (value instanceof Date) {
    date = value;
  } else if (
    typeof value === "object" &&
    "toDate" in value &&
    typeof (value as { toDate: unknown }).toDate === "function"
  ) {
    date = (value as { toDate: () => Date }).toDate();
  }
  if (!date || Number.isNaN(date.getTime())) return null;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`;
}
