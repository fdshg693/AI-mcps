import { load } from "js-yaml";

export class YamlDocError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "YamlDocError";
  }
}

/** パースでき、かつマッピングである YAML だけを通す。 */
export function assertYamlMapping(text: string): void {
  if (text.trim() === "") {
    throw new YamlDocError("empty");
  }
  let doc: unknown;
  try {
    doc = load(text);
  } catch {
    throw new YamlDocError("parse");
  }
  if (doc === null || typeof doc !== "object" || Array.isArray(doc)) {
    throw new YamlDocError("not a mapping");
  }
}
