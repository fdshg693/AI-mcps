export type ServiceLinkKey = "service_url" | "mcp_endpoint" | "admin_service_url" | "image_repo";

export type ServiceLink = {
  key: ServiceLinkKey;
  label: string;
  value: string;
  href: string | null;
};

const ROWS: ReadonlyArray<readonly [ServiceLinkKey, string, keyof ServiceLinkEnv]> = [
  ["service_url", "サービス（クイズ）", "SERVICE_URL"],
  ["mcp_endpoint", "MCP エンドポイント", "MCP_ENDPOINT"],
  ["admin_service_url", "管理画面", "ADMIN_SERVICE_URL"],
  ["image_repo", "コンテナイメージ", "IMAGE_REPO"],
];

export type ServiceLinkEnv = {
  SERVICE_URL?: string;
  MCP_ENDPOINT?: string;
  ADMIN_SERVICE_URL?: string;
  IMAGE_REPO?: string;
};

/** terraform output と同じ4項目。http(s) だけリンクにする。 */
export function serviceLinks(env: ServiceLinkEnv): ServiceLink[] {
  return ROWS.map(([key, label, field]) => {
    const value = (env[field] ?? "").trim();
    const href = /^https?:\/\//i.test(value) ? value : null;
    return { key, label, value, href };
  });
}
