# `plans/` — 管理 Web と Firestore 移行の設計履歴

アンブレラの `plans/` とは別物。フェーズの依存と不可逆性は [README.md](README.md)。

- `phase1-repository-layer.md` — リポジトリ層（挙動は変えない）
- `phase2-firestore-impl.md` — Firestore 実装と移行スクリプト
- `phase3-admin-rest-api.md` — 管理 REST API
- `phase4-infra-firestore.md` — Terraform（Firestore・IAM）
- `phase5-prod-migration.md` — 本番データ移行
- `phase6-nextjs-implementation.md` — Next.js 管理 Web
- `phase7-admin-deploy.md` — 管理 Web のデプロイ
