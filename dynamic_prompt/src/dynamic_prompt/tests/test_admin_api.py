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
