import { getEnv } from "@/env";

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
