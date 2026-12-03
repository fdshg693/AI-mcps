# dynamic_prompt Infra

Covers `dynamic_prompt/infra/` (paths are relative to the `mcps` submodule root) — Docker / Cloud Build / Terraform for GCP Cloud Run deployment.

## Commands (Taskfile)

Task commands run from `dynamic_prompt/` via [Task](https://taskfile.dev/) ([Taskfile.yml](../Taskfile.yml)). `infra/` holds Docker, Cloud Build, and Terraform only.

```bash
cd dynamic_prompt

task                                   # list tasks

# Local MCP server. The quiz UI is the same process.
task local:mcp:build
task local:mcp:run                     # http://localhost:8080
task local:mcp:stop
task local:mcp:health
task local:mcp:logs
task local:mcp:quiz                    # open the quiz UI

# Local Firestore emulator
task local:firestore:up                # 8085, --wait for healthy
task local:firestore:down
task local:firestore:test              # emulator up + contract tests (sqlite + firestore)
task local:firestore:migrate           # SQLite -> emulator

# Cloud MCP
task cloud:mcp:build                   # Cloud Build -> Artifact Registry
task cloud:mcp:deploy                  # build, then terraform apply (admin resources included)
task cloud:mcp:health
task cloud:mcp:quiz
task cloud:mcp:info

# Cloud admin web
task cloud:admin:build
task cloud:admin:deploy                # build, then terraform apply; run plan first
task cloud:admin:url
task cloud:admin:check
task cloud:admin:open

# Shared Terraform and prompt YAML
task cloud:terraform:init
task cloud:terraform:plan
task cloud:terraform:apply             # MCP and admin web
task cloud:terraform:output
task cloud:terraform:destroy
task cloud:prompts:upload
task cloud:prompts:download
```

GCP project ID: tasks that call GCP read `GCP_PROJECT_ID`, else `project_id` in `infra/terraform/terraform.tfvars`, and stop if neither is set. No project ID is hard-coded.

## Layout

| Path                             | Content                                                                                                                               |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| `Dockerfile`                     | Python 3.13-slim + uv. Build context is the **`mcps` submodule root** (not the umbrella root) — pass `-f` to point at this Dockerfile |
| `../admin-web/Dockerfile`        | Node 22. Same build context. `COPY` paths start at `dynamic_prompt/admin-web/`. Listens on 8080 as the `nextjs` user                  |
| `firestore-emulator.compose.yml` | Official Cloud SDK emulator image (bundles Java, no host JDK needed). Port 8085 with healthcheck                                      |
| `cloudbuild.yaml`                | MCP Cloud Build definition; `_IMAGE` substitution var sets the registry path                                                          |
| `cloudbuild-admin-web.yaml`      | Admin web Cloud Build. Image repository path is `dynamic-prompt/admin`                                                                |
| `terraform/`                     | Cloud Run (MCP and admin web), Artifact Registry, GCS, IAM                                                                            |

**Dockerfile**: separates dependency install from code copy for cache efficiency. Default env: `TRANSPORT=http`, `HOST=0.0.0.0`, `PORT=8080`, `DB_PATH=/data/vocab.db`. That `DB_PATH` is the image default only. Cloud Run does not set `DB_PATH` and sets `DATA_BACKEND=firestore`, so the running service does not open the SQLite file. Cloud Run YAML source: `PROMPTS_URI=gs://${project_id}-dp-data/prompts`, `CONFIG_TTL_SECONDS=60` — sync YAML via `task cloud:prompts:upload`, apply immediately by calling the `reload_config` MCP tool.

## Terraform

| File                 | Content                                                                                                                                                                                                                       |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `main.tf`            | Provider, API enablement                                                                                                                                                                                                      |
| `variables.tf`       | MCP vars, plus `admin_image`, `nextauth_secret`, `admin_google_client_id`, `admin_google_client_secret`, `admin_service_url`. Secrets have no default                                                                         |
| `terraform.tfvars`   | Actual values (gitignored), including `mcp_admin_token` and the admin web secrets                                                                                                                                             |
| `registry.tf`        | Artifact Registry (Docker). MCP image `server` and admin image `admin` share the `dynamic-prompt` repository                                                                                                                  |
| `storage.tf`         | GCS bucket (`prevent_destroy`) — prompt YAML, FastMCP home, and archived SQLite                                                                                                                                               |
| `firestore.tf`       | Firestore Native `(default)` in `region`, delete protection and `prevent_destroy`. No composite indexes                                                                                                                       |
| `cloud_run.tf`       | MCP Cloud Run v2, dedicated runtime SA, `max_instance_count = 1`, GCS volume mount. Env includes `DATA_BACKEND=firestore`, `MCP_ADMIN_TOKEN`, and `GOOGLE_CLOUD_PROJECT`. `DB_PATH` is unset. `/data` and `FASTMCP_HOME` stay |
| `cloud_run_admin.tf` | Admin service `dynamic-prompt-admin`. Own SA, max 5 instances, 512Mi, `deletion_protection = false`. Env is the admin-web list plus `NODE_ENV=production`. `MCP_SERVICE_URL` is the MCP service URI                           |
| `iam.tf`             | MCP: `allUsers` → `roles/run.invoker`. Runtime SA → `roles/datastore.user` and bucket `roles/storage.objectUser`                                                                                                              |
| `iam_admin.tf`       | Admin: `allUsers` → `roles/run.invoker`. Admin SA → `roles/datastore.user` and bucket `roles/storage.objectAdmin`                                                                                                             |
| `outputs.tf`         | `service_url`, `mcp_endpoint`, `image_repo`, `admin_service_url`                                                                                                                                                              |

## GCP environment

- Project: `project_id` in `terraform.tfvars` / Region: `asia-northeast1` (`region` variable default)
- Cloud Run URL: `task cloud:terraform:output` → `service_url` (MCP endpoint: `/mcp`)
- Artifact Registry: `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/server`
- Upload filters: `.dockerignore` (local `docker build`) and `.gcloudignore` (`gcloud builds submit`) at the submodule root keep `.env`, `*.db`, tfstate/tfvars and the umbrella Junctions out of the build
- Single instance only (`max_instance_count = 1`): `FASTMCP_HOME=/data/.fastmcp` lives on the GCS mount and is a single writer. Firestore itself can take more than one instance; do not raise the cap until that home directory is safe to share
- Vocabulary, quizzes, and story topics are in Firestore (`DATA_BACKEND=firestore`). The GCS bucket stays mounted at `/data` for FastMCP home and prompt YAML. The pre-switch SQLite snapshot is under `_backup/`, and the former live `vocab.db` (plus `-wal` / `-shm` if present) is under `_archived/`. Keep the archive for at least a week
- Runtime identity: service account `dynamic-prompt` (`google_service_account.app`), not the default Compute Engine SA. It has `roles/datastore.user` on the project and `roles/storage.objectUser` on the data bucket (GCS volume and prompt YAML)
- Firestore: one Native database named `(default)` in `region`, with delete protection. Composite indexes are not created
- `GOOGLE_CLOUD_PROJECT` is `project_id`. `MCP_ADMIN_TOKEN` comes from `mcp_admin_token` in `terraform.tfvars` (not committed). Admin routes answer only when that token is set in the running image. `QUIZ_COOKIE_SECRET` comes from `quiz_cookie_secret` the same way (no default). Generate it with `openssl rand -hex 32` before the first apply that should be able to sign quiz cookies. The value is not in prompt YAML. If a quiz password is set and this secret is missing, the process logs that quiz data will not be served.
- Health check: `GET /health`. Admin check: `GET /admin/api/health` with `Authorization: Bearer <MCP_ADMIN_TOKEN>`

## First deployment to a new project

`task cloud:mcp:deploy` only works once the project already has the Artifact Registry repo and the prompts in GCS. Run the `task` commands below from `dynamic_prompt/`. On a brand-new project, follow this order (verified 2026-11):

1. Create the project and link billing (`gcloud projects create <id>` / `gcloud billing projects link <id> --billing-account=<account>`). Terraform authenticates with ADC: `gcloud auth application-default login`.
2. Compute `service_url` up front — Cloud Run's deterministic URL is `https://dynamic-prompt-<PROJECT_NUMBER>.<region>.run.app` (`gcloud projects describe <id> --format='value(projectNumber)'`). No placeholder apply is needed. The `service_url` Terraform output shows the legacy `*.a.run.app` URL instead; both serve the same service.
3. In the Console (Google Auth Platform): consent screen (External, Testing; add yourself as a test user), then a "Web application" OAuth client with redirect URI `{service_url}/auth/callback`. The client secret is shown in full only once.
4. Write `infra/terraform/terraform.tfvars` (from `terraform.tfvars.example`), then `task cloud:terraform:init`.
5. Create the APIs and the registry first, because `cloud:mcp:build` pushes into a repo Terraform creates:
   `terraform -chdir=infra/terraform apply -target=google_project_service.apis -target=google_artifact_registry_repository.repo`
6. `task cloud:mcp:build`. Right after project creation it may fail with `PERMISSION_DENIED ... serviceusage.services.use` even for the owner — IAM propagation; retry after a minute.
7. Create the bucket and upload the prompts **before** Cloud Run starts — the server reads `prompts/user_config.yaml` from GCS at startup and exits(1) if it is missing:
   `terraform -chdir=infra/terraform apply -target=google_storage_bucket.data` → `task cloud:prompts:upload`
8. `task cloud:terraform:apply`, then `task cloud:mcp:health` / `task cloud:mcp:info`. This apply also creates the Firestore database, the runtime service account, and the admin-token env. The service starts with `DATA_BACKEND=firestore` and no `DB_PATH`, so a new project reads an empty Firestore until data is written or migrated. Generate `mcp_admin_token` before the first plan (`openssl rand -hex 32`); the variable has no default.

If the Cloud Run service is created but its first revision fails, Terraform marks it tainted and cannot replace it: google provider v6 keeps `deletion_protection = true` on `google_cloud_run_v2_service` by default. Untainting does not help either (no template diff → no new revision). Delete the empty service with `gcloud run services delete dynamic-prompt`, `terraform state rm google_cloud_run_v2_service.app`, and apply again. For the same reason `task cloud:terraform:destroy` fails on the service unless `deletion_protection = false` is applied first.

## Known behavior

- `terraform plan` always shows an in-place change on the service-level `scaling` block (`min_instance_count = 0 -> null`). It is a provider quirk and harmless.
- The Dockerfile runs `uv sync` per package without a lock file (the umbrella `uv.lock` is outside the build context), so dependency versions can differ from the local environment.
- `uv run` in `CMD` syncs the dev dependency group at container start (a few extra packages), which slows cold starts slightly.

## Admin web

Service name `dynamic-prompt-admin`, separate from the MCP service. Image: `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/admin:latest` (`task cloud:admin:build`). The container listens on 8080. Build-time env in the Dockerfile is a dummy set so `next build` can load `src/auth.ts`. Runtime values come only from Cloud Run. Do not set `FIRESTORE_EMULATOR_HOST` in production.

`task cloud:admin:build` reads `service_url`, `mcp_endpoint`, `admin_service_url`, and `image_repo` from the local Terraform state and passes them as image build args. The dashboard shows those four values. They are empty until the state has outputs, and they stay at the values from the last admin image build. Rebuild after a URL change. Secrets stay in Cloud Run env, not in the image.

`task cloud:admin:deploy` builds that image and runs `cloud:terraform:apply`. It does not update the MCP image. Before apply, run `task cloud:terraform:plan` and confirm the diff is the admin service, its service account, and `iam_admin.tf`. The MCP service stays as it is (`max_instance_count = 1` is unchanged). Publish the MCP image first, or in the same change. An admin web pointed at an MCP image without `GET /admin/api/vocab`, `PATCH` and `DELETE /admin/api/vocab/{id}`, and `GET /admin/api/quizzes` fails the vocabulary screen and the quiz list.

### Two applies

Cloud Run's URL is not a Terraform input. Auth.js needs `NEXTAUTH_URL` (`admin_service_url`) to match the host the browser uses.

1. Set `admin_service_url` to the deterministic host `https://dynamic-prompt-admin-<PROJECT_NUMBER>.asia-northeast1.run.app` (`gcloud projects describe <id> --format='value(projectNumber)'`). Generate `nextauth_secret` with `openssl rand -hex 32`. Put the admin OAuth client id and secret in `admin_google_client_id` / `admin_google_client_secret`. None of these have a default.
2. `task cloud:admin:build`, then `task cloud:terraform:plan`, then `task cloud:terraform:apply`.
3. `task cloud:admin:url` prints the Terraform URI, which may be the legacy `*.a.run.app` host. Both hosts serve the service. `NEXTAUTH_URL` must be the host you registered as the OAuth redirect. If you change `admin_service_url`, apply a second time.

`ALLOWED_EMAILS` on the admin service is the same `allowed_emails` variable as the MCP service. An empty list denies every account (the MCP service allows every Google account when the list is empty). `MCP_ADMIN_TOKEN` is the same `mcp_admin_token`. `MCP_SERVICE_URL` is `google_cloud_run_v2_service.app.uri`.

The admin runtime service account is `dynamic-prompt-admin`, not the MCP account. It has `roles/datastore.user` on the project and `roles/storage.objectAdmin` on the data bucket. `allUsers` has `roles/run.invoker` so the login page is public. Authorization is the app allowlist. `deletion_protection` is false: if the admin service fails, delete that service only. Do not roll back the MCP service. Vocabulary data already lives in Firestore.

### OAuth client

This project uses the existing web client (`google_client_id` / `google_client_secret`). The admin service reads the same pair through `admin_google_client_id` / `admin_google_client_secret`. Do not create a second client. On that existing client, keep the MCP redirect `{service_url}/auth/callback` and add:

- `http://localhost:3000/api/auth/callback/google` (local)
- `{admin_service_url}/api/auth/callback/google` (the host stored in `admin_service_url`)

There is no gcloud command for redirect URIs. Edit the client in Google Auth Platform → Clients.

### Smoke

1. `task cloud:admin:check` — `/login` is 200, `/dashboard` redirects to login, `/api/vocab/1` is 401.
2. Sign in with an allowlisted Google account. The dashboard opens.
3. Save a prompt YAML. The MCP process drops its config cache (`POST /admin/api/reload-config` returns success).
4. Edit one vocabulary row.
5. An email outside the allowlist is rejected after Google sign-in.
6. Sign out returns to the login page.

### Turning the quiz gate on

Do this only after `dynamic-prompt-admin` is deployed and an allowlisted account can open `/quizzes`.

1. Confirm `QUIZ_COOKIE_SECRET` is set on the MCP service (see GCP environment). Without it, a configured password closes the quiz instead of accepting the password.
2. On `/quizzes`, set the fixed password. That is what switches public HTTP from open to gated. Slug URLs then require the password and a temporary key. The password is not stored in YAML and is not returned by MCP tools.
3. Issue a link from the same screen when a quiz should be opened. The raw key appears once, in that response. Reloading the list shows the slug, the expiry, and whether the key was revoked. It does not show the raw key again.
4. Revoking the password raises the generation and invalidates cookies before they expire. Stopping one link revokes that slug's temporary keys and does not change the password.

The admin web reads the quiz list and vocabulary through the MCP admin API, and writes passwords and links only through that API. It does not open Firestore and does not write password hashes. Local `pnpm dev` does not open Firestore. Vocabulary and the quiz list are whatever backend the MCP process is using. To see emulator data, start MCP with `DATA_BACKEND=firestore` and the same `FIRESTORE_EMULATOR_HOST`.

## Auth

FastMCP `GoogleProvider` (OAuth 2.1), protecting only `/mcp` (`/health` and the quiz UI are open). Cloud Run IAM grants `allUsers` → `roles/run.invoker` (auth is app-level, not IAM-level). Configured via `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`/`SERVICE_URL`/`ALLOWED_EMAILS` env vars on the container. `allowed_emails` (terraform var) restricts to specific Google accounts; unset = allow all. Requires a pre-created OAuth consent screen + credentials in GCP Console, with redirect URI `{SERVICE_URL}/auth/callback`.

`/admin/api/health` and `/admin/api/reload-config` use a separate bearer, `MCP_ADMIN_TOKEN`. They are not Google OAuth routes. A missing or wrong bearer is 401.

## Notes

- `terraform.tfvars` and `terraform.tfstate*` must stay gitignored. `mcp_admin_token`, `quiz_cookie_secret`, `nextauth_secret`, and `admin_google_client_secret` live only in `terraform.tfvars`. Locally the same cookie secret goes in `mcps/dynamic_prompt/.env` (gitignored); `.env.example` has the name only.
- `max_instance_count = 1` on the MCP Cloud Run service must not change while `FASTMCP_HOME` is on the shared GCS mount. The admin service cap is 5.
- The GCS bucket has `prevent_destroy` — survives `terraform destroy`.
- The Firestore `(default)` database has delete protection and `prevent_destroy`. Do not destroy the database to roll back. To return to SQLite, copy `gs://<bucket>/_archived/vocab.db-<date>` (and `-wal` / `-shm` if they were archived) back to `gs://<bucket>/vocab.db`, remove `DATA_BACKEND`, set `DB_PATH=/data/vocab.db`, and apply. Writes that landed in Firestore after the switch are not copied back. Dropping `MCP_ADMIN_TOKEN` is a separate env change; the database stays either way.
