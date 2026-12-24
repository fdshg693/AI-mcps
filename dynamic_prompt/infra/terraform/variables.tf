variable "project_id" {
  description = "GCP project ID"
  type        = string
}

variable "region" {
  description = "GCP region"
  type        = string
  default     = "asia-northeast1"
}

variable "image_tag" {
  description = "MCP のイメージのタグ。task cloud:mcp:build がビルドごとに mcp_image.auto.tfvars へ書く"
  type        = string
  default     = "latest"
}

variable "google_client_id" {
  description = "Google OAuth Client ID"
  type        = string
}

variable "google_client_secret" {
  description = "Google OAuth Client Secret"
  type        = string
  sensitive   = true
}

variable "service_url" {
  description = "Cloud Run service URL (OAuth base_url に使用)"
  type        = string
}

variable "allowed_emails" {
  description = "MCP に入れる学習者の Google メール（カンマ区切り）。MCP の ALLOWED_EMAILS にだけ渡し、管理 Web の入場には使わない。空なら OAuth 有効な MCP は誰も入れない。apply 前に空でないことを確かめる。Console で環境変数だけ直すと次の apply でこの値に戻る"
  type        = string
  default     = ""
}

variable "mcp_admin_token" {
  description = "管理 REST の Bearer（MCP_ADMIN_TOKEN）。openssl rand -hex 32 相当。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "quiz_cookie_secret" {
  description = "クイズ入口クッキーの署名鍵（QUIZ_COOKIE_SECRET）。openssl rand -hex 32 相当。デフォルトなし。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "admin_image" {
  description = "管理 Web のイメージ（Artifact Registry の dynamic-prompt/admin）。task cloud:admin:build がビルドごとに admin_image.auto.tfvars へ書く。秘密ではないが、プロジェクト ID を含むのでデフォルトは置かない"
  type        = string
}

variable "nextauth_secret" {
  description = "管理 Web の NEXTAUTH_SECRET。openssl rand -hex 32 相当。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "admin_google_client_id" {
  description = "管理 Web（NextAuth）の Google OAuth クライアント ID。google_client_id と同じクライアントでも、別のクライアントでもよい。IAP 用のカスタムクライアントとは別"
  type        = string
}

variable "admin_google_client_secret" {
  description = "管理 Web 専用の Google OAuth クライアントシークレット。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "admin_email" {
  description = "管理 Web に入れる管理者 1 人のメール。IAP のメンバー（user:）と、アプリが検証済み JWT の email と照合する値。MCP の ADMIN_EMAIL にも渡す。許可リストとは別。秘密ではない。空では誰も入れない"
  type        = string

  validation {
    condition     = length(trimspace(var.admin_email)) > 0 && !strcontains(var.admin_email, ",") && !strcontains(var.admin_email, " ")
    error_message = "admin_email は管理者 1 人のメールです。カンマ区切りのリストにはしません。"
  }
}

variable "admin_service_url" {
  description = "管理 Web の Cloud Run URL。NEXTAUTH_URL に使う。初回は https://dynamic-prompt-admin-<PROJECT_NUMBER>.<region>.run.app を入れる"
  type        = string
}
