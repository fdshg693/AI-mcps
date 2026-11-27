import { CopyButton } from "./copy-button";
import type { ServiceLink } from "@/lib/service-links";

export function EndpointList({ links }: { links: ServiceLink[] }) {
  return (
    <article className="card endpoints">
      <h2>接続先</h2>
      <p className="note">管理イメージをビルドした時点の terraform output です。</p>
      <div className="endpoint-rows">
        {links.map((link) => (
          <div key={link.key}>
            <p className="endpoint-label">
              {link.label} <span className="key">{link.key}</span>
            </p>
            <div className="endpoint-value">
              {link.value ? (
                <>
                  {link.href ? (
                    <a href={link.href} target="_blank" rel="noreferrer">
                      {link.value}
                    </a>
                  ) : (
                    <code>{link.value}</code>
                  )}
                  <CopyButton value={link.value} />
                </>
              ) : (
                <span className="note">未設定</span>
              )}
            </div>
          </div>
        ))}
      </div>
    </article>
  );
}
