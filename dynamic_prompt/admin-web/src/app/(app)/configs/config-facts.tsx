import { guideLines } from "@/lib/config-guide";

export function ConfigFacts({ path, where }: { path: string; where: "list" | "editor" }) {
  return (
    <div className={where === "list" ? "file-facts" : "config-facts"}>
      {guideLines(path, where).map((line, index) => (
        <p key={index} className="note">
          {line}
        </p>
      ))}
    </div>
  );
}
