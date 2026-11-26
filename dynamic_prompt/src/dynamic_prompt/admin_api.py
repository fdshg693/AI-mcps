"""管理 REST。`MCP_ADMIN_TOKEN` があるときだけルートを載せる。"""

from __future__ import annotations

import hmac
import logging
import os

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

logger = logging.getLogger(__name__)

_TOKEN_ENV = "MCP_ADMIN_TOKEN"


def _configured_token() -> str:
    return os.environ.get(_TOKEN_ENV, "").strip()


def _presented_bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, rest = header.partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = rest.strip()
    return token or None


def _authorized(request: Request) -> bool:
    expected = _configured_token()
    presented = _presented_bearer(request)
    if not expected or presented is None:
        return False
    return hmac.compare_digest(presented, expected)


def _actor(request: Request) -> str | None:
    email = request.headers.get("x-user-email")
    if email is None:
        return None
    email = email.strip()
    return email or None


def _log_request(request: Request, action: str) -> None:
    email = _actor(request)
    if email:
        # uvicorn の既定設定は他ロガーの INFO を出さない。痕跡は WARNING で残す。
        logger.warning("admin %s (X-User-Email=%s)", action, email)


async def health(request: Request) -> JSONResponse:
    if not _authorized(request):
        _log_request(request, "health denied")
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    _log_request(request, "health")
    return JSONResponse({"status": "ok"})


async def reload_config(request: Request) -> JSONResponse:
    if not _authorized(request):
        _log_request(request, "reload-config denied")
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    _log_request(request, "reload-config")
    from dynamic_prompt.config import config_store

    try:
        config_store.reload()
    except Exception as exc:  # noqa: BLE001 — 呼び出し元へ理由を返す
        logger.exception("admin reload-config failed")
        return JSONResponse({"error": str(exc)}, status_code=500)
    return JSONResponse({"status": "reloaded"}, status_code=202)


def build_admin_routes() -> list[Route]:
    """トークン未設定なら空。起動時に警告し、ルート自体を出さない。"""
    if not _configured_token():
        logger.warning("MCP_ADMIN_TOKEN is not set: admin routes are not registered")
        return []
    return [
        Route("/admin/api/health", health, methods=["GET"]),
        Route("/admin/api/reload-config", reload_config, methods=["POST"]),
    ]
