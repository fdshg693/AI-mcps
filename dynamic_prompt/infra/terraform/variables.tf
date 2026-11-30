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
  description = "Container image tag (Cloud Build で事前にビルド)"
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
  description = "MCP 接続を許可する Google アカウントのメールアドレス（カンマ区切り）。空文字なら全 Google アカウント許可"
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
  description = "管理 Web のイメージ（Artifact Registry の dynamic-prompt/admin）。秘密ではないが、プロジェクト ID を含むのでデフォルトは置かない"
  type        = string
}

variable "nextauth_secret" {
  description = "管理 Web の NEXTAUTH_SECRET。openssl rand -hex 32 相当。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "admin_google_client_id" {
  description = "管理 Web 専用の Google OAuth クライアント ID。MCP 本体の google_client_id とは分ける"
  type        = string
}

variable "admin_google_client_secret" {
  description = "管理 Web 専用の Google OAuth クライアントシークレット。terraform.tfvars に置き、コミットしない"
  type        = string
  sensitive   = true
}

variable "admin_service_url" {
  description = "管理 Web の Cloud Run URL。NEXTAUTH_URL に使う。初回は https://dynamic-prompt-admin-<PROJECT_NUMBER>.<region>.run.app を入れる"
  type        = string
}
