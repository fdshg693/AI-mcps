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

        async def _run() -> tuple[httpx.Response, httpx.Response, httpx.Response]:
            async with _client(_app()) as client:
                empty = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"password": "   "},
                )
                created = await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"password": password},
                )
                revoked = await client.post("/admin/api/quiz-gate/revoke", headers=_auth())
                return empty, created, revoked

        empty, created, revoked = asyncio.run(_run())
        assert empty.status_code == 400
        assert empty.json()["error"] == "password_required"
        assert created.status_code == 200
        body = created.json()
        assert body["state"] == "active"
        assert body["generation"] == 1
        assert body["failure_count"] == 0
        assert password not in created.text
        assert "scrypt$" not in created.text
        assert "password_hash" not in body
        assert revoked.status_code == 200
        assert revoked.json()["state"] == "revoked"
        assert revoked.json()["generation"] == 2
        assert password not in revoked.text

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
        )

        async def _run() -> tuple[httpx.Response, httpx.Response, httpx.Response, httpx.Response]:
            async with _client(_app()) as client:
                inactive = await client.post(
                    "/admin/api/quiz-gate/links",
                    headers=_auth(),
                    json={"slug": "slug-gated"},
                )
                await client.post(
                    "/admin/api/quiz-gate/password",
                    headers=_auth(),
                    json={"password": "s3cret-password"},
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
