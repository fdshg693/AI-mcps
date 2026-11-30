resource "google_firestore_database" "default" {
  project     = var.project_id
  name        = "(default)"
  location_id = var.region
  type        = "FIRESTORE_NATIVE"

  # GCP 側でも削除を拒む。deletion_policy の既定 ABANDON に加え、
  # バケットと同じ prevent_destroy で terraform destroy の計画自体を止める。
  delete_protection_state = "DELETE_PROTECTION_ENABLED"
  deletion_policy         = "ABANDON"

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.apis]
}
