import { ConfigPathError, ROOT_CONFIGS, resolveConfigPath } from "./config-path";

const UNDELETABLE = new Set<string>([...ROOT_CONFIGS, "languages/_default.yaml"]);

export type ValidateRequest = { path: string; content: string } | { path: string; delete: true };

export type ValidateResult = { ok: true } | { ok: false; status: 400 | 502; errors: string[] };

export type SaveDeps = {
  write: (relativePath: string, text: string) => Promise<void>;
  remove: (relativePath: string) => Promise<void>;
  reload: (email: string) => Promise<boolean>;
  validate: (request: ValidateRequest) => Promise<ValidateResult>;
};

export type SaveResult =
  | { ok: true; reloadOk: boolean }
  | { ok: false; status: 400; error: "invalid path" | "content required" }
  | { ok: false; status: 400 | 502; errors: string[] };

/** 直下 3 ファイルと `languages/_default.yaml` 以外を消せる。 */
export function canDeleteConfig(relativePath: string): boolean {
  return !UNDELETABLE.has(relativePath);
}

function resolveRelative(segments: string[]): { relative: string } | { error: SaveResult } {
  try {
    return { relative: resolveConfigPath(segments) };
  } catch (err) {
    if (err instanceof ConfigPathError) {
      return { error: { ok: false, status: 400, error: "invalid path" } };
    }
    throw err;
  }
}

async function applyValidated(
  email: string,
  request: ValidateRequest,
  deps: SaveDeps,
  mutate: () => Promise<void>,
): Promise<SaveResult> {
  const verdict = await deps.validate(request);
  if (!verdict.ok) {
    return {
      ok: false,
      status: verdict.status,
      errors: verdict.errors.length > 0 ? verdict.errors : ["検証に失敗しました"],
    };
  }
  await mutate();
  const reloadOk = await deps.reload(email);
  return { ok: true, reloadOk };
}

/**
 * パスを確かめてから検証し、合格したときだけ書く。その後に reload する。
 * reload が失敗しても保存結果は成功のまま返す。検証が不合格、または届かないときは書かない。
 */
export async function saveConfigText(
  segments: string[],
  content: unknown,
  email: string,
  deps: SaveDeps,
): Promise<SaveResult> {
  const resolved = resolveRelative(segments);
  if ("error" in resolved) return resolved.error;
  if (typeof content !== "string") {
    return { ok: false, status: 400, error: "content required" };
  }
  const text = content;
  return applyValidated(email, { path: resolved.relative, content: text }, deps, () =>
    deps.write(resolved.relative, text),
  );
}

/**
 * パスを確かめてから検証し、合格したときだけ消す。その後に reload する。
 * 直下 3 ファイルと `languages/_default.yaml` は検証も削除も呼ばない。
 */
export async function deleteConfigText(
  segments: string[],
  email: string,
  deps: SaveDeps,
): Promise<SaveResult> {
  const resolved = resolveRelative(segments);
  if ("error" in resolved) return resolved.error;
  if (!canDeleteConfig(resolved.relative)) {
    return { ok: false, status: 400, errors: [`${resolved.relative}: 削除できません`] };
  }
  return applyValidated(email, { path: resolved.relative, delete: true }, deps, () =>
    deps.remove(resolved.relative),
  );
}
