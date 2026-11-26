export const ROOT_CONFIGS = ["user_config.yaml", "app_config.yaml", "instructions.yaml"] as const;

const LANGUAGE_FILE = /^[A-Za-z0-9_][A-Za-z0-9._-]*\.yaml$/;

export class ConfigPathError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ConfigPathError";
  }
}

/**
 * 許可するのは直下の 3 ファイルと `languages/*.yaml` だけ。
 * `..` や区切り文字を含むセグメントは拒否する。
 */
export function resolveConfigPath(segments: string[]): string {
  if (segments.length === 0) {
    throw new ConfigPathError("empty");
  }
  if (
    segments.some(
      (segment) =>
        segment.length === 0 ||
        segment === "." ||
        segment === ".." ||
        segment.includes("/") ||
        segment.includes("\\") ||
        segment.includes("\0"),
    )
  ) {
    throw new ConfigPathError("rejected");
  }
  const relative = segments.join("/");
  if (relative.includes("..")) {
    throw new ConfigPathError("rejected");
  }
  if ((ROOT_CONFIGS as readonly string[]).includes(relative)) {
    return relative;
  }
  if (segments.length === 2 && segments[0] === "languages" && LANGUAGE_FILE.test(segments[1])) {
    return relative;
  }
  throw new ConfigPathError("not allowed");
}
