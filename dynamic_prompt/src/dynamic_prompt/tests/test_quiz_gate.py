"""クイズ入口のハッシュ、クッキー、期限、失敗回数。HTTP のルートは同じファイルの後半。"""

from datetime import timedelta

import pytest

from dynamic_prompt.quiz_gate import (
    LOCK_TIERS,
    access_mode,
    cookie_matches,
    format_ts,
    hash_password,
    hash_temp_key,
    issue_temp_key,
    lock_deadline,
    matching_live_key,
    open_cookie,
    record_password_failure,
    seal_cookie,
    set_password,
    slug_has_live_key,
    temp_key_is_live,
    utcnow,
    verify_password,
    warn_if_cookie_secret_missing,
)
from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db


class TestPasswordHash:
    def test_verify_accepts_only_the_same_password(self):
        stored = hash_password("correct horse")
        assert "correct horse" not in stored
        assert stored.startswith("scrypt$")
        assert verify_password("correct horse", stored) is True
        assert verify_password("wrong horse", stored) is False
        assert verify_password("correct horse", None) is False

    def test_two_hashes_of_the_same_password_differ(self):
        assert hash_password("same") != hash_password("same")


class TestCookie:
    def test_seal_roundtrip_and_reject_tamper_or_expiry(self):
        now = utcnow()
        secret = "cookie-secret"
        token = seal_cookie(3, now + timedelta(hours=1), secret)
        assert open_cookie(token, secret, now) == 3
        assert open_cookie(token, "other-secret", now) is None
        assert open_cookie(token[:-1] + ("a" if token[-1] != "a" else "b"), secret, now) is None
        expired = seal_cookie(3, now - timedelta(seconds=1), secret)
        assert open_cookie(expired, secret, now) is None

    def test_cookie_matches_only_the_current_generation(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        now = utcnow()
        cred = set_password("pw", now)
        token = seal_cookie(cred.generation, now + timedelta(hours=1), "cookie-secret")
        assert cookie_matches(token, cred, now) is True
        replaced = set_password("next", now)
        assert cookie_matches(token, replaced, now) is False
        revoked = get_repo().gate.revoke_password(format_ts(now))
        assert cookie_matches(token, revoked, now) is False


class TestAccessMode:
    def test_stdio_stays_open_even_with_a_password(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("TRANSPORT", raising=False)
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        set_password("pw")
        assert access_mode() == "open"

    def test_sqlite_backend_stays_open(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "sqlite")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        set_password("pw")
        assert access_mode() == "open"

    def test_http_firestore_without_password_stays_open(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        assert access_mode() == "open"

    def test_password_and_secret_is_gated(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        set_password("pw")
        assert access_mode() == "gated"

    def test_revoked_password_is_closed(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
        set_password("pw")
        get_repo().gate.revoke_password(format_ts(utcnow()))
        assert access_mode() == "closed"

    def test_missing_cookie_secret_is_closed_and_logged(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ):
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.delenv("QUIZ_COOKIE_SECRET", raising=False)
        set_password("pw")
        assert access_mode() == "closed"
        with caplog.at_level("WARNING"):
            warn_if_cookie_secret_missing()
        assert "QUIZ_COOKIE_SECRET" in caplog.text


class TestTempKeysAndLock:
    def test_issued_key_is_stored_as_a_hash(self):
        raw, expires = issue_temp_key("slug-a", 7)
        assert raw not in expires
        stored = get_repo().gate.keys_for_slug("slug-a")
        assert len(stored) == 1
        assert stored[0].key_hash == hash_temp_key(raw)
        assert raw not in stored[0].key_hash
        assert stored[0].session_id == 7
        now = utcnow()
        assert temp_key_is_live(stored[0], now) is True
        assert matching_live_key("slug-a", raw, now) is not None
        assert matching_live_key("slug-a", "nope", now) is None
        assert matching_live_key("other", raw, now) is None

    def test_revoked_and_expired_keys_are_not_live(self):
        raw, _expires = issue_temp_key("slug-a", 1)
        now = utcnow()
        assert slug_has_live_key("slug-a", now) is True
        get_repo().gate.revoke_keys_for_slug("slug-a", format_ts(now))
        assert slug_has_live_key("slug-a", now) is False
        assert matching_live_key("slug-a", raw, now) is None

        past = now - timedelta(hours=48)
        raw_old, _expires = issue_temp_key("slug-old", 2, now=past)
        assert slug_has_live_key("slug-old", now) is False
        assert matching_live_key("slug-old", raw_old, now) is None

    def test_lock_tiers_and_a_second_connection_sees_the_deadline(self):
        now = utcnow()
        below = lock_deadline(LOCK_TIERS[0][0] - 1, now)
        assert below is None
        first = lock_deadline(LOCK_TIERS[0][0], now)
        assert first == now + LOCK_TIERS[0][1]
        highest = lock_deadline(LOCK_TIERS[-1][0] + 3, now)
        assert highest == now + LOCK_TIERS[-1][1]

        set_password("pw", now)
        for _ in range(LOCK_TIERS[0][0]):
            record_password_failure(now)
        with _connect_db() as db:
            row = db.execute(
                "SELECT failure_count, locked_until, password_hash FROM quiz_gate_credential WHERE id = 1"
            ).fetchone()
        assert row["failure_count"] == LOCK_TIERS[0][0]
        assert row["locked_until"] == format_ts(now + LOCK_TIERS[0][1])
        assert row["password_hash"] != "pw"
        assert "pw" not in (row["password_hash"] or "")


def _enable_public_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRANSPORT", "http")
    monkeypatch.setenv("DATA_BACKEND", "firestore")
    monkeypatch.setenv("QUIZ_COOKIE_SECRET", "cookie-secret")
    monkeypatch.setenv("SERVICE_URL", "https://quiz.example.com")


def _make_quiz(slug: str = "slug-one") -> int:
    return get_repo().quiz.create_session(
        "en",
        "Title",
        [{"question": "What is two?", "choices": ["2", "3"], "correct_index": 0}],
        slug=slug,
    )


class TestGatedHttp:
    def test_password_and_live_key_then_slug_api_only(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.quiz_gate import issue_temp_key, set_password
        from dynamic_prompt.quiz_server import _app

        _enable_public_gate(monkeypatch)
        _make_quiz("slug-one")
        set_password("open-sesame")
        raw, _expires = issue_temp_key("slug-one", 1)
        client = TestClient(_app)

        missing = client.get("/q/slug-one")
        assert missing.status_code == 404
        assert "gate-password" not in missing.text
        assert "What is two?" not in missing.text

        bad = client.get("/q/slug-one", params={"k": "not-the-key"})
        assert bad.status_code == 404
        assert get_repo().gate.get_credential().failure_count == 0

        form = client.get("/q/slug-one", params={"k": raw})
        assert form.status_code == 200
        assert 'data-gate="password"' in form.text
        assert "What is two?" not in form.text

        wrong = client.post(
            "/api/quizzes/slug-one/unlock",
            json={"password": "nope", "k": raw},
        )
        assert wrong.status_code == 401
        assert get_repo().gate.get_credential().failure_count == 1

        opened = client.post(
            "/api/quizzes/slug-one/unlock",
            json={"password": "open-sesame", "k": raw},
            follow_redirects=False,
        )
        assert opened.status_code == 303
        assert opened.headers["location"] == "/q/slug-one"
        assert "k=" not in opened.headers["location"]
        cookie = opened.headers["set-cookie"].lower()
        assert "httponly" in cookie
        assert "samesite=lax" in cookie
        assert "secure" not in cookie

        page = client.get("/q/slug-one")
        assert page.status_code == 200
        assert 'data-gate="shell"' in page.text
        assert "k=" not in str(page.url)

        quiz = client.get("/api/quizzes/slug-one")
        assert quiz.status_code == 200
        assert quiz.json()["questions"][0]["question"] == "What is two?"
        assert "correct_index" not in quiz.json()["questions"][0]
        assert client.get("/api/pending").json() == {}
        assert client.post("/api/submit", json={"session_id": 1, "answers": [0]}).status_code == 404
        assert client.get("/events").status_code == 404

        submitted = client.post("/api/quizzes/slug-one/submit", json={"answers": [0]})
        assert submitted.status_code == 200
        assert submitted.json()["details"][0]["correct_index"] == 0
        assert "model_answer" not in submitted.json()["details"][0]

        saved = client.post(
            "/api/save_words",
            json={"lang": "en", "words": "apple", "context": ""},
        )
        assert saved.status_code == 200
        anonymous = TestClient(_app)
        denied = anonymous.post(
            "/api/save_words",
            json={"lang": "en", "words": "pear", "context": ""},
        )
        assert denied.status_code == 401

        assert get_repo().gate.revoke_keys_for_slug("slug-one", format_ts(utcnow())) == 1
        assert client.get("/api/quizzes/slug-one").status_code == 404

        issue_temp_key("slug-one", 1)
        assert client.get("/api/quizzes/slug-one").status_code == 200

    def test_password_update_rejects_the_old_cookie(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.quiz_gate import issue_temp_key, set_password
        from dynamic_prompt.quiz_server import _app

        _enable_public_gate(monkeypatch)
        _make_quiz("slug-gen")
        set_password("first-password")
        raw, _expires = issue_temp_key("slug-gen", 1)
        client = TestClient(_app)
        opened = client.post(
            "/api/quizzes/slug-gen/unlock",
            json={"password": "first-password", "k": raw},
            follow_redirects=False,
        )
        assert opened.status_code == 303
        assert client.get("/api/quizzes/slug-gen").status_code == 200

        set_password("second-password")
        assert client.get("/api/quizzes/slug-gen").status_code == 404
        again = client.post(
            "/api/quizzes/slug-gen/unlock",
            json={"password": "second-password", "k": raw},
            follow_redirects=False,
        )
        assert again.status_code == 303
        assert client.get("/api/quizzes/slug-gen").status_code == 200

    def test_lock_is_visible_from_another_connection(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.quiz_gate import LOCK_TIERS, issue_temp_key, set_password
        from dynamic_prompt.quiz_server import _app

        _enable_public_gate(monkeypatch)
        _make_quiz("slug-lock")
        set_password("open-sesame")
        raw, _expires = issue_temp_key("slug-lock", 1)
        client = TestClient(_app)
        threshold = LOCK_TIERS[0][0]
        for _ in range(threshold):
            response = client.post(
                "/api/quizzes/slug-lock/unlock",
                json={"password": "wrong", "k": raw},
            )
        assert response.status_code == 429
        with _connect_db() as db:
            row = db.execute(
                "SELECT failure_count, locked_until FROM quiz_gate_credential WHERE id = 1"
            ).fetchone()
        assert row["failure_count"] == threshold
        assert row["locked_until"]
        held = client.post(
            "/api/quizzes/slug-lock/unlock",
            json={"password": "wrong", "k": raw},
        )
        assert held.status_code == 429
        assert get_repo().gate.get_credential().failure_count == threshold

    def test_stdio_url_has_no_key_and_the_page_opens(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.models import Language
        from dynamic_prompt.quiz_server import _app
        from dynamic_prompt.session import session

        monkeypatch.delenv("TRANSPORT", raising=False)
        monkeypatch.setenv("DATA_BACKEND", "sqlite")
        previous = session._lang
        session.lang = Language(code="en", label="English")
        try:
            from dynamic_prompt.tools import quiz

            monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
            set_password("open-sesame")
            text = quiz.send_quiz(
                "Stdio",
                '[{"question": "Q", "choices": ["A", "B"], "correct_index": 0}]',
            )
            url = next(line for line in text.splitlines() if line.startswith("URL: "))
            assert "?k=" not in url
            assert "open-sesame" not in text
            slug = url.rsplit("/", 1)[-1]
            client = TestClient(_app)
            assert client.get(f"/q/{slug}").status_code == 200
            assert client.get(f"/api/quizzes/{slug}").status_code == 200
        finally:
            session._lang = previous

    def test_https_cookie_is_secure(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.quiz_gate import issue_temp_key, set_password
        from dynamic_prompt.quiz_server import _app

        _enable_public_gate(monkeypatch)
        _make_quiz("slug-https")
        set_password("open-sesame")
        raw, _expires = issue_temp_key("slug-https", 1)
        client = TestClient(_app)
        opened = client.post(
            "/api/quizzes/slug-https/unlock",
            json={"password": "open-sesame", "k": raw},
            headers={"x-forwarded-proto": "https"},
            follow_redirects=False,
        )
        assert "secure" in opened.headers["set-cookie"].lower()

    def test_reissue_adds_a_key_without_copying_questions(self, monkeypatch: pytest.MonkeyPatch):
        from dynamic_prompt.models import Language
        from dynamic_prompt.session import session

        _enable_public_gate(monkeypatch)
        previous = session._lang
        session.lang = Language(code="en", label="English")
        try:
            from dynamic_prompt.tools import quiz

            pushed: list[dict] = []
            monkeypatch.setattr(quiz, "push_quiz", lambda data: pushed.append(data))
            set_password("open-sesame")
            text = quiz.send_quiz(
                "Once",
                '[{"question": "Q1", "choices": ["A", "B"], "correct_index": 0}]',
            )
            assert "?k=" in text
            assert "open-sesame" not in text
            assert pushed == []
            session_id = int(
                next(line for line in text.splitlines() if line.startswith("Session ID: ")).split(
                    ": "
                )[1]
            )
            slug = text.split("/q/", 1)[1].split("?", 1)[0]
            before = len(get_repo().quiz.get_by_slug(slug)["questions"])
            again = quiz.reissue_quiz_link(session_id)
            assert again.startswith("URL: ")
            assert "?k=" in again
            assert again != next(line for line in text.splitlines() if line.startswith("URL: "))
            assert len(get_repo().quiz.get_by_slug(slug)["questions"]) == before
            assert len(get_repo().gate.keys_for_slug(slug)) == 2
        finally:
            session._lang = previous

    def test_missing_cookie_secret_serves_no_quiz(self, monkeypatch: pytest.MonkeyPatch):
        from starlette.testclient import TestClient

        from dynamic_prompt.quiz_gate import issue_temp_key, set_password
        from dynamic_prompt.quiz_server import _app

        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("DATA_BACKEND", "firestore")
        monkeypatch.delenv("QUIZ_COOKIE_SECRET", raising=False)
        _make_quiz("slug-nosecret")
        set_password("open-sesame")
        raw, _expires = issue_temp_key("slug-nosecret", 1)
        client = TestClient(_app)
        assert client.get("/q/slug-nosecret", params={"k": raw}).status_code == 404
        assert client.get("/api/quizzes/slug-nosecret").status_code == 404
