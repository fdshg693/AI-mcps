# dynamic_prompt Repository Layer & Schema

Covers `mcps/dynamic_prompt/src/dynamic_prompt/repo/` and `migrate_to_firestore.py`.

## Repository abstraction

Data access is abstracted behind `repo/` (introduced in Phase 1). Callers (`tools.py`, `quiz_server.py`, `main.py`, `admin_api.py`) get the singleton `RepoBundle` (`vocab` / `quiz` / `topic` / `gate`) via `get_repo()` and never depend on the concrete backend. `main.py` calls `init_repo(DATA_BACKEND)` at module level at startup.

| Module                    | Responsibility                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `repo/base.py`            | `VocabRepo` / `QuizRepo` / `TopicRepo` / `QuizAccessRepo` Protocols + `RepoBundle` (`vocab` / `quiz` / `topic` / `gate`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `repo/sqlite_repo/`       | SQLite implementation, split by responsibility: `connection.py` (`DB_PATH`, `_connect_db`), `schema.py` (table defs + `_MIGRATIONS`/`init_db`), `vocab.py` (word status transitions + `SqliteVocabRepo`), `quiz.py` (MC + free quiz + `SqliteQuizRepo`), `topic.py` (`SqliteTopicRepo`). Module-level functions are the sole source of SQL; the `Sqlite*Repo` classes are thin OO wrappers. The package root exports only `build_sqlite_repo`                                                                                                                                                                                                                                                                                                                                |
| `repo/firestore_repo/`    | Firestore implementation, split by responsibility: `support.py` (ISO conversion, integer id counters, collection names, gate document id), `vocab.py` (`FirestoreVocabRepo`, `_word_doc_id`), `quiz.py` (`FirestoreQuizRepo`), `topic.py` (`FirestoreTopicRepo`), `gate.py` (credential helpers + `FirestoreQuizAccessRepo`). Return shapes match SQLite exactly (timestamps as ISO 8601 strings, integer ids). `session_id`/`topic_id` are minted via a transactional `counters/{name}` document (no auto-id strings). Avoids composite indexes — filters/sorts/samples in Python (personal-scale data). Uses the sync `firestore.Client` (not `AsyncClient`). The package root does not re-export classes or constants; `build_firestore_repo` stays in `repo/__init__.py` |
| `repo/__init__.py`        | `init_repo(backend)` / `get_repo()`. Backend selected by `DATA_BACKEND` env (default `sqlite`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `migrate_to_firestore.py` | SQLite → Firestore migration (`python -m dynamic_prompt.migrate_to_firestore --source <db> --project <id> [--dry-run]`). 500-row batches, preserves original integer ids as document ids, sets counters to the max, verifies row counts post-write (exits 1 on mismatch)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |

**Firestore backend**: enable with `DATA_BACKEND=firestore`. Local verification: start `gcloud beta emulators firestore start --host-port=127.0.0.1:8085` (needs Java), set `FIRESTORE_EMULATOR_HOST`/`GOOGLE_CLOUD_PROJECT`, run `pytest src/dynamic_prompt/tests/test_repo_contract.py`.

## SQLite specifics

WAL journaling (`vocab.db`). `DB_PATH` overridable via env (default `src/dynamic_prompt/vocab.db`). `init_db()` (= `vocab.init()`) runs schema creation + migrations once at server startup. Each tool call gets a fresh connection for thread safety (`_connect_db`).

**Migration system**: `schema_version` table tracks the applied version. `_MIGRATIONS` is a list of `(version, description, func)`; `_migrate()` applies only unapplied versions in order (idempotent). To add one: define `_migration_NNN(db)` and append it to `_MIGRATIONS` with the next sequential version.

## Tables

**`unknown_words`**: `id` PK, `lang`, `word` (lowercase, UNIQUE with lang), `context`, `status` (`unlearned`/`wrong`/`memory_test`, default `unlearned`), `reviewed_at`, `created_at`.

**`quiz_sessions`**: `id` PK, `lang`, `title`, `slug`, `created_at`, `submitted_at` (NULL = pending), `scored_at` (NULL = unscored free-answer or MC-only).

`slug` is a URL-safe 128-bit random (`secrets.token_urlsafe(16)`), separate from the integer `id`. SQLite migration 4 adds the column, backfills existing rows, and creates unique index `idx_quiz_sessions_slug`. Firestore stores the same field on `quiz_sessions/{session_id}` — the document id stays `str(session_id)`. Lookup is a single-field equality on `slug` (automatic index, no composite index). On Firestore init, documents missing `slug` are updated in place. `migrate_to_firestore.py` is unchanged; a re-run overwrites documents, and the next process start fills any slug that is still missing.

**`quiz_questions`**: `id` PK, `session_id` FK, `question_index` (UNIQUE with session_id), `question_text`, `choices` (JSON array, `'[]'` for free), `correct_index` (0 for free), `user_answer`, `is_correct`, `question_type` (`mc`/`free`), `model_answer`, `user_answer_text`.

**`story_topics`**: `id` PK, `lang`, `topic`, `summary` (default `''`), `created_at`.

**`quiz_gate_credential`**: one row (`id = 1`). `password_hash` (scrypt string, NULL when unset or revoked), `generation` (0 when unset), `updated_at`, `failure_count`, `locked_until`. Unset is generation 0 and no hash. Revoked is generation ≥ 1 and no hash. Setting, updating, and revoking the password all increment `generation` and clear the failure count. The raw password is never stored. SQLite migration 5 creates the table. Firestore stores the same fields on `quiz_gate/credential`. Failure increments run in a transaction (SQLite `BEGIN IMMEDIATE`, Firestore transaction) so another connection sees the new count and lock deadline.

**`quiz_temp_keys`**: `id` PK, `key_hash` (SHA-256 hex, unique), `slug`, `session_id`, `expires_at`, `revoked_at` (NULL = not revoked), `created_at`. The raw key is not stored. Lookup is a single-field equality on `slug` (SQLite index `idx_quiz_temp_keys_slug`; Firestore single-field index, no composite). A key is live when `revoked_at` is NULL and `expires_at` is still in the future. Revoking a slug sets `revoked_at` on every not-yet-revoked row for that slug. Firestore collection is `quiz_temp_keys/{id}` with the same integer id.

Timestamps on both gate tables are UTC `YYYY-MM-DD HH:MM:SS` strings, not Firestore `Timestamp` objects, so both backends compare them the same way.

## Quiz gate admin API

Bearer `MCP_ADMIN_TOKEN`, same as the other admin routes. Absent token means the routes are not registered. Responses never include `password_hash`, the raw password, or a raw temporary key except the one-time `url` from link issue.

| Method | Path                                | Body         | Success                                                                                                                                                                                             |
| ------ | ----------------------------------- | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET    | `/admin/api/quiz-gate`              |              | `{state, generation, updated_at, failure_count, locked_until}`. `state` is `unset`, `active`, or `revoked`                                                                                          |
| POST   | `/admin/api/quiz-gate/password`     | `{password}` | same public object, `state=active`, generation incremented. Empty password is 400 `password_required`                                                                                               |
| POST   | `/admin/api/quiz-gate/revoke`       |              | same public object, `state=revoked`, hash cleared, generation incremented                                                                                                                           |
| POST   | `/admin/api/quiz-gate/links`        | `{slug}`     | `{url, expires_at, slug}` when the gate is active. `url` is `{SERVICE_URL}/q/{slug}?k={raw}` and is the only place the raw key appears. Unknown slug is 404. Gate not active is 409 `gate_inactive` |
| POST   | `/admin/api/quiz-gate/links/revoke` | `{slug}`     | `{slug, revoked}` — count of keys just stopped. Unknown slug is 404                                                                                                                                 |

`SERVICE_URL` defaults to `http://localhost:8080` when unset. The admin web (step 3) calls these routes; it does not write the hash itself.

**`schema_version`**: `version` PK, `description`, `applied_at`.

## Word status levels

```
save → [unlearned]
         ├─ correct → DELETE
         └─ wrong   → [wrong]
                       ├─ correct → [memory_test] (hidden for configured period)
                       └─ wrong   → stays [wrong]
                                     ├─ correct (after period) → DELETE
                                     └─ wrong (after period)   → [wrong]
```

`memory_test_period_hours` in `user_config.yaml` controls the hide duration (default 24h).
