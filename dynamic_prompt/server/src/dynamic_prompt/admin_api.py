"""管理 REST。`MCP_ADMIN_TOKEN` があるときだけルートを載せる。"""

from __future__ import annotations

import hmac
import json
import logging
import os
from urllib.parse import quote

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from dynamic_prompt.quiz_gate import (
    TEMP_KEY_PARAM,
    access_mode,
    format_ts,
    issue_temp_key,
    public_credential,
    revoke_password,
    set_password,
    utcnow,
)
from dynamic_prompt.repo import get_repo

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


def _deny(request: Request, action: str) -> JSONResponse:
    _log_request(request, f"{action} denied")
    return JSONResponse({"error": "unauthorized"}, status_code=401)


async def _read_json(request: Request) -> dict | None:
    try:
        body = await request.json()
    except json.JSONDecodeError:
        return None
    if not isinstance(body, dict):
        return None
    return body


async def quiz_gate_state(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate")
    _log_request(request, "quiz-gate")
    return JSONResponse(public_credential(get_repo().gate.get_credential()))


async def quiz_gate_set_password(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate password")
    _log_request(request, "quiz-gate password")
    body = await _read_json(request)
    password = body.get("password") if body else None
    if not isinstance(password, str) or not password.strip():
        return JSONResponse({"error": "password_required"}, status_code=400)
    cred = set_password(password)
    return JSONResponse(public_credential(cred))


async def quiz_gate_revoke_password(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate revoke")
    _log_request(request, "quiz-gate revoke")
    cred = revoke_password()
    return JSONResponse(public_credential(cred))


async def quiz_gate_issue_link(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate link")
    _log_request(request, "quiz-gate link")
    body = await _read_json(request)
    slug = body.get("slug") if body else None
    if not isinstance(slug, str) or not slug.strip():
        return JSONResponse({"error": "slug_required"}, status_code=400)
    slug = slug.strip()
    quiz = get_repo().quiz.get_by_slug(slug)
    if not quiz:
        return JSONResponse({"error": "not_found"}, status_code=404)
    if access_mode() != "gated":
        return JSONResponse({"error": "gate_inactive"}, status_code=409)
    raw_key, expires_at = issue_temp_key(slug, int(quiz["session_id"]))
    service = os.environ.get("SERVICE_URL", "http://localhost:8080").rstrip("/")
    url = f"{service}/q/{slug}?{TEMP_KEY_PARAM}={quote(raw_key, safe='')}"
    return JSONResponse({"url": url, "expires_at": expires_at, "slug": slug})


async def quiz_gate_revoke_link(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate link revoke")
    _log_request(request, "quiz-gate link revoke")
    body = await _read_json(request)
    slug = body.get("slug") if body else None
    if not isinstance(slug, str) or not slug.strip():
        return JSONResponse({"error": "slug_required"}, status_code=400)
    slug = slug.strip()
    if get_repo().quiz.get_by_slug(slug) is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    revoked = get_repo().gate.revoke_keys_for_slug(slug, format_ts(utcnow()))
    return JSONResponse({"slug": slug, "revoked": revoked})


def build_admin_routes() -> list[Route]:
    """トークン未設定なら空。起動時に警告し、ルート自体を出さない。"""
    if not _configured_token():
        logger.warning("MCP_ADMIN_TOKEN is not set: admin routes are not registered")
        return []
    return [
        Route("/admin/api/health", health, methods=["GET"]),
        Route("/admin/api/reload-config", reload_config, methods=["POST"]),
        Route("/admin/api/quiz-gate", quiz_gate_state, methods=["GET"]),
        Route("/admin/api/quiz-gate/password", quiz_gate_set_password, methods=["POST"]),
        Route("/admin/api/quiz-gate/revoke", quiz_gate_revoke_password, methods=["POST"]),
        Route("/admin/api/quiz-gate/links", quiz_gate_issue_link, methods=["POST"]),
        Route("/admin/api/quiz-gate/links/revoke", quiz_gate_revoke_link, methods=["POST"]),
    ]
