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
from dynamic_prompt.repo.base import VOCAB_STATUSES, normalize_owner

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


async def validate_config(request: Request) -> JSONResponse:
    """候補の上書きまたは削除を判定する。ストレージは変えない。"""
    if not _authorized(request):
        return _deny(request, "validate-config")
    _log_request(request, "validate-config")
    body = await _read_json(request)
    if body is None:
        return JSONResponse({"errors": ["JSON のオブジェクトが必要です"]}, status_code=400)
    path = body.get("path")
    if not isinstance(path, str) or not path.strip():
        return JSONResponse({"errors": ["path が必要です"]}, status_code=400)
    delete = body.get("delete", False)
    if not isinstance(delete, bool):
        return JSONResponse({"errors": ["delete は bool です"]}, status_code=400)
    if delete and "content" in body:
        return JSONResponse(
            {"errors": ["delete と content は同時に指定できません"]},
            status_code=400,
        )
    content: str | None = None
    if not delete:
        if "content" not in body:
            return JSONResponse({"errors": ["content か delete が必要です"]}, status_code=400)
        content = body.get("content")
        if not isinstance(content, str):
            return JSONResponse({"errors": ["content は文字列です"]}, status_code=400)
    from dynamic_prompt.config import config_store
    from dynamic_prompt.config_validate import validate_candidate

    try:
        errors = validate_candidate(config_store.source, path, content=content, delete=delete)
    except Exception as exc:  # noqa: BLE001 — 呼び出し元へ理由を返す
        logger.exception("admin validate-config failed")
        return JSONResponse({"error": str(exc)}, status_code=500)
    if errors:
        return JSONResponse({"errors": errors}, status_code=400)
    return JSONResponse({"ok": True})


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


def _body_owner(body: dict | None) -> str | None:
    """対象の所有者メール（小文字）。空文字はメールの無いプロセスの利用者。許可リストとは照合しない。"""
    owner = body.get("owner") if body else None
    if not isinstance(owner, str):
        return None
    return normalize_owner(owner)


async def quiz_gate_state(request: Request) -> JSONResponse:
    """保存済みの全所有者の資格情報。パスワード未設定の所有者は行を持たない。"""
    if not _authorized(request):
        return _deny(request, "quiz-gate")
    _log_request(request, "quiz-gate")
    return JSONResponse([public_credential(cred) for cred in get_repo().gate.list_credentials()])


async def quiz_gate_set_password(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate password")
    _log_request(request, "quiz-gate password")
    body = await _read_json(request)
    owner = _body_owner(body)
    if owner is None:
        return JSONResponse({"error": "owner_required"}, status_code=400)
    password = body.get("password") if body else None
    if not isinstance(password, str) or not password.strip():
        return JSONResponse({"error": "password_required"}, status_code=400)
    cred = set_password(password, owner=owner)
    return JSONResponse(public_credential(cred))


async def quiz_gate_revoke_password(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate revoke")
    _log_request(request, "quiz-gate revoke")
    owner = _body_owner(await _read_json(request))
    if owner is None:
        return JSONResponse({"error": "owner_required"}, status_code=400)
    cred = revoke_password(owner=owner)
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
    quiz_repo = get_repo().quiz
    owner = quiz_repo.slug_owner(slug)
    quiz = quiz_repo.get_by_slug(slug, owner) if owner is not None else None
    if not quiz:
        return JSONResponse({"error": "not_found"}, status_code=404)
    if access_mode(owner) != "gated":
        return JSONResponse({"error": "gate_inactive"}, status_code=409)
    raw_key, expires_at = issue_temp_key(slug, int(quiz["session_id"]))
    service = os.environ.get("SERVICE_URL", "http://localhost:8080").rstrip("/")
    url = f"{service}/q/{slug}?{TEMP_KEY_PARAM}={quote(raw_key, safe='')}"
    return JSONResponse({"url": url, "expires_at": expires_at, "slug": slug, "owner": owner})


async def quiz_gate_revoke_link(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quiz-gate link revoke")
    _log_request(request, "quiz-gate link revoke")
    body = await _read_json(request)
    slug = body.get("slug") if body else None
    if not isinstance(slug, str) or not slug.strip():
        return JSONResponse({"error": "slug_required"}, status_code=400)
    slug = slug.strip()
    if get_repo().quiz.slug_owner(slug) is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    revoked = get_repo().gate.revoke_keys_for_slug(slug, format_ts(utcnow()))
    return JSONResponse({"slug": slug, "revoked": revoked})


def _invalid_vocab_id(word_id: str) -> bool:
    return not word_id or "/" in word_id or "\\" in word_id or ".." in word_id or "\0" in word_id


def _vocab_changes(body: dict | None) -> dict | JSONResponse:
    if body is None:
        return JSONResponse({"error": "invalid_patch"}, status_code=400)
    changes: dict = {}
    if "status" in body:
        status = body["status"]
        if not isinstance(status, str) or status not in VOCAB_STATUSES:
            return JSONResponse({"error": "invalid_patch"}, status_code=400)
        changes["status"] = status
    if "context" in body:
        context = body["context"]
        if context is not None and not isinstance(context, str):
            return JSONResponse({"error": "invalid_patch"}, status_code=400)
        changes["context"] = context
    if not changes:
        return JSONResponse({"error": "invalid_patch"}, status_code=400)
    return changes


async def list_vocab(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "vocab")
    _log_request(request, "vocab")
    lang = request.query_params.get("lang", "").strip().lower()
    status = request.query_params.get("status", "").strip()
    rows = []
    for row in get_repo().vocab.list_for_admin():
        if lang and row["lang"].lower() != lang:
            continue
        if status and row["status"] != status:
            continue
        rows.append(row)
    rows.sort(key=lambda row: (row["lang"], row["word"]))
    return JSONResponse(rows)


async def update_vocab(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "vocab update")
    _log_request(request, "vocab update")
    word_id = request.path_params["id"]
    if _invalid_vocab_id(word_id):
        return JSONResponse({"error": "invalid_id"}, status_code=400)
    changes = _vocab_changes(await _read_json(request))
    if isinstance(changes, JSONResponse):
        return changes
    updated = get_repo().vocab.update_for_admin(word_id, changes)
    if updated is None:
        return JSONResponse({"error": "not_found"}, status_code=404)
    return JSONResponse(updated)


async def delete_vocab(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "vocab delete")
    _log_request(request, "vocab delete")
    word_id = request.path_params["id"]
    if _invalid_vocab_id(word_id):
        return JSONResponse({"error": "invalid_id"}, status_code=400)
    if not get_repo().vocab.delete_for_admin(word_id):
        return JSONResponse({"error": "not_found"}, status_code=404)
    return JSONResponse({"status": "deleted"})


def _quiz_admin_rows(sessions: list[dict], key_views: list[dict]) -> list[dict]:
    """セッション要約と一時キーの公開ビューを、画面と同じ順で結合する。"""
    keys_by_slug: dict[str, list[dict]] = {}
    for key in key_views:
        slug = key.get("slug") or ""
        if not slug:
            continue
        keys_by_slug.setdefault(slug, []).append(
            {
                "expires_at": key.get("expires_at"),
                "revoked": bool(key.get("revoked")),
            }
        )
    for views in keys_by_slug.values():
        views.sort(key=lambda item: item["expires_at"] or "", reverse=True)
    rows = []
    for session in sessions:
        slug = session.get("slug") or ""
        rows.append(
            {
                "id": session["id"],
                "lang": session.get("lang") or "",
                "title": session.get("title") or "",
                "slug": slug,
                "created_at": session.get("created_at"),
                "owner": session.get("owner") or "",
                "keys": keys_by_slug.get(slug, []) if slug else [],
            }
        )
    rows.sort(key=lambda row: (row["lang"], row["title"]))
    rows.sort(key=lambda row: row["created_at"] or "", reverse=True)
    return rows


async def list_quizzes(request: Request) -> JSONResponse:
    if not _authorized(request):
        return _deny(request, "quizzes")
    _log_request(request, "quizzes")
    repo = get_repo()
    rows = _quiz_admin_rows(
        repo.quiz.list_session_summaries(),
        repo.gate.list_temp_key_views(),
    )
    return JSONResponse(rows)


def build_admin_routes() -> list[Route]:
    """トークン未設定なら空。起動時に警告し、ルート自体を出さない。"""
    if not _configured_token():
        logger.warning("MCP_ADMIN_TOKEN is not set: admin routes are not registered")
        return []
    return [
        Route("/admin/api/health", health, methods=["GET"]),
        Route("/admin/api/reload-config", reload_config, methods=["POST"]),
        Route("/admin/api/validate-config", validate_config, methods=["POST"]),
        Route("/admin/api/quiz-gate", quiz_gate_state, methods=["GET"]),
        Route("/admin/api/quiz-gate/password", quiz_gate_set_password, methods=["POST"]),
        Route("/admin/api/quiz-gate/revoke", quiz_gate_revoke_password, methods=["POST"]),
        Route("/admin/api/quiz-gate/links", quiz_gate_issue_link, methods=["POST"]),
        Route("/admin/api/quiz-gate/links/revoke", quiz_gate_revoke_link, methods=["POST"]),
        Route("/admin/api/vocab", list_vocab, methods=["GET"]),
        Route("/admin/api/vocab/{id}", update_vocab, methods=["PATCH"]),
        Route("/admin/api/vocab/{id}", delete_vocab, methods=["DELETE"]),
        Route("/admin/api/quizzes", list_quizzes, methods=["GET"]),
    ]
