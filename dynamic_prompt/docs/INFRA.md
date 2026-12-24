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
task lock:export                       # umbrella uv.lock -> requirements.lock.txt (the builds run it)
task cloud:mcp:build                   # Cloud Build -> Artifact Registry, new tag for the next apply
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
| `../admin-web/Dockerfile`        | Node 26. Same build context. `COPY` paths start at `dynamic_prompt/admin-web/`. Listens on 8080 as the `nextjs` user                  |
| `firestore-emulator.compose.yml` | Official Cloud SDK emulator image (bundles Java, no host JDK needed). Port 8085 with healthcheck                                      |
| `cloudbuild.yaml`                | MCP Cloud Build definition; `_IMAGE` substitution var sets the registry path                                                          |
| `cloudbuild-admin-web.yaml`      | Admin web Cloud Build. Image repository path is `dynamic-prompt/admin`                                                                |
| `terraform/`                     | Cloud Run (MCP and admin web), Artifact Registry, GCS, IAM                                                                            |

**Dockerfile**: separates dependency install from code copy for cache efficiency. Default env: `TRANSPORT=http`, `HOST=0.0.0.0`, `PORT=8080`, `DB_PATH=/data/vocab.db`. That `DB_PATH` is the image default only. Cloud Run does not set `DB_PATH` and sets `DATA_BACKEND=firestore`, so the running service does not open the SQLite file. Cloud Run YAML source: `PROMPTS_URI=gs://${project_id}-dp-data/prompts`, `CONFIG_TTL_SECONDS=60` — sync YAML via `task cloud:prompts:upload`, apply immediately by calling the `reload_config` MCP tool.

## Terraform

| File                 | Content                                                                                                                                                                                                                                                                                                                                                    |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `main.tf`            | Provider (`hashicorp/google ~> 7.21`; `iap_enabled` on `google_cloud_run_v2_service` needs 7.21+), API enablement including `iap.googleapis.com`                                                                                                                                                                                                           |
| `variables.tf`       | MCP vars (`allowed_emails` is the learner list), plus `admin_email`, `admin_image`, `nextauth_secret`, `admin_google_client_id`, `admin_google_client_secret`, `admin_service_url`. Secrets have no default                                                                                                                                                |
| `terraform.tfvars`   | Actual values (gitignored), including `mcp_admin_token` and the admin web secrets                                                                                                                                                                                                                                                                          |
| `registry.tf`        | Artifact Registry (Docker). MCP image `server` and admin image `admin` share the `dynamic-prompt` repository                                                                                                                                                                                                                                               |
| `storage.tf`         | GCS bucket (`prevent_destroy`) — prompt YAML, FastMCP home, and archived SQLite                                                                                                                                                                                                                                                                            |
| `firestore.tf`       | Firestore Native `(default)` in `region`, delete protection and `prevent_destroy`. No composite indexes                                                                                                                                                                                                                                                    |
| `cloud_run.tf`       | MCP Cloud Run v2, dedicated runtime SA, `max_instance_count = 1`, GCS volume mount. Env includes `ALLOWED_EMAILS`, `ADMIN_EMAIL`, `DATA_BACKEND=firestore`, `MCP_ADMIN_TOKEN`, and `GOOGLE_CLOUD_PROJECT`. `DB_PATH` is unset. `/data` and `FASTMCP_HOME` stay. No IAP                                                                                     |
| `cloud_run_admin.tf` | Admin service `dynamic-prompt-admin`. Own SA, `iap_enabled = true`, max 5 instances, 512Mi, `deletion_protection = false`. Env is the admin-web list (`ADMIN_EMAIL`, `IAP_AUDIENCE` = `/projects/PROJECT_NUMBER/locations/REGION/services/dynamic-prompt-admin`, no `ALLOWED_EMAILS`) plus `NODE_ENV=production`. `MCP_SERVICE_URL` is the MCP service URI |
| `iam.tf`             | MCP: `allUsers` → `roles/run.invoker`. Runtime SA → `roles/datastore.user` and bucket `roles/storage.objectUser`                                                                                                                                                                                                                                           |
| `iam_admin.tf`       | Admin: no `allUsers`. IAP service agent `service-PROJECT_NUMBER@gcp-sa-iap.iam.gserviceaccount.com` → `roles/run.invoker`. `user:${admin_email}` → `roles/iap.httpsResourceAccessor` (`google_iap_web_cloud_run_service_iam_member`). Admin SA → `roles/datastore.user` and bucket `roles/storage.objectAdmin`                                             |
| `outputs.tf`         | `service_url`, `mcp_endpoint`, `image_repo`, `admin_service_url`                                                                                                                                                                                                                                                                                           |

## GCP environment

- Project: `project_id` in `terraform.tfvars` / Region: `asia-northeast1` (`region` variable default)
- Cloud Run URL: `task cloud:terraform:output` → `service_url` (MCP endpoint: `/mcp`)
- Artifact Registry: `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/server`
- Upload filters: `.dockerignore` (local `docker build`) and `.gcloudignore` (`gcloud builds submit`) at the submodule root keep `.env`, `*.db`, tfstate/tfvars and the umbrella Junctions out of the build
- Single instance only (`max_instance_count = 1`): `FASTMCP_HOME=/data/.fastmcp` lives on the GCS mount and is a single writer. Firestore itself can take more than one instance; do not raise the cap until that home directory is safe to share. Separating learners does not depend on the instance count: their data is split by owner, and the language is an argument of every call, so stopping the instance loses no learner state
- Vocabulary, quizzes, and story topics are in Firestore (`DATA_BACKEND=firestore`). The GCS bucket stays mounted at `/data` for FastMCP home and prompt YAML. The pre-switch SQLite snapshot is under `_backup/`, and the former live `vocab.db` (plus `-wal` / `-shm` if present) is under `_archived/`. Keep the archive for at least a week
- Runtime identity: service account `dynamic-prompt` (`google_service_account.app`), not the default Compute Engine SA. It has `roles/datastore.user` on the project and `roles/storage.objectUser` on the data bucket (GCS volume and prompt YAML)
- Firestore: one Native database named `(default)` in `region`, with delete protection. Composite indexes are not created
- `GOOGLE_CLOUD_PROJECT` is `project_id`. `MCP_ADMIN_TOKEN` comes from `mcp_admin_token` in `terraform.tfvars` (not committed). Admin routes answer only when that token is set in the running image. `QUIZ_COOKIE_SECRET` comes from `quiz_cookie_secret` the same way (no default). Generate it with `openssl rand -hex 32` before the first apply that should be able to sign quiz cookies. The value is not in prompt YAML. If some owner has a quiz password and this secret is missing, the process logs that quiz data will not be served.
- Health check: `GET /health`. Admin check: `GET /admin/api/health` with `Authorization: Bearer <MCP_ADMIN_TOKEN>`

## First deployment to a new project

`task cloud:mcp:deploy` only works once the project already has the Artifact Registry repo and the prompts in GCS. Run the `task` commands below from `dynamic_prompt/`. On a brand-new project, follow this order (verified 2026-11):

1. Create the project and link billing (`gcloud projects create <id>` / `gcloud billing projects link <id> --billing-account=<account>`). Terraform authenticates with ADC: `gcloud auth application-default login`.
2. Compute `service_url` up front — Cloud Run's deterministic URL is `https://dynamic-prompt-<PROJECT_NUMBER>.<region>.run.app` (`gcloud projects describe <id> --format='value(projectNumber)'`). No placeholder apply is needed. The `service_url` Terraform output shows the legacy `*.a.run.app` URL instead; both serve the same service.
3. In the Console (Google Auth Platform): consent screen (External; a personal Gmail project cannot pick Internal), then a "Web application" OAuth client with redirect URI `{service_url}/auth/callback`. The client secret is shown in full only once. Keep the basic scopes (`openid`, `email`, `profile`). The test-user list does not decide who gets in: with basic scopes only, accounts outside it can still sign in, and the app checks `allowed_emails`. Adding a non-basic scope would make Testing expire refresh tokens after 7 days and cut long MCP sessions.
4. Write `infra/terraform/terraform.tfvars` (from `terraform.tfvars.example`), then `task cloud:terraform:init`. Put at least one learner in `allowed_emails` and the administrator in `admin_email` (see [Learners and the administrator](#learners-and-the-administrator)).
5. Create the APIs and the registry first, because `cloud:mcp:build` pushes into a repo Terraform creates:
   `terraform -chdir=infra/terraform apply -target=google_project_service.apis -target=google_artifact_registry_repository.repo`
6. `task cloud:mcp:build` and `task cloud:admin:build`; step 8 deploys both images. Right after project creation it may fail with `PERMISSION_DENIED ... serviceusage.services.use` even for the owner — IAM propagation; retry after a minute.
7. Create the bucket and upload the prompts **before** Cloud Run starts — the server reads `prompts/user_config.yaml` from GCS at startup and exits(1) if it is missing:
   `terraform -chdir=infra/terraform apply -target=google_storage_bucket.data` → `task cloud:prompts:upload`
8. `task cloud:terraform:apply`, then `task cloud:mcp:health` / `task cloud:mcp:info`. This apply also creates the Firestore database, the runtime service account, and the admin-token env. It also turns on IAP for the admin web; until the custom OAuth client is attached once ([IAP for the admin web](#iap-for-the-admin-web)), a personal Gmail administrator cannot get through it. The service starts with `DATA_BACKEND=firestore` and no `DB_PATH`, so a new project reads an empty Firestore until data is written or migrated. Generate `mcp_admin_token` before the first plan (`openssl rand -hex 32`); the variable has no default.

If the Cloud Run service is created but its first revision fails, Terraform marks it tainted and cannot replace it: google provider v6 keeps `deletion_protection = true` on `google_cloud_run_v2_service` by default. Untainting does not help either (no template diff → no new revision). Delete the empty service with `gcloud run services delete dynamic-prompt`, `terraform state rm google_cloud_run_v2_service.app`, and apply again. For the same reason `task cloud:terraform:destroy` fails on the service unless `deletion_protection = false` is applied first.

## Known behavior

- `terraform plan` always shows an in-place change on the service-level `scaling` block (`min_instance_count = 0 -> null`). It is a provider quirk and harmless.

## Image versions

The MCP image holds the same dependency versions as the umbrella `uv.lock`.

- `task lock:export` writes `dynamic_prompt/requirements.lock.txt` (with hashes) from that lock. `local:mcp:build` and `cloud:mcp:build` run it first. The file is gitignored, and `.gcloudignore` lets it through so Cloud Build receives it.
- The build therefore needs the umbrella checkout. In a standalone clone of `mcps` the task stops with a message.
- The Dockerfile installs that list, then the package itself without resolving dependencies. `uv pip check` fails the build when `pyproject.toml` needs something the list lacks; run `uv lock` in the umbrella and build again.
- `CMD` starts the installed environment directly. `uv run` could resolve dependencies again at container start. Inside `dynamic_prompt/`, a bare `uv sync` in the image would do the same, because no lock file is there.

`cloud:mcp:build` gives every build its own tag and writes it to `infra/terraform/mcp_image.auto.tfvars` (gitignored, like the state). The next `terraform apply` deploys that tag, whichever task runs it. With a fixed tag Terraform sees no change and keeps the old revision.

`/health` also succeeds on the old revision, so check the switch itself: `task cloud:mcp:info` must show the new tag as `IMAGE`, `READY` as `True`, and a new `REVISION`. To go back, put the previous tag in `mcp_image.auto.tfvars` and apply.

`cloud:admin:build` does the same for the admin web: it writes the whole image path with a new tag to `infra/terraform/admin_image.auto.tfvars`, which overrides `admin_image` in `terraform.tfvars`. `cloud:admin:check` also succeeds on the old revision. To check the switch, the output of this command must show the new tag and a new revision:

```bash
gcloud run services describe dynamic-prompt-admin --project=<PROJECT_ID> --region=asia-northeast1 \
  --format="value(spec.template.spec.containers[0].image, status.latestReadyRevisionName)"
```

To go back, put the previous tag in `admin_image.auto.tfvars` and apply. If you delete the file, the next apply uses the value in `terraform.tfvars`.

## Admin web

Service name `dynamic-prompt-admin`, separate from the MCP service. Image: `asia-northeast1-docker.pkg.dev/<project_id>/dynamic-prompt/admin:<tag>` (`task cloud:admin:build`; [Image versions](#image-versions)). The container listens on 8080. Build-time env in the Dockerfile is a dummy set so `next build` can load `src/auth.ts`. Runtime values come only from Cloud Run. Do not set `FIRESTORE_EMULATOR_HOST` in production.

`task cloud:admin:build` reads `service_url`, `mcp_endpoint`, `admin_service_url`, and `image_repo` from the local Terraform state and passes them as image build args. The dashboard shows those four values. They are empty until the state has outputs, and they stay at the values from the last admin image build. Rebuild after a URL change. Secrets stay in Cloud Run env, not in the image.

`task cloud:admin:deploy` builds that image and runs `cloud:terraform:apply`. It does not build the MCP image, but apply does deploy an MCP image that was built and not yet applied ([Image versions](#image-versions)). Before apply, run `task cloud:terraform:plan` and confirm the diff is the admin service, its service account, and `iam_admin.tf`. The MCP service stays as it is (`max_instance_count = 1` is unchanged). Publish the MCP image first, or in the same change. An admin web pointed at an MCP image without `GET /admin/api/vocab`, `PATCH` and `DELETE /admin/api/vocab/{id}`, and `GET /admin/api/quizzes` fails the vocabulary screen and the quiz list.

### Two applies

Cloud Run's URL is not a Terraform input. Auth.js needs `NEXTAUTH_URL` (`admin_service_url`) to match the host the browser uses.

1. Set `admin_service_url` to the deterministic host `https://dynamic-prompt-admin-<PROJECT_NUMBER>.asia-northeast1.run.app` (`gcloud projects describe <id> --format='value(projectNumber)'`). Generate `nextauth_secret` with `openssl rand -hex 32`. Put the admin OAuth client id and secret in `admin_google_client_id` / `admin_google_client_secret`. None of these have a default.
2. `task cloud:admin:build`, then `task cloud:terraform:plan`, then `task cloud:terraform:apply`.
3. `task cloud:admin:url` prints the Terraform URI, which may be the legacy `*.a.run.app` host. Both hosts serve the service. `NEXTAUTH_URL` must be the host you registered as the OAuth redirect. If you change `admin_service_url`, apply a second time.

The admin web is for one administrator only and shows every owner's data. Learners never enter it, and there is no per-learner settings screen. `ADMIN_EMAIL` on the admin service comes from `admin_email`; the service does not receive `ALLOWED_EMAILS`. `MCP_ADMIN_TOKEN` is the same `mcp_admin_token`. `MCP_SERVICE_URL` is `google_cloud_run_v2_service.app.uri`.

The admin runtime service account is `dynamic-prompt-admin`, not the MCP account. It has `roles/datastore.user` on the project and `roles/storage.objectAdmin` on the data bucket. The runtime account is not an IAP member. `deletion_protection` is false: if the admin service fails, delete that service only. Do not roll back the MCP service. Vocabulary data already lives in Firestore.

### IAP for the admin web

Only `dynamic-prompt-admin` has IAP (`iap_enabled = true`). The MCP service in the same project stays public (`allUsers` invoker, no IAP), because Claude.ai cannot pass IAP and IAP cannot exempt `/mcp` by path. The admin service has no `allUsers` invoker: IAP routes all its traffic, and only IAP's service agent may invoke it. IAP's only member is `user:${admin_email}` with `roles/iap.httpsResourceAccessor`. Do not add other members in the Console; neither Cloud Run Invoker nor project Owner admits a browser.

Behind IAP, the app does not trust IAP alone. It verifies `x-goog-iap-jwt-assertion` (ES256, keys from `https://www.gstatic.com/iap/verify/public_key-jwk`, `iss` = `https://cloud.google.com/iap`, `aud` = `IAP_AUDIENCE`) and requires the JWT `email` to equal `ADMIN_EMAIL` (lowercased). It does not read the unsigned `x-goog-authenticated-user-email`. A verified request without a session gets an Auth.js session cookie and one redirect, so there is no second Google sign-in. Pages, layouts, and the admin web's API routes check the same email, not only the proxy. An empty `IAP_AUDIENCE` or a failed verification is a denial.

A project without an organization (personal Gmail) cannot use IAP's Google-managed OAuth client for an outside account, and the client cannot be created from Terraform. Do this once in the Console after the apply that enabled IAP:

1. Make sure the consent screen's audience is External (it already is for the MCP client).
2. Create a custom OAuth client for IAP. It is separate from the MCP / admin-web client below. Either let IAP make it (Security → Identity-Aware Proxy → the `dynamic-prompt-admin` resource → settings → Auto Generate Credentials), or create a "Web application" client in Google Auth Platform → Clients and add the redirect URI `https://iap.googleapis.com/v1/oauth/clientIds/<CLIENT_ID>:handleRedirect`.
3. Attach it to the admin service: in the same IAP settings dialog, or `gcloud iap settings set <file> --project=<PROJECT_ID> --resource-type=cloud-run --region=asia-northeast1 --service=dynamic-prompt-admin`, where the file holds `accessSettings.oauthSettings.clientId` / `clientSecret`. Keep that file out of the repository and delete it afterwards.

The IAP client id and secret are not Terraform variables and do not go in `terraform.tfvars`.

### OAuth clients

Terraform has two variables for the Google client that the apps use: `google_client_id` / `google_client_secret` (MCP) and `admin_google_client_id` / `admin_google_client_secret` (admin web, NextAuth). In this deployment both pairs hold the same "Web application" client. A separate client in the admin pair also works. On the shared client, keep the MCP redirect `{service_url}/auth/callback` and add:

- `http://localhost:3000/api/auth/callback/google` (local)
- `{admin_service_url}/api/auth/callback/google` (the host stored in `admin_service_url`)

In production the admin web's Google sign-in is normally not reached, because IAP's JWT creates the session. The redirect stays registered for the case where a request arrives without the JWT.

IAP needs its own custom client in addition (previous section). So the project has the app client (or two, if the admin pair is split) plus the IAP client.

There is no gcloud command for redirect URIs. Edit the client in Google Auth Platform → Clients.

### Smoke

1. `task cloud:admin:check` — `/login`, `/dashboard`, and `/api/vocab/1` all get a sign-in response (302 or 401) generated by IAP (`X-Goog-IAP-Generated-Response`), not by the app.
2. Open the admin URL as the administrator. IAP asks for Google sign-in, then the dashboard opens without a second sign-in.
3. Save a prompt YAML. The MCP process drops its config cache (`POST /admin/api/reload-config` returns success).
4. Edit one vocabulary row. The list shows the owner column.
5. Any other Google account is refused by IAP.

### Turning the quiz gate on

The gate condition (HTTP and Firestore) holds on Cloud Run, so each owner's quizzes stay `closed` until that owner has a password. Do this after `dynamic-prompt-admin` is deployed and the administrator can open `/quizzes`.

1. Confirm `QUIZ_COOKIE_SECRET` is set on the MCP service (see GCP environment). Without it, every owner stays closed even with a password.
2. On `/quizzes`, set a password for one owner (a learner's email). Owners with quizzes appear as cards; use the owner form for someone with no quiz yet. That owner's slug URLs then require that owner's password and a temporary key. Give each learner their own password out of band. The password is not stored in YAML and is not returned by MCP tools.
3. Issue a link from the same screen when a quiz should be opened (only when the row's owner is active). The raw key appears once, in that response. Reloading the list shows the slug, the expiry, and whether the key was revoked. It does not show the raw key again.
4. Revoking an owner's password raises that owner's generation and invalidates that owner's cookies before they expire; other owners keep working. Stopping one link revokes that slug's temporary keys and does not change the password.

The admin web reads the quiz list and vocabulary through the MCP admin API, and writes passwords and links only through that API. It does not open Firestore and does not write password hashes. Local `pnpm dev` does not open Firestore. Vocabulary and the quiz list are whatever backend the MCP process is using. To see emulator data, start MCP with `DATA_BACKEND=firestore` and the same `FIRESTORE_EMULATOR_HOST`.

## Learners and the administrator

| Who           | Variable         | Where it is enforced                                                                                          |
| ------------- | ---------------- | ------------------------------------------------------------------------------------------------------------- |
| Learners      | `allowed_emails` | MCP service only (`ALLOWED_EMAILS`). Empty with OAuth on = nobody gets in                                     |
| Administrator | `admin_email`    | Admin web (IAP member + `ADMIN_EMAIL` check) and MCP `reload_config`. Never admits anyone to `/mcp` by itself |

An administrator who also uses MCP is written in both. Each learner's vocabulary, quizzes, and topics are keyed by their sign-in email; the learning language is per connection; prompt YAML is shared.

To add or remove a learner:

1. Edit `allowed_emails` in `infra/terraform/terraform.tfvars` (comma-separated).
2. Before applying, confirm the value is not empty. An empty list with OAuth on rejects every account, so the deployed MCP would let no one in. If it is empty, write the learners' emails first.
3. `task cloud:terraform:plan`, then `task cloud:terraform:apply`. Cloud Run makes a new revision with the new env. No image rebuild is needed.

Do not change `ALLOWED_EMAILS` only in the Console: the next apply resets it to the tfvars value. The list is not a secret and is not kept in Secret Manager or Firestore. The consent screen's test users are not used.

HTTP with SQLite and Google OAuth is outside this design. MCP tools write under the caller's email there, but the quiz gate does not apply and browser word saves go to the empty owner.

## One-time cleanup of pre-owner data

Data written in Firestore before owners existed has no `owner` (or the old single gate document). Learners never see it, and it is not moved to any owner. The administrator may delete it once. The app never deletes it, at startup or otherwise. Run this by hand, only after checking which project you are pointing at. Local SQLite and the Firestore emulator are not part of it.

Delete these collection groups in the deployed `(default)` database:

| Collection group | Content                                                                     |
| ---------------- | --------------------------------------------------------------------------- |
| `unknown_words`  | Vocabulary, including old `{lang}__{word}` documents                        |
| `quiz_sessions`  | Quiz sessions                                                               |
| `questions`      | The question subcollection under each session (not deleted with its parent) |
| `story_topics`   | Story topics                                                                |
| `quiz_gate`      | Gate credentials, including the old `quiz_gate/credential`                  |
| `quiz_temp_keys` | Temporary keys                                                              |

Keep `counters`. Session, topic, and temporary-key ids are one sequence for every owner, and deleting the counters would hand out ids that collide with past ones. Also keep the GCS bucket (prompts, FastMCP home, archived SQLite).

The command is Firestore's bulk delete, which takes collection group ids, not paths:

```bash
gcloud firestore bulk-delete \
  --project=<PROJECT_ID> \
  --database='(default)' \
  --collection-ids=unknown_words,quiz_sessions,questions,story_topics,quiz_gate,quiz_temp_keys
gcloud firestore operations list --project=<PROJECT_ID>   # follow progress
```

This removes every document in those groups, including ones that already have an owner. Run it before learners start using the per-owner deployment, or accept that their data goes too. A cancelled operation does not restore what it already deleted. Afterwards, each learner's password has to be set again on `/quizzes`.

## Auth

MCP: FastMCP `GoogleProvider` (OAuth 2.1), protecting only `/mcp` (`/health` and the quiz UI have no Google sign-in). Cloud Run IAM grants `allUsers` → `roles/run.invoker` on the MCP service (auth is app-level, not IAM-level); the outer OAuth (`/register`, `/authorize`, `/token`) carries no Cloud Run ID token. Configured via `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`/`SERVICE_URL`/`ALLOWED_EMAILS`/`ADMIN_EMAIL` env vars on the container. `allowed_emails` (terraform var) is the learner list; empty means nobody gets in. Requires a pre-created OAuth consent screen + credentials in GCP Console, with redirect URI `{SERVICE_URL}/auth/callback`. Quiz pages are protected per owner by the quiz gate.

Admin web: IAP plus the app's `ADMIN_EMAIL` check ([IAP for the admin web](#iap-for-the-admin-web)).

`/admin/api/*` on the MCP service uses a separate bearer, `MCP_ADMIN_TOKEN`. These are not Google OAuth routes. A missing or wrong bearer is 401. `X-User-Email` is logged only. The token goes only to the admin web's server, never to a learner, because it returns every owner's data.

## Notes

- `terraform.tfvars` and `terraform.tfstate*` must stay gitignored. `mcp_admin_token`, `quiz_cookie_secret`, `nextauth_secret`, and `admin_google_client_secret` live only in `terraform.tfvars`. Locally the same cookie secret goes in `mcps/dynamic_prompt/.env` (gitignored); `.env.example` has the name only.
- `max_instance_count = 1` on the MCP Cloud Run service must not change while `FASTMCP_HOME` is on the shared GCS mount. The admin service cap is 5.
- The GCS bucket has `prevent_destroy` — survives `terraform destroy`.
- The Firestore `(default)` database has delete protection and `prevent_destroy`. Do not destroy the database to roll back. To return to SQLite, copy `gs://<bucket>/_archived/vocab.db-<date>` (and `-wal` / `-shm` if they were archived) back to `gs://<bucket>/vocab.db`, remove `DATA_BACKEND`, set `DB_PATH=/data/vocab.db`, and apply. Writes that landed in Firestore after the switch are not copied back. Dropping `MCP_ADMIN_TOKEN` is a separate env change; the database stays either way.
