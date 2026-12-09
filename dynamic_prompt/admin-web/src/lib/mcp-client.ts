import { getEnv } from "@/env";

export type ValidateConfigBody = { path: string; content: string } | { path: string; delete: true };

export type ValidateConfigResult =
  | { ok: true }
  | { ok: false; status: 400 | 502; errors: string[] };

function failureMessages(body: unknown, status: number): string[] {
  if (body !== null && typeof body === "object") {
    const record = body as { errors?: unknown; error?: unknown };
    if (Array.isArray(record.errors)) {
      const errors = record.errors.filter((item): item is string => typeof item === "string" && item !== "");
      if (errors.length > 0) return errors;
    }
    if (typeof record.error === "string" && record.error !== "") return [record.error];
  }
  return [`検証に失敗しました (${status})`];
}

/**
 * 保存・削除の前の検証。2xx のときだけ合格。
 * 400 は理由の配列。届かないときとそれ以外の非 2xx は失敗で、成功にはしない。
 */
export async function requestValidateConfig(
  email: string | null,
  body: ValidateConfigBody,
): Promise<ValidateConfigResult> {
  const env = getEnv();
  const url = `${env.MCP_SERVICE_URL.replace(/\/$/, "")}/admin/api/validate-config`;
  const headers: Record<string, string> = {
    Authorization: `Bearer ${env.MCP_ADMIN_TOKEN}`,
    "content-type": "application/json",
  };
  if (email) headers["X-User-Email"] = email;
  try {
    const response = await fetch(url, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10_000),
    });
    if (response.ok) {
      await response.body?.cancel().catch(() => undefined);
      return { ok: true };
    }
    const payload: unknown = await response.json().catch(() => null);
    const errors = failureMessages(payload, response.status);
    console.error(`validate-config failed: ${response.status} ${errors.join("; ")}`);
    return { ok: false, status: response.status === 400 ? 400 : 502, errors };
  } catch (err) {
    console.error("validate-config request failed", err);
    return { ok: false, status: 502, errors: ["検証サービスに到達できません"] };
  }
}

/** 保存後のキャッシュ破棄。失敗しても例外は出さず、ログだけ残す。 */
export async function requestReload(email: string | null): Promise<boolean> {
  const env = getEnv();
  const url = `${env.MCP_SERVICE_URL.replace(/\/$/, "")}/admin/api/reload-config`;
  const headers: Record<string, string> = {
    Authorization: `Bearer ${env.MCP_ADMIN_TOKEN}`,
  };
  if (email) headers["X-User-Email"] = email;
  try {
    const response = await fetch(url, {
      method: "POST",
      headers,
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok) {
      console.error(`reload-config failed: ${response.status} ${await response.text()}`);
      return false;
    }
    return true;
  } catch (err) {
    console.error("reload-config request failed", err);
    return false;
  }
}
