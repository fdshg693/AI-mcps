"""管理 REST の認証とステータス。実サーバは起動しない。"""

from __future__ import annotations

import asyncio
import logging

import httpx
import pytest
from starlette.applications import Starlette

from dynamic_prompt.admin_api import build_admin_routes


def _client(app: Starlette) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    )


def _app() -> Starlette:
    return Starlette(routes=build_admin_routes())


class TestBuildAdminRoutes:
    def test_unset_token_returns_no_routes(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ):
        monkeypatch.delenv("MCP_ADMIN_TOKEN", raising=False)
        with caplog.at_level(logging.WARNING):
            routes = build_admin_routes()
        assert routes == []
        assert "MCP_ADMIN_TOKEN" in caplog.text

    def test_blank_token_returns_no_routes(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "   ")
        assert build_admin_routes() == []


class TestAdminAuth:
    def test_missing_bearer_is_401(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get("/admin/api/health")

        response = asyncio.run(_run())
        assert response.status_code == 401

    def test_wrong_bearer_is_401(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get(
                    "/admin/api/health",
                    headers={"Authorization": "Bearer other"},
                )

        response = asyncio.run(_run())
        assert response.status_code == 401
        assert response.json()["error"] == "unauthorized"

    def test_email_header_does_not_authorize(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get(
                    "/admin/api/health",
                    headers={"X-User-Email": "admin@example.com"},
                )

        response = asyncio.run(_run())
        assert response.status_code == 401

    def test_health_ok_logs_email(
        self,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get(
                    "/admin/api/health",
                    headers={
                        "Authorization": "Bearer secret",
                        "X-User-Email": "admin@example.com",
                    },
                )

        with caplog.at_level(logging.INFO):
            response = asyncio.run(_run())
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert "admin@example.com" in caplog.text


class TestReloadConfig:
    def test_reload_returns_202(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        calls: list[str] = []

        def _reload() -> None:
            calls.append("reload")

        monkeypatch.setattr("dynamic_prompt.config.config_store.reload", _reload)

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/reload-config",
                    headers={"Authorization": "Bearer secret"},
                )

        response = asyncio.run(_run())
        assert response.status_code == 202
        assert response.json() == {"status": "reloaded"}
        assert calls == ["reload"]

    def test_reload_failure_is_500_with_reason(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        def _reload() -> None:
            raise RuntimeError("yaml broken")

        monkeypatch.setattr("dynamic_prompt.config.config_store.reload", _reload)

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/reload-config",
                    headers={"Authorization": "Bearer secret"},
                )

        response = asyncio.run(_run())
        assert response.status_code == 500
        assert response.json()["error"] == "yaml broken"


class _MemorySource:
    def __init__(self, files: dict[str, str]) -> None:
        self.files = dict(files)
        self.writes: list[str] = []

    def read_text(self, relative_path: str) -> str:
        return self.files[relative_path]

    def write_text(self, relative_path: str, text: str) -> None:
        self.writes.append(relative_path)

    def list_yaml(self, subdir: str) -> list[str]:
        prefix = subdir.strip("/") + "/"
        return sorted(
            path for path in self.files if path.startswith(prefix) and path.endswith(".yaml")
        )


def _valid_config_files() -> dict[str, str]:
    return {
        "user_config.yaml": "native_language: ja\nmemory_test_period_hours: 24\n",
        "app_config.yaml": (
            "vocab_get_limit: 5\nquiz_server_port: 8765\nquiz_server_port_pool_size: 3\n"
        ),
        "instructions.yaml": (
            "init:\n"
            "  description: start\n"
            '  template: "Hello {native_language}"\n'
            "  requires_language: false\n"
            "  variables:\n"
            "    user_config: [native_language]\n"
        ),
        "languages/_default.yaml": (
            "code: _default\nlabel: Unknown\nuser_level: beginner\nteaching_guide: simple\n"
        ),
        "languages/en.yaml": (
            "code: en\nlabel: English\nuser_level: native\nteaching_guide: explain\n"
        ),
    }


class TestValidateConfig:
    def test_missing_bearer_is_401(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/validate-config", json={"path": "user_config.yaml"}
                )

        response = asyncio.run(_run())
        assert response.status_code == 401

    def test_invalid_is_400_and_does_not_write(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        source = _MemorySource(_valid_config_files())
        before = dict(source.files)
        monkeypatch.setattr("dynamic_prompt.config.config_store._source", source)

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/validate-config",
                    headers=_auth(),
                    json={"path": "user_config.yaml", "content": "native_language: ja\n"},
                )

        response = asyncio.run(_run())
        assert response.status_code == 400
        errors = response.json()["errors"]
        assert isinstance(errors, list)
        assert errors
        assert all(isinstance(item, str) for item in errors)
        assert source.writes == []
        assert source.files == before

    def test_valid_is_200_and_does_not_write(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        source = _MemorySource(_valid_config_files())
        before = dict(source.files)
        monkeypatch.setattr("dynamic_prompt.config.config_store._source", source)
        content = source.files["languages/en.yaml"]

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/validate-config",
                    headers=_auth(),
                    json={"path": "languages/en.yaml", "content": content},
                )

        response = asyncio.run(_run())
        assert response.status_code == 200
        body = response.json()
        assert body == {"ok": True}
        assert "errors" not in body
        assert source.writes == []
        assert source.files == before


def _auth(token: str = "secret") -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestQuizGateAdmin:
    def test_missing_bearer_is_401(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get("/admin/api/quiz-gate")

        response = asyncio.run(_run())
        assert response.status_code == 401

    def test_set_password_omits_secret_and_revoke_advances_generation(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        password = "s3cret-password"

        async def _run() -> list[httpx.Response]:
            async with _client(_app()) as client:
                no_owner = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"password": password},
                )
                empty = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"owner": "a@example.com", "password": "   "},
                )
                created = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"owner": " A@Example.com ", "password": password},
                )
                other = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"owner": "b@example.com", "password": "other-password"},
                )
                revoke_no_owner = await client.post(
                    "/admin/api/quiz-gate/revoke", headers=_auth(), json={}
                )
                revoked = await client.post(
                    "/admin/api/quiz-gate/revoke",
                    headers=_auth(),
                    json={"owner": "a@example.com"},
                )
                state = await client.get("/admin/api/quiz-gate", headers=_auth())
                return [no_owner, empty, created, other, revoke_no_owner, revoked, state]

        no_owner, empty, created, other, revoke_no_owner, revoked, state = asyncio.run(_run())
        assert no_owner.status_code == 400
        assert no_owner.json()["error"] == "owner_required"
        assert empty.status_code == 400
        assert empty.json()["error"] == "password_required"
        assert created.status_code == 200
        body = created.json()
        assert body["owner"] == "a@example.com"
        assert body["state"] == "active"
        assert body["generation"] == 1
        assert body["failure_count"] == 0
        assert password not in created.text
        assert "scrypt$" not in created.text
        assert "password_hash" not in body
        assert other.json()["generation"] == 1
        assert revoke_no_owner.status_code == 400
        assert revoked.status_code == 200
        assert revoked.json()["state"] == "revoked"
        assert revoked.json()["generation"] == 2
        assert password not in revoked.text
        assert state.status_code == 200
        assert [(row["owner"], row["state"], row["generation"]) for row in state.json()] == [
            ("a@example.com", "revoked", 2),
            ("b@example.com", "active", 1),
        ]
        assert "scrypt$" not in state.text

    def test_issue_link_returns_raw_key_once_and_revoke_stops_it(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from urllib.parse import parse_qs, urlparse

        from dynamic_prompt.quiz_gate import hash_temp_key, slug_has_live_key, utcnow
        from dynamic_prompt.repo import get_repo

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        monkeypatch.setenv("SERVICE_URL", "https://quiz.example.com/")
        repo = get_repo()
        repo.quiz.create_session(
            "en",
            "Gated",
            [{"question": "Q", "choices": ["A", "B"], "correct_index": 0}],
            slug="slug-gated",
            owner="a@example.com",
        )

        async def _run() -> tuple[httpx.Response, httpx.Response, httpx.Response, httpx.Response]:
            async with _client(_app()) as client:
                await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"owner": "b@example.com", "password": "someone-else"},
                )
                inactive = await client.post(
                    "/admin/api/quiz-gate/links",
                    headers=_auth(),
                    json={"slug": "slug-gated"},
                )
                await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"owner": "a@example.com", "password": "s3cret-password"},
                )
                missing = await client.post(
                    "/admin/api/quiz-gate/links",
                    headers=_auth(),
                    json={"slug": "missing"},
                )
                issued = await client.post(
                    "/admin/api/quiz-gate/links",
                    headers=_auth(),
                    json={"slug": "slug-gated"},
                )
                return (
                    inactive,
                    missing,
                    issued,
                    await client.get("/admin/api/quiz-gate", headers=_auth()),
                )

        inactive, missing, issued, state = asyncio.run(_run())
        assert inactive.status_code == 409
        assert inactive.json()["error"] == "gate_inactive"
        assert missing.status_code == 404
        assert issued.status_code == 200
        payload = issued.json()
        assert payload["owner"] == "a@example.com"
        assert payload["url"].startswith("https://quiz.example.com/q/slug-gated?k=")
        assert "s3cret-password" not in issued.text
        raw = parse_qs(urlparse(payload["url"]).query)["k"][0]
        stored = repo.gate.keys_for_slug("slug-gated")
        assert stored[0].key_hash == hash_temp_key(raw)
        assert raw not in stored[0].key_hash
        assert "k=" not in state.text
        assert raw not in state.text

        async def _revoke() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/quiz-gate/links/revoke",
                    headers=_auth(),
                    json={"slug": "slug-gated"},
                )

        revoked = asyncio.run(_revoke())
        assert revoked.status_code == 200
        assert revoked.json() == {"slug": "slug-gated", "revoked": 1}
        assert slug_has_live_key("slug-gated", utcnow()) is False


class TestQuizGateIssueLink:
    def test_rejects_missing_or_unusable_slug(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        bodies = [b"not json", b"[]", b"{}", b'{"slug": null}', b'{"slug": 5}']
        bodies += [b'{"slug": ""}', b'{"slug": "   "}']

        async def _run() -> list[httpx.Response]:
            async with _client(_app()) as client:
                return [
                    await client.post("/admin/api/quiz-gate/links", headers=_auth(), content=body)
                    for body in bodies
                ]

        responses = asyncio.run(_run())
        assert [(r.status_code, r.json()) for r in responses] == [
            (400, {"error": "slug_required"})
        ] * len(bodies)

    def test_logs_actor_for_denied_and_accepted_requests(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        email = {"X-User-Email": "ops@example.com"}

        async def _run() -> tuple[int, int]:
            async with _client(_app()) as client:
                denied = await client.post("/admin/api/quiz-gate/links", headers=email, json={})
                accepted = await client.post(
                    "/admin/api/quiz-gate/links", headers={**_auth(), **email}, json={}
                )
                return denied.status_code, accepted.status_code

        with caplog.at_level(logging.WARNING, logger="dynamic_prompt.admin_api"):
            statuses = asyncio.run(_run())
        assert statuses == (401, 400)
        assert [r.getMessage() for r in caplog.records if r.name == "dynamic_prompt.admin_api"] == [
            "admin quiz-gate link denied (X-User-Email=ops@example.com)",
            "admin quiz-gate link (X-User-Email=ops@example.com)",
        ]

    @pytest.mark.parametrize(
        ("service_url", "base"),
        [
            (None, "http://localhost:8080"),
            ("", ""),
            ("https://quiz.example.com//", "https://quiz.example.com"),
        ],
    )
    def test_url_follows_service_url_and_strips_slug(
        self, monkeypatch: pytest.MonkeyPatch, service_url: str | None, base: str
    ):
        from dynamic_prompt.quiz_gate import hash_temp_key, set_password
        from dynamic_prompt.repo import get_repo

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        if service_url is None:
            monkeypatch.delenv("SERVICE_URL", raising=False)
        else:
            monkeypatch.setenv("SERVICE_URL", service_url)
        repo = get_repo()
        repo.quiz.create_session(
            "en",
            "Linked",
            [{"question": "Q", "choices": ["A"], "correct_index": 0}],
            slug="slug-link",
            owner="a@example.com",
        )
        set_password("s3cret-password", owner="a@example.com")

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.post(
                    "/admin/api/quiz-gate/links",
                    headers=_auth(),
                    json={"slug": "  slug-link  "},
                )

        response = asyncio.run(_run())
        assert response.status_code == 200
        payload = response.json()
        prefix = f"{base}/q/slug-link?k="
        assert payload["url"].startswith(prefix)
        [stored] = repo.gate.keys_for_slug("slug-link")
        assert stored.key_hash == hash_temp_key(payload["url"][len(prefix) :])
        assert payload == {
            "url": payload["url"],
            "expires_at": stored.expires_at,
            "slug": "slug-link",
            "owner": "a@example.com",
        }


def _nested_keys(value):
    if isinstance(value, dict):
        yield from value
        for item in value.values():
            yield from _nested_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _nested_keys(item)


_SECRET_FIELDS = {
    "password_hash",
    "key_hash",
    "question_text",
    "choices",
    "correct_index",
    "model_answer",
    "user_answer",
    "user_answer_text",
}


class TestVocabAndQuizAdmin:
    def test_missing_bearer_is_401(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")

        async def _run() -> list[int]:
            async with _client(_app()) as client:
                responses = [
                    await client.get("/admin/api/vocab"),
                    await client.patch("/admin/api/vocab/1", json={"status": "wrong"}),
                    await client.delete("/admin/api/vocab/1"),
                    await client.get("/admin/api/quizzes"),
                ]
                return [response.status_code for response in responses]

        assert asyncio.run(_run()) == [401, 401, 401, 401]

    def test_vocab_filter_patch_and_delete(self, monkeypatch: pytest.MonkeyPatch):
        from dynamic_prompt.repo import get_repo

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        repo = get_repo()
        repo.vocab.save_words("en", ["banana", "apple"], context="keep")
        repo.vocab.save_words("fr", ["pomme"], context="fruit")
        stored = {row["word"]: row for row in repo.vocab.list_for_admin()}
        repo.vocab.process_answers("en", [], ["banana"])
        repo.vocab.process_answers("en", ["banana"], [])
        reviewed = repo.vocab.list_for_admin()
        banana = next(row for row in reviewed if row["word"] == "banana")
        assert banana["status"] == "memory_test"
        assert banana["reviewed_at"]

        async def _run() -> tuple[httpx.Response, ...]:
            async with _client(_app()) as client:
                listed = await client.get("/admin/api/vocab", headers=_auth())
                filtered = await client.get(
                    "/admin/api/vocab",
                    headers=_auth(),
                    params={"lang": " EN ", "status": "memory_test"},
                )
                unknown = await client.get(
                    "/admin/api/vocab",
                    headers=_auth(),
                    params={"status": "other"},
                )
                empty = await client.patch(
                    f"/admin/api/vocab/{banana['id']}",
                    headers=_auth(),
                    json={},
                )
                bad_status = await client.patch(
                    f"/admin/api/vocab/{banana['id']}",
                    headers=_auth(),
                    json={"status": "other"},
                )
                missing = await client.patch(
                    "/admin/api/vocab/99999",
                    headers=_auth(),
                    json={"status": "wrong"},
                )
                invalid = await client.patch(
                    "/admin/api/vocab/foo..bar",
                    headers=_auth(),
                    json={"status": "wrong"},
                )
                slashed = await client.delete("/admin/api/vocab/a\\b", headers=_auth())
                patched = await client.patch(
                    f"/admin/api/vocab/{banana['id']}",
                    headers=_auth(),
                    json={"status": "unlearned", "context": ""},
                )
                deleted = await client.delete(
                    f"/admin/api/vocab/{stored['apple']['id']}",
                    headers=_auth(),
                )
                gone = await client.delete(
                    f"/admin/api/vocab/{stored['apple']['id']}",
                    headers=_auth(),
                )
                return (
                    listed,
                    filtered,
                    unknown,
                    empty,
                    bad_status,
                    missing,
                    invalid,
                    slashed,
                    patched,
                    deleted,
                    gone,
                )

        (
            listed,
            filtered,
            unknown,
            empty,
            bad_status,
            missing,
            invalid,
            slashed,
            patched,
            deleted,
            gone,
        ) = asyncio.run(_run())
        assert listed.status_code == 200
        assert [row["word"] for row in listed.json()] == ["apple", "banana", "pomme"]
        assert [row["lang"] for row in listed.json()] == ["en", "en", "fr"]
        assert {row["owner"] for row in listed.json()} == {""}
        assert filtered.status_code == 200
        assert [row["word"] for row in filtered.json()] == ["banana"]
        assert unknown.status_code == 200
        assert unknown.json() == []
        assert empty.status_code == 400
        assert empty.json()["error"] == "invalid_patch"
        assert bad_status.status_code == 400
        assert bad_status.json()["error"] == "invalid_patch"
        assert missing.status_code == 404
        assert missing.json()["error"] == "not_found"
        assert invalid.status_code == 400
        assert invalid.json()["error"] == "invalid_id"
        assert slashed.status_code == 400
        assert slashed.json()["error"] == "invalid_id"
        assert patched.status_code == 200
        body = patched.json()
        assert body["status"] == "unlearned"
        assert body["context"] is None
        assert body["created_at"] == banana["created_at"]
        assert body["reviewed_at"] == banana["reviewed_at"]
        assert body["id"] == banana["id"]
        assert deleted.status_code == 200
        assert deleted.json() == {"status": "deleted"}
        assert gone.status_code == 404
        assert gone.json()["error"] == "not_found"

    def test_quiz_list_omits_secrets_and_sorts(self, monkeypatch: pytest.MonkeyPatch):
        from dynamic_prompt.repo import get_repo
        from dynamic_prompt.repo.sqlite_repo.connection import _connect_db

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        repo = get_repo()
        older = repo.quiz.create_session(
            "fr",
            "Older",
            [{"question": "SECRET-QUESTION", "choices": ["SECRET-A", "B"], "correct_index": 0}],
            slug="slug-older",
        )
        newer = repo.quiz.create_session(
            "en",
            "Newer",
            [
                {
                    "question": "SECRET-FREE",
                    "question_type": "free",
                    "model_answer": "SECRET-MODEL",
                }
            ],
            slug="slug-newer",
        )
        with _connect_db() as db:
            db.execute(
                "UPDATE quiz_sessions SET created_at = ? WHERE id = ?",
                ("2026-03-01 00:00:00", newer),
            )
            db.execute(
                "UPDATE quiz_sessions SET created_at = ? WHERE id = ?",
                ("2026-03-01 00:00:00", older),
            )
            db.execute(
                "UPDATE quiz_sessions SET created_at = ? WHERE id = ?",
                ("2026-01-01 00:00:00", older),
            )
        same_time = repo.quiz.create_session(
            "en",
            "Alpha",
            [{"question": "Q", "choices": ["A"], "correct_index": 0}],
            slug="slug-alpha",
        )
        with _connect_db() as db:
            db.execute(
                "UPDATE quiz_sessions SET created_at = ? WHERE id = ?",
                ("2026-03-01 00:00:00", same_time),
            )
        repo.gate.set_password_hash("scrypt$SECRET-PASSWORD", "2026-01-01 00:00:00")
        repo.gate.add_temp_key(
            key_hash="SECRET-HASH-LATE",
            slug="slug-newer",
            session_id=newer,
            expires_at="2026-05-01 00:00:00",
            created_at="2026-01-01 00:00:00",
        )
        repo.gate.add_temp_key(
            key_hash="SECRET-HASH-MID",
            slug="slug-newer",
            session_id=newer,
            expires_at="2026-02-01 00:00:00",
            created_at="2026-01-01 00:00:00",
        )
        repo.gate.add_temp_key(
            key_hash="SECRET-HASH-OLD",
            slug="slug-older",
            session_id=older,
            expires_at="2020-01-01 00:00:00",
            created_at="2020-01-01 00:00:00",
        )
        repo.gate.revoke_keys_for_slug("slug-newer", "2026-04-01 00:00:00")
        repo.gate.add_temp_key(
            key_hash="SECRET-HASH-LIVE",
            slug="slug-newer",
            session_id=newer,
            expires_at="2026-02-01 00:00:00",
            created_at="2026-04-02 00:00:00",
        )

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get("/admin/api/quizzes", headers=_auth())

        response = asyncio.run(_run())
        assert response.status_code == 200
        rows = response.json()
        assert [(row["slug"], row["lang"], row["title"]) for row in rows] == [
            ("slug-alpha", "en", "Alpha"),
            ("slug-newer", "en", "Newer"),
            ("slug-older", "fr", "Older"),
        ]
        newer_row = rows[1]
        assert newer_row["created_at"] == "2026-03-01 00:00:00"
        assert {row["owner"] for row in rows} == {""}
        assert newer_row["keys"] == [
            {"expires_at": "2026-05-01 00:00:00", "revoked": True},
            {"expires_at": "2026-02-01 00:00:00", "revoked": True},
            {"expires_at": "2026-02-01 00:00:00", "revoked": False},
        ]
        older_row = rows[2]
        assert older_row["keys"] == [
            {"expires_at": "2020-01-01 00:00:00", "revoked": False},
        ]
        text = response.text
        assert "SECRET-QUESTION" not in text
        assert "SECRET-A" not in text
        assert "SECRET-MODEL" not in text
        assert "SECRET-HASH" not in text
        assert "SECRET-PASSWORD" not in text
        assert "scrypt$" not in text
        assert _SECRET_FIELDS.isdisjoint(_nested_keys(rows))

    def test_quiz_list_orders_rows_and_keys_regardless_of_repo_order(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        from types import SimpleNamespace

        from dynamic_prompt.repo.base import admin_session_summary, admin_temp_key_view

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        sessions = [
            admin_session_summary(
                id=session_id,
                lang=lang,
                title=title,
                slug=slug,
                created_at=created_at,
                owner="",
            )
            for session_id, lang, title, slug, created_at in [
                (1, "en", "A", "slug-a", None),
                (2, "en", "B", "slug-b", "2026-01-01 00:00:00"),
                (3, "fr", "A", None, "2026-03-01 00:00:00"),
                (4, "en", "Z", "slug-z", "2026-03-01 00:00:00"),
                (5, "fr", "C", "slug-c", "2026-02-01 00:00:00"),
            ]
        ]
        key_views = [
            admin_temp_key_view(slug=slug, expires_at=expires_at, revoked_at=revoked_at)
            for slug, expires_at, revoked_at in [
                ("slug-b", None, None),
                ("slug-b", "2026-01-01 00:00:00", None),
                (None, "2026-09-01 00:00:00", None),
                ("slug-b", "2026-05-01 00:00:00", "2026-04-01 00:00:00"),
                ("slug-z", "2026-02-01 00:00:00", None),
                ("slug-b", "2026-03-01 00:00:00", None),
            ]
        ]
        repo = SimpleNamespace(
            quiz=SimpleNamespace(list_session_summaries=lambda: sessions),
            gate=SimpleNamespace(list_temp_key_views=lambda: key_views),
        )
        monkeypatch.setattr("dynamic_prompt.admin_api.get_repo", lambda: repo)

        async def _run() -> httpx.Response:
            async with _client(_app()) as client:
                return await client.get("/admin/api/quizzes", headers=_auth())

        response = asyncio.run(_run())
        assert response.status_code == 200
        rows = response.json()
        assert [row["id"] for row in rows] == [4, 3, 5, 2, 1]
        assert {row["id"]: row["keys"] for row in rows} == {
            1: [],
            2: [
                {"expires_at": "2026-05-01 00:00:00", "revoked": True},
                {"expires_at": "2026-03-01 00:00:00", "revoked": False},
                {"expires_at": "2026-01-01 00:00:00", "revoked": False},
                {"expires_at": None, "revoked": False},
            ],
            3: [],
            4: [{"expires_at": "2026-02-01 00:00:00", "revoked": False}],
            5: [],
        }
        assert list(rows[0]) == ["id", "lang", "title", "slug", "created_at", "owner", "keys"]

    def test_lists_keep_every_owner_when_email_header_is_set(self, monkeypatch: pytest.MonkeyPatch):
        from dynamic_prompt.repo import get_repo

        monkeypatch.setenv("MCP_ADMIN_TOKEN", "secret")
        repo = get_repo()
        repo.vocab.save_words("en", ["one"])
        repo.vocab.save_words("en", ["two"], owner="b@example.com")
        repo.quiz.create_session(
            "en",
            "Empty",
            [{"question": "Q", "choices": ["A"], "correct_index": 0}],
            slug="slug-empty",
        )
        repo.quiz.create_session(
            "en",
            "Owned",
            [{"question": "Q", "choices": ["A"], "correct_index": 0}],
            slug="slug-owned",
            owner="b@example.com",
        )

        async def _run() -> tuple[httpx.Response, httpx.Response]:
            headers = {**_auth(), "X-User-Email": "a@example.com"}
            async with _client(_app()) as client:
                vocab = await client.get("/admin/api/vocab", headers=headers)
                quizzes = await client.get("/admin/api/quizzes", headers=headers)
                return vocab, quizzes

        vocab, quizzes = asyncio.run(_run())
        assert vocab.status_code == 200
        assert {row["word"] for row in vocab.json()} == {"one", "two"}
        assert {row["owner"] for row in vocab.json()} == {"", "b@example.com"}
        assert quizzes.status_code == 200
        assert {row["slug"] for row in quizzes.json()} == {"slug-empty", "slug-owned"}
        assert {row["owner"] for row in quizzes.json()} == {"", "b@example.com"}
