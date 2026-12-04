data "google_project" "current" {
  project_id = var.project_id
}

# ブラウザは IAP 経由。allUsers の invoker は付けない。MCP の allUsers は iam.tf のまま。
resource "google_cloud_run_v2_service_iam_member" "admin_iap_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.admin.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:service-${data.google_project.current.number}@gcp-sa-iap.iam.gserviceaccount.com"

  depends_on = [google_project_service.apis]
}

resource "google_iap_web_cloud_run_service_iam_member" "admin" {
  project                = var.project_id
  location               = var.region
  cloud_run_service_name = google_cloud_run_v2_service.admin.name
  role                   = "roles/iap.httpsResourceAccessor"
  member                 = "user:${var.admin_email}"

  depends_on = [google_project_service.apis]
}

resource "google_project_iam_member" "admin_datastore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.admin.email}"
}

# YAML の読み書き。MCP ランタイムの objectUser とは別 SA。
resource "google_storage_bucket_iam_member" "admin_object_admin" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.admin.email}"
}
