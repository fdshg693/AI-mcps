# dynamic_prompt Architecture

Covers `mcps/dynamic_prompt/server/src/dynamic_prompt/` excluding the repository/DB layer (see [SCHEMA.md](SCHEMA.md)). Tool call semantics and call order are in [../TOOLS.md](../TOOLS.md); this file covers module wiring and request flow.

## Module structure

| Module                              | Responsibility                                                                                                                                                                                                                                                                                                                        |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `models.py`                         | Dataclasses (`Language`, `UserConfig`, `AppConfig`, `Instruction`) — all `frozen=True`                                                                                                                                                                                                                                                |
| `config_source.py`                  | `ConfigSource` abstraction (`LocalConfigSource` / `GCSConfigSource`) + factory, switched by `PROMPTS_URI`                                                                                                                                                                                                                             |
| `config.py`                         | YAML loading, path constants, TTL-cached `ConfigStore` (`config_store` singleton). Checks TTL on every access and auto-refreshes                                                                                                                                                                                                      |
| `config_validate.py`                | Pre-save check of one candidate file or deletion, overlaid on the other files from the active config source. Rejects load failures, unknown keys, fields a default would fill, and bools used as integers. Does not write storage                                                                                                     |
| `session.py`                        | `caller_email()` — the verified token's email (empty without a token)                                                                                                                                                                                                                                                                 |
| `language.py`                       | `resolve_language()` — turns a tool's `language` argument (code, name, or alias) into a `Language`. The server keeps no language                                                                                                                                                                                                      |
| `mcp.py`                            | The single `FastMCP("dynamic_prompt")` instance. Does not import dotenv, tools, the repository, or the quiz server                                                                                                                                                                                                                    |
| `tools/`                            | `instruction`, `vocab`, `quiz`, and `topic`. `__init__.py` imports those modules to register the 14 `@mcp.tool` functions. Each imports `mcp` from `dynamic_prompt.mcp`. DB access via `get_repo()`, passing `caller_email()` as `owner`                                                                                              |
| `main.py`                           | Entry point (`main()`). After `load_dotenv`, imports `mcp` and side-effect-imports `tools`. Transport switch (`TRANSPORT` env), `/health`, OAuth (HTTP mode), starts the quiz server through `quiz_stdio` (stdio only). HTTP does not import `quiz_stdio`. HTTP mode mounts admin routes from `admin_api.py` before the MCP catch-all |
| `admin_api.py`                      | Health, config reload, pre-save config validation, quiz-gate password/link routes, vocabulary list/update/delete, and the quiz list. Registered only when `MCP_ADMIN_TOKEN` is set. Responses omit the password, its hash, raw temporary keys, key hashes, and question text or answers. Validation does not write storage            |
| `quiz_gate.py`                      | Per-owner password check, temporary keys, signed cookie, lock tiers. Constants for TTL and lock live here, not in prompt YAML. `find_quiz_by_slug` looks up a quiz and its owner by slug for `quiz_server.py` and `admin_api.py`                                                                                                      |
| `quiz_server.py`                    | Quiz routes, SSE, browser JSON, word-save API, and `static/` beside this file. Holds the queue, event loop, and active port. `quiz_routes()` is mounted by HTTP `main.py` before `Mount("/")`. Does not start a process or kill a listener                                                                                            |
| `quiz_stdio.py`                     | stdio-only startup: port pool, stale-process kill, daemon thread, and atexit (`start_quiz_server` / `stop_quiz_server`). HTTP `main` does not import this module. Writes the queue, loop, and listen port through `quiz_server`                                                                                                       |
| `static/quiz.html` / `.css` / `.js` | Quiz UI. `/` and `/q/{slug}` share the same files. While gated, the password field is shown only when `data-gate="password"`                                                                                                                                                                                                          |
| `server/validate.py`                | Runs `config_validate` against the package-local `prompts/` only. Ignores `PROMPTS_URI`. Launched by file path, outside the import package                                                                                                                                                                                            |

`mcp.py` creates the single `FastMCP` instance. After `load_dotenv`, `main.py` imports it and side-effect-imports the `tools` package, which registers tools by importing `mcp` from `dynamic_prompt.mcp`. `init_repo()` runs at module level so repository init happens on every startup path.

## Transport modes

- **stdio** (default, Claude Desktop): `main()` calls `quiz_stdio.start_quiz_server`, which runs the quiz web server on a daemon thread (port pool 8765–8767).
- **HTTP** (`TRANSPORT=http`): `mcp.http_app(path="/mcp")` is combined with `quiz_routes()` into one Starlette app under uvicorn. `combined_lifespan` initializes the MCP session manager and calls `bind_quiz_loop` for the quiz queue. It does not set the listen port, and this branch does not import `quiz_stdio`. Single port serves `/` and `/q/{slug}` (quiz UI), `/mcp`, `/health`, `/events` (SSE), `/api/*`, `/static/`. Quiz routes are registered before `Mount("/")`. When `MCP_ADMIN_TOKEN` is set, `/admin/api/health`, `/admin/api/reload-config`, `/admin/api/validate-config`, `/admin/api/quiz-gate/*`, `/admin/api/vocab`, `/admin/api/vocab/{id}`, and `/admin/api/quizzes` are registered before that mount. Unset token: those routes are absent and startup logs a warning. HTTP startup also logs when a quiz password is set and `QUIZ_COOKIE_SECRET` is missing.

**OAuth (HTTP only)**: set via `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` → FastMCP `GoogleProvider` protects `/mcp` (not `/health` or the quiz UI). `SERVICE_URL` sets the OAuth `base_url` (default `http://localhost:8080`). Unset envs = no auth (local dev).

**Email allowlist**: `ALLOWED_EMAILS` (comma-separated, compared lowercased) makes `main.py`'s `EmailAllowlistGoogleTokenVerifier` reject Google accounts not on the list. Required scopes are `openid` and `userinfo.email` (basic scopes only). When OAuth is on and the list is empty, every account is rejected and startup logs an error. stdio and HTTP without `GOOGLE_CLIENT_ID` do not read the list. The list is the only learner gate: the consent screen's test users do not restrict basic-scope sign-in. `ADMIN_EMAIL` is a separate variable and does not admit anyone to `/mcp`; an administrator who uses MCP is also on the list.

**Caller and owner**: `session.caller_email()` reads the access token FastMCP already verified (`get_access_token().claims["email"]`, lowercased), never a raw header. Tools pass it as `owner` to every vocabulary, quiz, and topic repo call, so a learner reads and writes only their own rows. Tools that take a `session_id` (`score_free_answers`, `reissue_quiz_link`) answer "No quiz session" when the session belongs to someone else. Without a token the email is empty and nothing is narrowed (see [SCHEMA.md](SCHEMA.md#owners)).

**Quiz server port management** (`quiz_stdio.py`, stdio only): `start_quiz_server()` tries the port pool in order; if occupied, kills the stale process via `netstat`+`taskkill` (Windows) / `lsof`+`kill` (Unix) and retries. Graceful shutdown via `atexit` + `uvicorn.Server.should_exit`. The listen port is stored on `quiz_server` and read with `get_active_port()`. HTTP does not import this module.

**Gotcha**: `fastmcp run <file>` double-instantiates `mcp` (tools become 0). Always launch via `uv run dynamic_prompt` (the entry point). See `memo/CLAUDE_DESKTOPでの使い方.md` at the repo root.

## Quiz Web UI

**Multiple choice**: `send_quiz` → DB save + SSE push → browser radio-button UI → user submits → web server scores immediately → `get_quiz_results` → feeds `answer_words`.

**Free answer** (two-phase — AI grades afterward): `send_free_quiz` → DB save + SSE push → browser textarea UI → saved unscored → `get_unscored_quizzes` → AI compares to `model_answer` → `score_free_answers` → `get_quiz_results` → feeds `answer_words`.

- `/` is the stdio root page: real-time push via the single in-memory SSE queue, with `/api/pending` (latest unanswered session) as the fallback on page load. The queue is not shared across Cloud Run instances.
- `/q/{slug}` reads that one session from the DB via `GET /api/quizzes/{slug}` and does not open `/events` or `/api/pending`. `send_quiz` / `send_free_quiz` return the full URL (`SERVICE_URL` in HTTP mode, `http://127.0.0.1:{port}` in stdio). `reissue_quiz_link` adds a new temporary key to that same session and does not copy the questions.
- Browser JSON and SSE before submit omit `correct_index` and `model_answer`. The submit response omits `model_answer` and keeps `correct_index` so the page can highlight the right choice. Scoring values stay in the repository. MCP tools that grade free answers still receive `model_answer`. The gated page never embeds the question JSON in HTML.

### Quiz gate

The gate applies only when `TRANSPORT=http` and `DATA_BACKEND=firestore` (`deployment_can_gate()`). Outside that condition — stdio, or any SQLite backend — `access_mode` is `open` for every owner and the quiz UI needs no login or password. Inside it, there is no `open` and no shared password. Each quiz is checked against its owner's credential, found from the slug (`slug_owner`):

| Mode     | Owner's credential                                      | Result                                                                             |
| -------- | ------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `gated`  | password hash set and `QUIZ_COOKIE_SECRET` set          | temporary key, then that owner's password, then a cookie                           |
| `closed` | no password (never set or revoked), or no cookie secret | no quiz data. `send_quiz` still saves and says no password is set for this account |

Learners do not sign in to the quiz page; the password and temporary key are the gate. Startup logs when some owner has a password and `QUIZ_COOKIE_SECRET` is missing.

Temporary keys and the cookie lifetime live in `quiz_gate.py` (`TEMP_KEY_TTL` 24h, `COOKIE_TTL` 12h). Lock tiers are there too: 5 failures lock for 1 minute, 10 for 15 minutes, 20 for 1 hour. They are not in prompt YAML. Failure counts and locks are per owner, so one learner's wrong guesses do not lock another learner's quizzes. The password hash is scrypt. The temporary key is a server random; only its SHA-256 is stored. Comparisons use `hmac.compare_digest`.

While gated, a slug page shows the password field only when the query key matches a live key for that slug. Anything else is 404 and does not increment the failure count. Only a wrong password increments it, and the password is compared with the slug owner's hash only. Success sets an httpOnly cookie (`Path=/`, `SameSite=Lax`, `Secure` only on HTTPS) whose payload is `{base64url(owner)}.{generation}.{expiry}`, signed with `QUIZ_COOKIE_SECRET`, and redirects to `/q/{slug}` with the key removed. The pre-owner cookie format (generation and expiry only) no longer opens. The key stays valid until expiry or revoke so a reload before the cookie is stored still works.

After that, quiz JSON is returned only by `GET /api/quizzes/{slug}` and `POST /api/quizzes/{slug}/submit`, and only when the cookie's owner is the slug's owner, its generation matches that owner's current generation, and that slug still has at least one live key. A cookie from one owner does not open another owner's slug. `POST /api/save_words` requires a valid cookie (no live key needed) and writes to the cookie's owner; without `QUIZ_COOKIE_SECRET` it is 404. `/` (idle shell), `/events`, `/api/pending`, and integer-id `POST /api/submit` do not return quiz data even with a cookie. `/static`, `/health`, and `/mcp` are unchanged. SSE is used only in `open`.

Outside the gate condition, `POST /api/save_words` writes to the empty owner. HTTP with SQLite plus Google OAuth is therefore not a supported multi-user setup: MCP tools write under the caller's email, while browser word saves land under the empty owner.

Admin writes (set, update, revoke an owner's password, issue and revoke links) are the bearer routes in [SCHEMA.md](SCHEMA.md#quiz-gate-admin-api). The raw password is not stored or returned. The raw temporary key appears only in the issue response and in the tool URL.

- Cross-thread comms: `asyncio.Queue` + `asyncio.run_coroutine_threadsafe()` (sync MCP tool → async SSE).
- Word save: browser form → `POST /api/save_words` → DB directly; picked up by the next `get_words` call (async hand-off).

| Method | Path                         | Description                                                                                                                                           |
| ------ | ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET    | `/`                          | serve quiz.html. Inside the gate condition, the page is idle and does not load a quiz                                                                 |
| GET    | `/q/{slug}`                  | open: load that slug. gated: password form only with a live `?k=`, otherwise the shell when the cookie and a live key allow it, else 404. closed: 404 |
| POST   | `/api/quizzes/{slug}/unlock` | check the slug owner's password. 303 to `/q/{slug}` and set that owner's cookie. Wrong key or closed owner is 404                                     |
| GET    | `/events`                    | SSE push on the open root page. 404 inside the gate condition                                                                                         |
| GET    | `/api/pending`               | latest unanswered quiz when open. `{}` inside the gate condition                                                                                      |
| GET    | `/api/quizzes/{slug}`        | one session, answers stripped. Gated: the owner's cookie + live key required. Closed: 404                                                             |
| POST   | `/api/quizzes/{slug}/submit` | submit that slug. Gated: the owner's cookie + live key required. Closed: 404                                                                          |
| POST   | `/api/submit`                | submit by integer id when open. 404 inside the gate condition                                                                                         |
| POST   | `/api/save_words`            | save words. Inside the gate condition, a valid cookie is required and the words go to the cookie's owner                                              |

## Configuration-driven design

Behavior is driven by YAML under the package-root `prompts/` (or GCS, see below): `user_config.yaml`, `app_config.yaml`, `instructions.yaml` (templates + declared variable scopes), `languages/*.yaml` (+ `_default.yaml` fallback).

**External storage (`PROMPTS_URI`)**: `config_source.py` abstracts local filesystem vs. GCS.

| `PROMPTS_URI`        | Behavior                                                       |
| -------------------- | -------------------------------------------------------------- |
| unset (default)      | `LocalConfigSource` reads the package-root `prompts/`          |
| `/abs/path`          | `LocalConfigSource` reads that path                            |
| `gs://bucket/prefix` | `GCSConfigSource` (google-cloud-storage SDK) reads that prefix |

`write_text(relative_path, text)` uses the same key as `read_text`. Local writes UTF-8 and creates parent directories. GCS uploads with `Content-Type: application/yaml`.

**Admin reload**: `POST /admin/api/reload-config` with `Authorization: Bearer <MCP_ADMIN_TOKEN>` calls `config_store.reload()` and returns 202. A failed reload returns 500 with the error text. A missing or mismatched bearer returns 401. `X-User-Email` is logged when present and is not an authorization check. `GET /admin/api/health` returns 200 under the same bearer. Comparison uses `hmac.compare_digest`.

**Pre-save validation**: `POST /admin/api/validate-config` uses the same bearer. The body is `{"path", "content"}` for a replacement, or `{"path", "delete": true}` for a deletion. The server overlays that candidate on the files from the running config source (`config_store.source`) and does not write. `200 {"ok": true}` means the resulting set would load. `400 {"errors": ["..."]}` is a list of short reasons; a 200 body never carries those reasons. `languages/_default.yaml` and the three root files (`user_config.yaml`, `app_config.yaml`, `instructions.yaml`) cannot be deleted. Another language file can be deleted when the remaining set passes.

Cloud Run sets `PROMPTS_URI=gs://${project_id}-dp-data/prompts`; upload via `task cloud:prompts:upload` (`gsutil rsync`, from the package root). `server/validate.py` checks the package-local `prompts/` only and ignores `PROMPTS_URI`. Do not delete `languages/_default.yaml`; unregistered languages read it directly.

**TTL cache**: `ConfigStore` checks TTL on every access and reloads in the background when expired (`CONFIG_TTL_SECONDS`, default 60s, `<=0` disables auto-refresh). A failed reload keeps serving the stale cache rather than crashing.

**`ConfigStore` (mutable wrapper over frozen dataclasses)**: the dataclasses stay `frozen=True`; `ConfigStore` exposes `user_config`/`app_config`/`languages`/`instructions` as `@property`, checking TTL on access.

- `config_store.reload()` — force immediate reload, ignoring TTL
- `config_store.update_user_config(**kwargs)` / `update_app_config(**kwargs)` — temporary field overrides, discarded on the next auto-refresh or `reload()`
- `config_store.format_language_codes()` — comma-separated registered language codes

MCP tool `reload_config` triggers `reload()` from the AI side (edit YAML externally → apply immediately). When the call carries an email (Google OAuth), it runs only if that email equals `ADMIN_EMAIL`; anyone else, or any caller when `ADMIN_EMAIL` is empty, gets a refusal and the cache is not touched. The tool stays in the tool list for everyone. stdio and HTTP without OAuth run it as before. All modules access config only through the `config_store` singleton — no module-level constants.

The YAML set, `config_store`, `quiz_server_port`, `quiz_server_port_pool_size`, and `vocab_get_limit` are shared by every learner on the process. There is no per-user config.

## Template rendering

Instructions use `str.format_map()` with `{variable}` placeholders. Each instruction declares which variable groups it needs (`user_config`, `language`). `_VAR_RESOLVERS` (`tools/instruction.py`) maps group names to functions pulling from `config_store.user_config`; the `language` group is filled from the `language` argument of `get_instruction`.

## Session state

The server does not remember the target language. Every tool that depends on it takes a `language` argument, and `resolve_language()` (`language.py`) resolves it on each call; `determine_language` only looks up the code to pass. An unregistered name falls back to the `_default` profile and is used as the code as written, so callers must pass the same spelling each time.

The reason is the protocol. Since MCP `2026-07-28`, which fastmcp 4 negotiates by default, every request is its own connection: a value tied to the `ServerSession`, or stored with `Context.set_state`, is gone on the next call. Older clients still open a session, and the server cannot choose which protocol a client uses. The alternatives in fastmcp 4 were rejected: `UserSession` keeps one value per user, so two conversations in different languages would mix, and `SessionId` also needs an argument while its state is lost when Cloud Run stops the instance.

## Adding a new language

1. Create `prompts/languages/<code>.yaml` following `en.yaml`/`fr.yaml`.
2. Run `server/validate.py` to confirm fields match expectations.

## Adding a new instruction

1. Add an entry to `instructions.yaml` with `requires_language`, `variables` (group name → field list), and `template`.
2. Ensure every `{placeholder}` maps to a field in the relevant dataclass.
3. Escape literal `{`/`}` as `{{`/`}}` (`str.format_map()` would otherwise treat them as placeholders).
4. Run `server/validate.py`.
