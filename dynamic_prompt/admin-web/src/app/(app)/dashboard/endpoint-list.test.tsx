import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import { serviceLinks } from "@/lib/service-links";

import { EndpointList } from "./endpoint-list";

describe("EndpointList", () => {
  it("renders the terraform output values and a copy control", () => {
    const html = renderToStaticMarkup(
      <EndpointList
        links={serviceLinks({
          SERVICE_URL: "https://dynamic-prompt.example.run.app",
          MCP_ENDPOINT: "https://dynamic-prompt.example.run.app/mcp",
          ADMIN_SERVICE_URL: "https://dynamic-prompt-admin.example.run.app",
          IMAGE_REPO: "asia-northeast1-docker.pkg.dev/example/dynamic-prompt/server",
        })}
      />,
    );

    assert.match(html, /接続先/);
    assert.match(html, /service_url/);
    assert.match(html, /href="https:\/\/dynamic-prompt\.example\.run\.app\/mcp"/);
    assert.match(html, /asia-northeast1-docker\.pkg\.dev\/example\/dynamic-prompt\/server/);
    assert.match(html, /コピー/);
    assert.doesNotMatch(html, /未設定/);
  });

  it("shows 未設定 when the image has no baked values", () => {
    const html = renderToStaticMarkup(<EndpointList links={serviceLinks({})} />);
    assert.equal(html.match(/未設定/g)?.length, 4);
  });
});
