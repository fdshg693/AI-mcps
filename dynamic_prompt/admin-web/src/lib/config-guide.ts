import { canDeleteConfig } from "./save-config";

/**
 * 一覧と編集画面の短い説明。長文の手順は `prompts/README.md`。
 * 必須キーは `config_validate.py` の UserConfig / AppConfig / Language / INSTRUCTION_FIELDS と揃える。
 */

const LANGUAGE_PATH = /^languages\/([A-Za-z0-9_][A-Za-z0-9._-]*)\.yaml$/;

export type ConfigGuide = {
  meaning: string;
  requiredLabel: string;
  required: readonly string[];
  optional: readonly string[];
  deletable: boolean;
  /** 編集画面にだけ出す補足。 */
  editorNote: string;
};

const USER_REQUIRED = [
  "native_language（文字列）",
  "memory_test_period_hours（0 以上の整数）",
] as const;

const APP_REQUIRED = [
  "vocab_get_limit（1 以上の整数）",
  "quiz_server_port（1 以上 65535 以下の整数）",
  "quiz_server_port_pool_size（1 以上の整数）",
] as const;

const INSTRUCTION_REQUIRED = [
  "description（文字列）",
  "template（文字列）",
  "requires_language（true または false）",
  "variables（user_config と language だけのマッピング）",
] as const;

const LANGUAGE_REQUIRED = [
  "code（ファイル名と一致する文字列）",
  "label（文字列）",
  "user_level（文字列）",
  "teaching_guide（文字列）",
] as const;

const LANGUAGE_OPTIONAL = ["aliases（文字列の配列）"] as const;

const LANGUAGE_EDITOR_NOTE = "code はファイル名（拡張子なし）と一致させる。";

export function languageCode(path: string): string | null {
  return LANGUAGE_PATH.exec(path)?.[1] ?? null;
}

/** 未作成の言語ファイル用。必須キーだけを埋めた、検証に通る短い YAML。 */
export function languageDraft(code: string): string {
  const quoted = code.replaceAll("\\", "\\\\").replaceAll('"', '\\"');
  return `code: "${quoted}"\nlabel: ""\nuser_level: ""\nteaching_guide: ""\n`;
}

export function configGuide(path: string): ConfigGuide {
  if (path === "user_config.yaml") {
    return {
      meaning: "母語と、間違えた単語を再出題まで隠す時間。この 1 枚を編集する。",
      requiredLabel: "必須",
      required: USER_REQUIRED,
      optional: [],
      deletable: canDeleteConfig(path),
      editorNote: "整数の欄に true や false は書けません。",
    };
  }
  if (path === "app_config.yaml") {
    return {
      meaning: "一度に取得する単語数と、クイズサーバーのポート。この 1 枚を編集する。",
      requiredLabel: "必須",
      required: APP_REQUIRED,
      optional: [],
      deletable: canDeleteConfig(path),
      editorNote: "整数の欄に true や false は書けません。",
    };
  }
  if (path === "instructions.yaml") {
    return {
      meaning: "AI に渡す指示。指示名をこの 1 ファイルに足す。",
      requiredLabel: "各指示の必須",
      required: INSTRUCTION_REQUIRED,
      optional: [],
      deletable: canDeleteConfig(path),
      editorNote:
        "指示名は追加・削除できる。各指示の中の未知フィールドは保存できない。宣言した変数はテンプレートで使い、使った変数は宣言する。user_config で使える名前は native_language、memory_test_period_hours、available_learning_languages。language で使える名前は label、user_level、teaching_guide。リテラルの { と } は {{ と }} と書く。{{native_language}} は置換ではなく、出力が {native_language} になる。",
    };
  }
  const code = languageCode(path);
  if (code === "_default") {
    return {
      meaning: "未登録の言語コード向けの教え方。他の言語ファイルの欠けた項目は埋めない。",
      requiredLabel: "必須",
      required: LANGUAGE_REQUIRED,
      optional: LANGUAGE_OPTIONAL,
      deletable: canDeleteConfig(path),
      editorNote: LANGUAGE_EDITOR_NOTE,
    };
  }
  if (code !== null) {
    return {
      meaning: "その言語の表示名と教え方。欠けた項目は _default.yaml では埋まらない。",
      requiredLabel: "必須",
      required: LANGUAGE_REQUIRED,
      optional: LANGUAGE_OPTIONAL,
      deletable: canDeleteConfig(path),
      editorNote: LANGUAGE_EDITOR_NOTE,
    };
  }
  return {
    meaning: "読み込まれる設定ファイルではありません。",
    requiredLabel: "必須",
    required: [],
    optional: [],
    deletable: false,
    editorNote: "",
  };
}

export function guideLines(path: string, where: "list" | "editor"): string[] {
  const guide = configGuide(path);
  const lines = [guide.meaning];
  if (guide.required.length > 0) {
    lines.push(`${guide.requiredLabel}: ${guide.required.join("、")}`);
  }
  if (guide.optional.length > 0) {
    lines.push(`任意: ${guide.optional.join("、")}`);
  }
  lines.push(guide.deletable ? "削除できます。" : "削除できません。");
  if (where === "editor" && guide.editorNote) {
    lines.push(guide.editorNote);
  }
  return lines;
}

export const LANGUAGE_STEPS = [
  "言語コードを入れて開く。未作成なら、code がファイル名と一致した初期文面が入っている。",
  "label、user_level、teaching_guide を書く。aliases は任意。",
  "保存する。検証に通らない文面は保存されない。",
] as const;

export const BUCKET_NOTE =
  "画面が書くのは起動中のバケットだけです。バケットだけにある言語ファイルは、次の task cloud:prompts:upload で消えます。残すには、同じ相対パスを手元の prompts/ に置いてから upload します。手元の prompts/ に残っている言語を画面で消しても、次の upload で戻ります。";
