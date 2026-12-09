resource "google_service_account" "admin" {
  account_id   = "dynamic-prompt-admin"
  display_name = "dynamic-prompt admin web Cloud Run runtime"
}

resource "google_cloud_run_v2_service" "admin" {
  name     = "dynamic-prompt-admin"
  location = var.region

  # 管理 Web が壊れても MCP は戻さない。このサービスだけ消せるようにする。
  deletion_protection = false
  launch_stage        = "GA"
  iap_enabled         = true

  template {
    service_account = google_service_account.admin.email

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.admin_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          memory = "512Mi"
          cpu    = "1"
        }
      }

      env {
        name  = "NODE_ENV"
        value = "production"
      }
      env {
        name  = "NEXTAUTH_URL"
        value = var.admin_service_url
      }
      env {
        name  = "NEXTAUTH_SECRET"
        value = var.nextauth_secret
      }
      env {
        name  = "GOOGLE_CLIENT_ID"
        value = var.admin_google_client_id
      }
      env {
        name  = "GOOGLE_CLIENT_SECRET"
        value = var.admin_google_client_secret
      }
      env {
        name  = "ADMIN_EMAIL"
        value = var.admin_email
      }
      env {
        name  = "IAP_AUDIENCE"
        value = "/projects/${data.google_project.current.number}/locations/${var.region}/services/dynamic-prompt-admin"
      }
      env {
        name  = "MCP_SERVICE_URL"
        value = google_cloud_run_v2_service.app.uri
      }
      env {
        name  = "MCP_ADMIN_TOKEN"
        value = var.mcp_admin_token
      }
      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "PROMPTS_BUCKET"
        value = google_storage_bucket.data.name
      }
      env {
        name  = "PROMPTS_PREFIX"
        value = "prompts"
      }
    }
  }

  depends_on = [
    google_project_service.apis,
    google_artifact_registry_repository.repo,
    google_project_iam_member.admin_datastore_user,
    google_storage_bucket_iam_member.admin_object_admin,
  ]
}
