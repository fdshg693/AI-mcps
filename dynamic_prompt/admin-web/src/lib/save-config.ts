import { ConfigPathError, resolveConfigPath } from "./config-path";
import { YamlDocError, assertYamlMapping } from "./yaml-doc";

export type SaveDeps = {
  write: (relativePath: string, text: string) => Promise<void>;
  reload: (email: string) => Promise<boolean>;
};

export type SaveResult =
  | { ok: true; reloadOk: boolean }
  | { ok: false; status: 400; error: "invalid path" | "invalid yaml" | "content required" };

/**
 * パスと YAML を確かめてから書き、その後に reload する。
 * reload が失敗しても保存結果は成功のまま返す。
 */
export async function saveConfigText(
  segments: string[],
  content: unknown,
  email: string,
  deps: SaveDeps,
): Promise<SaveResult> {
  let relative: string;
  try {
    relative = resolveConfigPath(segments);
  } catch (err) {
    if (err instanceof ConfigPathError) {
      return { ok: false, status: 400, error: "invalid path" };
    }
    throw err;
  }
  if (typeof content !== "string") {
    return { ok: false, status: 400, error: "content required" };
  }
  try {
    assertYamlMapping(content);
  } catch (err) {
    if (err instanceof YamlDocError) {
      return { ok: false, status: 400, error: "invalid yaml" };
    }
    throw err;
  }
  await deps.write(relative, content);
  const reloadOk = await deps.reload(email);
  return { ok: true, reloadOk };
}
