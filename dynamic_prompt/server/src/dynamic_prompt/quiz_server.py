"""クイズ用 Web。ルート、SSE、ブラウザ向け JSON。stdio の起動は quiz_stdio。"""

import asyncio
import json
import logging
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from dynamic_prompt.quiz_gate import (
    COOKIE_NAME,
    COOKIE_TTL,
    TEMP_KEY_PARAM,
    access_mode,
    clear_failures,
    cookie_matches,
    cookie_owner,
    cookie_secret,
    deployment_can_gate,
    is_locked,
    matching_live_key,
    record_password_failure,
    seal_cookie,
    slug_has_live_key,
    utcnow,
    verify_password,
)
from dynamic_prompt.repo import get_repo

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).parent / "static"

# キューとイベントループは HTTP と stdio が書く。待受ポートは stdio だけが書く。
_quiz_queue: asyncio.Queue | None = None
_server_loop: asyncio.AbstractEventLoop | None = None
_active_port: int | None = None


# ---------------------------------------------------------------------------
# SSE (Server-Sent Events)
# ---------------------------------------------------------------------------


async def _event_generator(request: Request):
    """SSEイベントジェネレーター。クイズデータをブラウザにプッシュする。"""
    from sse_starlette.sse import ServerSentEvent  # noqa: F401

    while True:
        if await request.is_disconnected():
            break
        try:
            data = await asyncio.wait_for(_quiz_queue.get(), timeout=30.0)
            yield {
                "event": "quiz",
                "data": json.dumps(data, ensure_ascii=False),
            }
        except asyncio.TimeoutError:
            # Keep-alive ping
            yield {"event": "ping", "data": ""}


# ---------------------------------------------------------------------------
# Route handlers
# ---------------------------------------------------------------------------


def _render_page(mode: str) -> str:
    """``open`` / ``password`` / ``shell`` / ``idle``。問題 JSON は埋め込まない。"""
    content = (_STATIC_DIR / "quiz.html").read_text(encoding="utf-8")
    return content.replace('data-gate="open"', f'data-gate="{mode}"', 1)


def _is_https(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "")
    if forwarded:
        return forwarded.split(",")[0].strip().lower() == "https"
    return request.url.scheme == "https"


def _slug_quiz(slug: str) -> tuple[str, dict] | None:
    """スラッグのセッションと、その所有者。slug は全表で一意なので所有者を問わず引く。"""
    quiz_repo = get_repo().quiz
    owner = quiz_repo.slug_owner(slug)
    if owner is None:
        return None
    quiz = quiz_repo.get_by_slug(slug, owner)
    if not quiz:
        return None
    return owner, quiz


def _allowed_slug_quiz(request: Request, slug: str) -> tuple[str, dict] | None:
    """ゲート中は、slug の所有者のクッキー（今の世代）と、その slug の生きている一時キーが要る。"""
    found = _slug_quiz(slug)
    if found is None or not deployment_can_gate():
        return found
    owner, _quiz = found
    cred = get_repo().gate.get_credential(owner)
    if access_mode(owner, cred) != "gated":
        return None
    now = utcnow()
    if not cookie_matches(request.cookies.get(COOKIE_NAME), cred, now):
        return None
    if not slug_has_live_key(slug, now):
        return None
    return found


async def homepage(_request: Request) -> HTMLResponse:
    mode = "idle" if deployment_can_gate() else "open"
    return HTMLResponse(_render_page(mode))


async def quiz_page(request: Request) -> HTMLResponse:
    slug = request.path_params["slug"]
    if not deployment_can_gate():
        return HTMLResponse(_render_page("open"))
    found = _slug_quiz(slug)
    if found is None:
        return HTMLResponse("Not found", status_code=404)
    owner, _quiz = found
    cred = get_repo().gate.get_credential(owner)
    if access_mode(owner, cred) != "gated":
        return HTMLResponse("Not found", status_code=404)
    now = utcnow()
    raw_key = request.query_params.get(TEMP_KEY_PARAM, "")
    if raw_key:
        if matching_live_key(slug, raw_key, now):
            return HTMLResponse(_render_page("password"))
        return HTMLResponse("Not found", status_code=404)
    if cookie_matches(request.cookies.get(COOKIE_NAME), cred, now) and slug_has_live_key(slug, now):
        return HTMLResponse(_render_page("shell"))
    return HTMLResponse("Not found", status_code=404)


async def sse_endpoint(request: Request):
    if deployment_can_gate():
        return JSONResponse({}, status_code=404)
    from sse_starlette.sse import EventSourceResponse

    return EventSourceResponse(_event_generator(request))


_HIDDEN_BEFORE_SUBMIT = frozenset({"correct_index", "model_answer"})


def browser_quiz_view(data: dict) -> dict:
    """提出前にブラウザへ出す問題文から正答と模範解答を外す。"""
    questions = [
        {key: value for key, value in question.items() if key not in _HIDDEN_BEFORE_SUBMIT}
        for question in data.get("questions", [])
    ]
    return {**data, "questions": questions}


def browser_submit_view(result: dict) -> dict:
    """提出レスポンスから模範解答を外す。正答ハイライト用の correct_index は残す。"""
    details = [
        {key: value for key, value in detail.items() if key != "model_answer"}
        for detail in result.get("details", [])
    ]
    return {**result, "details": details}


async def pending_quiz(_request: Request) -> JSONResponse:
    if deployment_can_gate():
        return JSONResponse({})
    data = get_repo().quiz.get_pending()
    if not data:
        return JSONResponse({})
    return JSONResponse(browser_quiz_view(data))


async def quiz_by_slug(request: Request) -> JSONResponse:
    slug = request.path_params["slug"]
    found = _allowed_slug_quiz(request, slug)
    if found is None:
        return JSONResponse({}, status_code=404)
    _owner, data = found
    return JSONResponse(browser_quiz_view(data))


async def unlock_quiz(request: Request) -> HTMLResponse | JSONResponse | RedirectResponse:
    """slug の所有者のパスワードだけと照合する。一時キーが一致するときだけ照合する。

    成功するとその所有者のクッキーを出してクエリを外す。
    """
    if not deployment_can_gate():
        return JSONResponse({}, status_code=404)
    slug = request.path_params["slug"]
    try:
        body = await request.json()
    except json.JSONDecodeError:
        body = None
    if not isinstance(body, dict):
        return JSONResponse({}, status_code=404)
    password = body.get("password") if isinstance(body.get("password"), str) else ""
    raw_key = body.get("k") if isinstance(body.get("k"), str) else ""
    found = _slug_quiz(slug)
    if found is None:
        return JSONResponse({}, status_code=404)
    owner, _quiz = found
    cred = get_repo().gate.get_credential(owner)
    if access_mode(owner, cred) != "gated":
        return JSONResponse({}, status_code=404)
    now = utcnow()
    if not matching_live_key(slug, raw_key, now):
        return JSONResponse({}, status_code=404)
    if is_locked(cred, now):
        return JSONResponse(
            {"error": "locked", "locked_until": cred.locked_until},
            status_code=429,
        )
    if not verify_password(password, cred.password_hash):
        updated = record_password_failure(now, owner=owner)
        if is_locked(updated, now):
            return JSONResponse(
                {"error": "locked", "locked_until": updated.locked_until},
                status_code=429,
            )
        return JSONResponse({"error": "invalid_password"}, status_code=401)
    clear_failures(owner=owner)
    secret = cookie_secret()
    expires_at = now + COOKIE_TTL
    token = seal_cookie(cred.owner, cred.generation, expires_at, secret)
    response = RedirectResponse(url=f"/q/{slug}", status_code=303)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(COOKIE_TTL.total_seconds()),
        httponly=True,
        secure=_is_https(request),
        samesite="lax",
        path="/",
    )
    return response


async def submit_answers(request: Request) -> JSONResponse:
    if deployment_can_gate():
        return JSONResponse({}, status_code=404)
    body = await request.json()
    session_id = body["session_id"]
    answers = body["answers"]
    result = get_repo().quiz.submit_answers(session_id, answers)
    return JSONResponse(browser_submit_view(result))


async def submit_by_slug(request: Request) -> JSONResponse:
    slug = request.path_params["slug"]
    found = _allowed_slug_quiz(request, slug)
    if found is None:
        return JSONResponse({}, status_code=404)
    owner, data = found
    body = await request.json()
    result = get_repo().quiz.submit_answers(data["session_id"], body["answers"], owner=owner)
    return JSONResponse(browser_submit_view(result))


async def save_words(request: Request) -> JSONResponse:
    """ゲート中はクッキーの所有者の語彙へ書く。条件の外は空の所有者。"""
    owner = ""
    if deployment_can_gate():
        if not cookie_secret():
            return JSONResponse({"error": "not_found"}, status_code=404)
        found = cookie_owner(request.cookies.get(COOKIE_NAME), utcnow())
        if found is None:
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        owner = found
    body = await request.json()
    lang = body.get("lang", "").strip()
    words_raw = body.get("words", "").strip()
    context = body.get("context", "").strip()

    if not lang:
        return JSONResponse({"error": "lang is required"}, status_code=400)
    if not words_raw:
        return JSONResponse({"error": "words is required"}, status_code=400)

    word_list = [w.strip() for w in words_raw.split(",") if w.strip()]
    if not word_list:
        return JSONResponse({"error": "No valid words provided"}, status_code=400)

    saved = get_repo().vocab.save_words(lang, word_list, context, owner=owner)
    return JSONResponse({"saved": saved, "count": len(saved)})


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


def quiz_routes() -> list[Route]:
    """stdio と HTTP で共有するクイズルート。``Mount("/")`` より前に置く。"""
    return [
        Route("/", homepage),
        Route("/q/{slug}", quiz_page),
        Route("/events", sse_endpoint),
        Route("/api/pending", pending_quiz),
        Route("/api/quizzes/{slug}/unlock", unlock_quiz, methods=["POST"]),
        Route("/api/quizzes/{slug}/submit", submit_by_slug, methods=["POST"]),
        Route("/api/quizzes/{slug}", quiz_by_slug),
        Route("/api/submit", submit_answers, methods=["POST"]),
        Route("/api/save_words", save_words, methods=["POST"]),
    ]


_app = Starlette(
    routes=[
        *quiz_routes(),
        Mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static"),
    ],
)


# ---------------------------------------------------------------------------
# Runtime state
# ---------------------------------------------------------------------------


def get_active_port() -> int | None:
    """現在のクイズサーバーが使用しているポートを返す。"""
    return _active_port


def push_quiz(quiz_data: dict) -> None:
    """MCPツール(同期スレッド)からSSEキューにクイズデータをプッシュする。"""
    if _server_loop is None or _quiz_queue is None:
        raise RuntimeError("Quiz server not started")
    asyncio.run_coroutine_threadsafe(_quiz_queue.put(quiz_data), _server_loop)


def bind_quiz_loop(loop: asyncio.AbstractEventLoop) -> None:
    """SSE キューをこのイベントループに結ぶ。待受ポートは変えない。"""
    global _quiz_queue, _server_loop
    _server_loop = loop
    _quiz_queue = asyncio.Queue()


def set_active_port(port: int) -> None:
    """stdio の待受が準備できたポートを記録する。"""
    global _active_port
    _active_port = port


def clear_quiz_runtime() -> None:
    """停止時にキュー、イベントループ、待受ポートを外す。"""
    global _quiz_queue, _server_loop, _active_port
    _server_loop = None
    _quiz_queue = None
    _active_port = None
