resource "google_cloud_run_v2_service_iam_member" "public" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.app.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# デフォルト Compute SA（roles/editor）の代わり。名前は Cloud Run の app に合わせる。
resource "google_service_account" "app" {
  account_id   = "dynamic-prompt"
  display_name = "dynamic-prompt Cloud Run runtime"
}

resource "google_project_iam_member" "app_datastore_user" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.app.email}"
}

# /data の GCS ボリュームと PROMPTS_URI の読み書き。プロジェクト全体には付けない。
resource "google_storage_bucket_iam_member" "app_object_user" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectUser"
  member = "serviceAccount:${google_service_account.app.email}"
}
