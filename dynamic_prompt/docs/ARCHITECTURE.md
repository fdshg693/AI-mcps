# dynamic_prompt Architecture

Covers `mcps/dynamic_prompt/server/src/dynamic_prompt/` excluding the repository/DB layer (see [SCHEMA.md](SCHEMA.md)). Tool call semantics and call order are in [../TOOLS.md](../TOOLS.md); this file covers module wiring and request flow.

## Module structure

| Module                              | Responsibility                                                                                                                                                                                                                                                                                                                        |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `models.py`                         | Dataclasses (`Language`, `UserConfig`, `AppConfig`, `Instruction`) — all `frozen=True`                                                                                                                                                                                                                                                |
| `config_source.py`                  | `ConfigSource` abstraction (`LocalConfigSource` / `GCSConfigSource`) + factory, switched by `PROMPTS_URI`                                                                                                                                                                                                                             |
| `config.py`                         | YAML loading, path constants, TTL-cached `ConfigStore` (`config_store` singleton). Checks TTL on every access and auto-refreshes                                                                                                                                                                                                      |
| `config_validate.py`                | Pre-save check of one candidate file or deletion, overlaid on the other files from the active config source. Rejects load failures, unknown keys, fields a default would fill, and bools used as integers. Does not write storage                                                                                                     |
| `session.py`                        | `_Session` class + singleton — holds the current target language                                                                                                                                                                                                                                                                      |
| `mcp.py`                            | The single `FastMCP("dynamic_prompt")` instance. Does not import dotenv, tools, the repository, or the quiz server                                                                                                                                                                                                                    |
| `tools/`                            | `instruction`, `vocab`, `quiz`, and `topic`. `__init__.py` imports those modules to register the 14 `@mcp.tool` functions. Each imports `mcp` from `dynamic_prompt.mcp`. DB access via `get_repo()`                                                                                                                                   |
| `main.py`                           | Entry point (`main()`). After `load_dotenv`, imports `mcp` and side-effect-imports `tools`. Transport switch (`TRANSPORT` env), `/health`, OAuth (HTTP mode), starts the quiz server through `quiz_stdio` (stdio only). HTTP does not import `quiz_stdio`. HTTP mode mounts admin routes from `admin_api.py` before the MCP catch-all |
| `admin_api.py`                      | Health, config reload, pre-save config validation, quiz-gate password/link routes, vocabulary list/update/delete, and the quiz list. Registered only when `MCP_ADMIN_TOKEN` is set. Responses omit the password, its hash, raw temporary keys, key hashes, and question text or answers. Validation does not write storage            |
| `quiz_gate.py`                      | Password check, temporary keys, signed cookie, lock tiers. Constants for TTL and lock live here, not in prompt YAML                                                                                                                                                                                                                   |
| `quiz_server.py`                    | Quiz routes, SSE, browser JSON, word-save API, and `static/` beside this file. Holds the queue, event loop, and active port. `quiz_routes()` is mounted by HTTP `main.py` before `Mount("/")`. Does not start a process or kill a listener                                                                                            |
| `quiz_stdio.py`                     | stdio-only startup: port pool, stale-process kill, daemon thread, and atexit (`start_quiz_server` / `stop_quiz_server`). HTTP `main` does not import this module. Writes the queue, loop, and listen port through `quiz_server`                                                                                                       |
| `static/quiz.html` / `.css` / `.js` | Quiz UI. `/` and `/q/{slug}` share the same files. While gated, the password field is shown only when `data-gate="password"`                                                                                                                                                                                                          |
| `server/validate.py`                | Runs `config_validate` against the package-local `prompts/` only. Ignores `PROMPTS_URI`. Launched by file path, outside the import package                                                                                                                                                                                            |

`mcp.py` creates the single `FastMCP` instance. After `load_dotenv`, `main.py` imports it and side-effect-imports the `tools` package, which registers tools by importing `mcp` from `dynamic_prompt.mcp`. `init_repo()` runs at module level so repository init happens on every startup path.

## Transport modes

- **stdio** (default, Claude Desktop): `main()` calls `quiz_stdio.start_quiz_server`, which runs the quiz web server on a daemon thread (port pool 8765–8767).
- **HTTP** (`TRANSPORT=http`): `mcp.http_app(path="/mcp")` is combined with `quiz_routes()` into one Starlette app under uvicorn. `combined_lifespan` initializes the MCP session manager and calls `bind_quiz_loop` for the quiz queue. It does not set the listen port, and this branch does not import `quiz_stdio`. Single port serves `/` and `/q/{slug}` (quiz UI), `/mcp`, `/health`, `/events` (SSE), `/api/*`, `/static/`. Quiz routes are registered before `Mount("/")`. When `MCP_ADMIN_TOKEN` is set, `/admin/api/health`, `/admin/api/reload-config`, `/admin/api/validate-config`, `/admin/api/quiz-gate/*`, `/admin/api/vocab`, `/admin/api/vocab/{id}`, and `/admin/api/quizzes` are registered before that mount. Unset token: those routes are absent and startup logs a warning. HTTP startup also logs when a quiz password is set and `QUIZ_COOKIE_SECRET` is missing.

**OAuth (HTTP only)**: set via `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` → FastMCP `GoogleProvider` protects `/mcp` (not `/health` or the quiz UI). `SERVICE_URL` sets the OAuth `base_url` (default `http://localhost:8080`). Unset envs = no auth (local dev).

**Email allowlist**: `ALLOWED_EMAILS` (comma-separated) makes `main.py`'s `EmailAllowlistGoogleTokenVerifier` reject Google accounts not on the list (adds `userinfo.email` to required scopes). Unset = warn + allow all (backward compatible).

**Quiz server port management** (`quiz_stdio.py`, stdio only): `start_quiz_server()` tries the port pool in order; if occupied, kills the stale process via `netstat`+`taskkill` (Windows) / `lsof`+`kill` (Unix) and retries. Graceful shutdown via `atexit` + `uvicorn.Server.should_exit`. The listen port is stored on `quiz_server` and read with `get_active_port()`. HTTP does not import this module.

**Gotcha**: `fastmcp run <file>` double-instantiates `mcp` (tools become 0). Always launch via `uv run dynamic_prompt` (the entry point). See `memo/CLAUDE_DESKTOPでの使い方.md` at the repo root.

## Quiz Web UI

**Multiple choice**: `send_quiz` → DB save + SSE push → browser radio-button UI → user submits → web server scores immediately → `get_quiz_results` → feeds `answer_words`.

**Free answer** (two-phase — AI grades afterward): `send_free_quiz` → DB save + SSE push → browser textarea UI → saved unscored → `get_unscored_quizzes` → AI compares to `model_answer` → `score_free_answers` → `get_quiz_results` → feeds `answer_words`.

- `/` is the stdio root page: real-time push via the single in-memory SSE queue, with `/api/pending` (latest unanswered session) as the fallback on page load. The queue is not shared across Cloud Run instances.
- `/q/{slug}` reads that one session from the DB via `GET /api/quizzes/{slug}` and does not open `/events` or `/api/pending`. `send_quiz` / `send_free_quiz` return the full URL (`SERVICE_URL` in HTTP mode, `http://127.0.0.1:{port}` in stdio). `reissue_quiz_link` adds a new temporary key to that same session and does not copy the questions.
- Browser JSON and SSE before submit omit `correct_index` and `model_answer`. The submit response omits `model_answer` and keeps `correct_index` so the page can highlight the right choice. Scoring values stay in the repository. MCP tools that grade free answers still receive `model_answer`. The gated page never embeds the question JSON in HTML.

### Quiz gate

The gate is on only when `TRANSPORT=http` and `DATA_BACKEND=firestore` and `quiz_gate_credential.password_hash` is set. stdio, a non-Firestore backend, and a public server with no password (generation 0, no hash) keep the unauthenticated quiz UI. Revoked (generation ≥ 1, no hash) returns no quiz data. A configured password with no `QUIZ_COOKIE_SECRET` also returns no quiz data; startup logs the reason.

Temporary keys and the cookie lifetime live in `quiz_gate.py` (`TEMP_KEY_TTL` 24h, `COOKIE_TTL` 12h). Lock tiers are there too: 5 failures lock for 1 minute, 10 for 15 minutes, 20 for 1 hour. They are not in prompt YAML. The password hash is scrypt. The temporary key is a server random; only its SHA-256 is stored. Comparisons use `hmac.compare_digest`.

While the gate is on, a slug page shows the password field only when the query key matches a live key for that slug. Anything else is 404 and does not increment the failure count. Only a wrong password increments it. Success sets an httpOnly cookie (`Path=/`, `SameSite=Lax`, `Secure` only on HTTPS) whose payload is the password generation and an expiry, signed with `QUIZ_COOKIE_SECRET`, and redirects to `/q/{slug}` with the key removed. The key stays valid until expiry or revoke so a reload before the cookie is stored still works.

After that, quiz JSON is returned only by `GET /api/quizzes/{slug}` and `POST /api/quizzes/{slug}/submit`, and only when the cookie generation matches and that slug still has at least one live key. `POST /api/save_words` requires the cookie and does not require a live key. `/`, `/events`, `/api/pending`, and integer-id `POST /api/submit` do not return quiz data even with a cookie. `/static`, `/health`, and `/mcp` are unchanged. SSE is not pushed while the gate is on or revoked.

Admin writes (set, update, revoke password, issue and revoke links) are the bearer routes in [SCHEMA.md](SCHEMA.md). The raw password is not stored or returned. The raw temporary key appears only in the issue response and in the tool URL.

- Cross-thread comms: `asyncio.Queue` + `asyncio.run_coroutine_threadsafe()` (sync MCP tool → async SSE).
- Word save: browser form → `POST /api/save_words` → DB directly; picked up by the next `get_words` call (async hand-off).

| Method | Path                         | Description                                                                                                                              |
| ------ | ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| GET    | `/`                          | serve quiz.html. While gated, the page is idle and does not load a quiz                                                                  |
| GET    | `/q/{slug}`                  | open: load that slug. gated: password form only with a live `?k=`, otherwise the shell when the cookie and a live key allow it, else 404 |
| POST   | `/api/quizzes/{slug}/unlock` | check password. 303 to `/q/{slug}` and set the cookie. Wrong key is 404                                                                  |
| GET    | `/events`                    | SSE push on the open root page. 404 while gated or revoked                                                                               |
| GET    | `/api/pending`               | latest unanswered quiz when open. `{}` while gated or revoked                                                                            |
| GET    | `/api/quizzes/{slug}`        | one session, answers stripped. While gated, cookie + live key required                                                                   |
| POST   | `/api/quizzes/{slug}/submit` | submit that slug. While gated, cookie + live key required                                                                                |
| POST   | `/api/submit`                | submit by integer id when open. 404 while gated or revoked                                                                               |
| POST   | `/api/save_words`            | save words. While gated, the cookie is required                                                                                          |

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

MCP tool `reload_config` triggers `reload()` from the AI side (edit YAML externally → apply immediately). All modules access config only through the `config_store` singleton — no module-level constants.

## Template rendering

Instructions use `str.format_map()` with `{variable}` placeholders. Each instruction declares which variable groups it needs (`user_config`, `language`). `_VAR_RESOLVERS` (`tools/instruction.py`) maps group names to functions pulling from `config_store.user_config` or `session.lang`.

## Session state

`_Session` (`session.py`) holds the current target language. Tools like `get_instruction` require a language to be set first via `determine_language`.

## Adding a new language

1. Create `prompts/languages/<code>.yaml` following `en.yaml`/`fr.yaml`.
2. Run `server/validate.py` to confirm fields match expectations.

## Adding a new instruction

1. Add an entry to `instructions.yaml` with `requires_language`, `variables` (group name → field list), and `template`.
2. Ensure every `{placeholder}` maps to a field in the relevant dataclass.
3. Escape literal `{`/`}` as `{{`/`}}` (`str.format_map()` would otherwise treat them as placeholders).
4. Run `server/validate.py`.
