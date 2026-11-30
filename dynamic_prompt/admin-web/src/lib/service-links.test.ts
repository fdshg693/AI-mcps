import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { serviceLinks } from "./service-links";

describe("serviceLinks", () => {
  it("keeps the terraform output keys and links only http(s)", () => {
    const links = serviceLinks({
      SERVICE_URL: " https://dynamic-prompt.example.run.app ",
      MCP_ENDPOINT: "https://dynamic-prompt.example.run.app/mcp",
      ADMIN_SERVICE_URL: "https://dynamic-prompt-admin.example.run.app",
      IMAGE_REPO: "asia-northeast1-docker.pkg.dev/example/dynamic-prompt/server",
    });

    assert.deepEqual(
      links.map((link) => [link.key, link.label, link.value, link.href]),
      [
        [
          "service_url",
          "サービス（クイズ）",
          "https://dynamic-prompt.example.run.app",
          "https://dynamic-prompt.example.run.app",
        ],
        [
          "mcp_endpoint",
          "MCP エンドポイント",
          "https://dynamic-prompt.example.run.app/mcp",
          "https://dynamic-prompt.example.run.app/mcp",
        ],
        [
          "admin_service_url",
          "管理画面",
          "https://dynamic-prompt-admin.example.run.app",
          "https://dynamic-prompt-admin.example.run.app",
        ],
        [
          "image_repo",
          "コンテナイメージ",
          "asia-northeast1-docker.pkg.dev/example/dynamic-prompt/server",
          null,
        ],
      ],
    );
  });

  it("leaves blanks empty when the image was built without terraform output", () => {
    const links = serviceLinks({});
    assert.equal(links.length, 4);
    assert.deepEqual(
      links.map((link) => link.value),
      ["", "", "", ""],
    );
    assert.ok(links.every((link) => link.href === null));
  });
});
