import { Storage } from "@google-cloud/storage";

import { getEnv } from "@/env";

let storage: Storage | undefined;

function client(): Storage {
  if (!storage) {
    storage = new Storage({ projectId: getEnv().GOOGLE_CLOUD_PROJECT });
  }
  return storage;
}

function prefix(): string {
  return getEnv().PROMPTS_PREFIX.replace(/^\/+|\/+$/g, "");
}

export function objectPath(relativePath: string): string {
  const root = prefix();
  return root ? `${root}/${relativePath}` : relativePath;
}

export class ConfigNotFoundError extends Error {
  constructor(relativePath: string) {
    super(relativePath);
    this.name = "ConfigNotFoundError";
  }
}

export async function readConfig(relativePath: string): Promise<string> {
  const file = client().bucket(getEnv().PROMPTS_BUCKET).file(objectPath(relativePath));
  const [exists] = await file.exists();
  if (!exists) throw new ConfigNotFoundError(relativePath);
  const [buf] = await file.download();
  return buf.toString("utf8");
}

export async function writeConfig(relativePath: string, text: string): Promise<void> {
  await client().bucket(getEnv().PROMPTS_BUCKET).file(objectPath(relativePath)).save(text, {
    contentType: "application/yaml",
    resumable: false,
  });
}

export async function deleteConfig(relativePath: string): Promise<void> {
  await client().bucket(getEnv().PROMPTS_BUCKET).file(objectPath(relativePath)).delete();
}

/** `languages/*.yaml` だけを返す。直下以外のオブジェクトは捨てる。 */
export async function listLanguageConfigs(): Promise<string[]> {
  const root = prefix();
  const listPrefix = root ? `${root}/languages/` : "languages/";
  const [files] = await client().bucket(getEnv().PROMPTS_BUCKET).getFiles({ prefix: listPrefix });
  const strip = root ? `${root}/` : "";
  const relative: string[] = [];
  for (const file of files) {
    const name = file.name.startsWith(strip) ? file.name.slice(strip.length) : file.name;
    if (!name.startsWith("languages/") || !name.endsWith(".yaml")) continue;
    if (name.slice("languages/".length).includes("/")) continue;
    relative.push(name);
  }
  return relative.sort();
}
