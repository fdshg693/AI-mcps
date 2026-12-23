"""スラッグ URL と、提出前ペイロードから正答を外すことのテスト。"""

import json

from starlette.testclient import TestClient

from dynamic_prompt.models import Language
from dynamic_prompt.quiz_server import _app, quiz_routes
from dynamic_prompt.repo import get_repo
from dynamic_prompt.session import session


def _mc(question: str, correct: str = "A") -> dict:
    return {
        "question": question,
        "choices": [correct, "B"],
        "correct_index": 0,
        "question_type": "mc",
    }


class TestSlugRoutes:
    def test_quiz_routes_include_slug_paths(self):
        paths = [route.path for route in quiz_routes()]
        assert "/q/{slug}" in paths
        assert "/api/quizzes/{slug}" in paths
        assert paths.index("/q/{slug}") < len(paths)

    def test_slug_fetches_one_quiz_without_answers(self):
        repo = get_repo()
        sid_a = repo.quiz.create_session("en", "Alpha", [_mc("QA")], slug="slug-alpha")
        sid_b = repo.quiz.create_session(
            "en",
            "Beta",
            [
                _mc("QB"),
                {
                    "question": "Free?",
                    "question_type": "free",
                    "model_answer": "secret model",
                },
            ],
            slug="slug-beta",
        )

        client = TestClient(_app)
        alpha = client.get("/api/quizzes/slug-alpha")
        beta = client.get("/api/quizzes/slug-beta")
        missing = client.get("/api/quizzes/missing-slug")

        assert alpha.status_code == 200
        assert alpha.json()["session_id"] == sid_a
        assert alpha.json()["questions"] == [
            {"question": "QA", "choices": ["A", "B"], "question_type": "mc"}
        ]
        assert "correct_index" not in alpha.json()["questions"][0]
        assert beta.status_code == 200
        assert beta.json()["session_id"] == sid_b
        assert beta.json()["questions"][0]["question"] == "QB"
        assert "correct_index" not in beta.json()["questions"][0]
        assert beta.json()["questions"][1] == {"question": "Free?", "question_type": "free"}
        assert "model_answer" not in beta.json()["questions"][1]
        assert missing.status_code == 404

        page = client.get("/q/slug-alpha")
        assert page.status_code == 200
        assert "quiz.js" in page.text

    def test_root_pending_is_latest_and_strips_answers(self):
        from dynamic_prompt.repo.sqlite_repo.connection import _connect_db

        repo = get_repo()
        older = repo.quiz.create_session("en", "Older", [_mc("Old")], slug="slug-old")
        latest = repo.quiz.create_session("en", "Newer", [_mc("New")], slug="slug-new")
        # datetime('now') は秒精度なので、作成順が同秒だと最新の選択が安定しない。
        with _connect_db() as db:
            db.execute(
                "UPDATE quiz_sessions SET created_at = ? WHERE id = ?",
                ("2000-01-01 00:00:00", older),
            )

        client = TestClient(_app)
        pending = client.get("/api/pending")
        assert pending.status_code == 200
        body = pending.json()
        assert body["session_id"] == latest
        assert body["title"] == "Newer"
        assert "correct_index" not in body["questions"][0]
        # リポジトリ側には採点用の正答が残る。
        assert repo.quiz.get_by_slug("slug-new")["questions"][0]["correct_index"] == 0

    def test_submit_keeps_correct_index_and_drops_model_answer(self):
        repo = get_repo()
        sid = repo.quiz.create_session(
            "en",
            "Mixed",
            [
                _mc("QA"),
                {"question": "Free?", "question_type": "free", "model_answer": "secret model"},
            ],
            slug="slug-mixed",
        )
        client = TestClient(_app)
        resp = client.post("/api/submit", json={"session_id": sid, "answers": [0, "my text"]})
        assert resp.status_code == 200
        details = resp.json()["details"]
        assert details[0]["correct_index"] == 0
        assert details[0]["is_correct"] is True
        assert "model_answer" not in details[1]
        assert details[1]["user_answer_text"] == "my text"
        # 採点用の模範解答はリポジトリに残る。
        unscored = repo.quiz.get_unscored("en")
        assert unscored[0]["questions"][0]["model_answer"] == "secret model"


class TestSendToolUrls:
    def setup_method(self):
        self._previous = session._outside_lang
        session.lang = Language(code="en", label="English")

    def teardown_method(self):
        session._outside_lang = self._previous

    def test_two_sends_return_different_urls_without_answers(self, monkeypatch):
        from dynamic_prompt.tools import quiz

        pushed = []
        monkeypatch.setattr(quiz, "push_quiz", lambda data: pushed.append(data))
        monkeypatch.delenv("TRANSPORT", raising=False)

        first = quiz.send_quiz("One", json.dumps([_mc("Q1")]))
        second = quiz.send_free_quiz(
            "Two",
            json.dumps([{"question": "Q2", "model_answer": "secret model"}]),
        )
        url1 = next(line for line in first.splitlines() if line.startswith("URL: "))
        url2 = next(line for line in second.splitlines() if line.startswith("URL: "))
        assert url1.startswith("URL: http://127.0.0.1:8765/q/")
        assert url2.startswith("URL: http://127.0.0.1:8765/q/")
        assert url1 != url2
        assert "correct_index" not in pushed[0]["questions"][0]
        assert "model_answer" not in pushed[0]["questions"][0]
        assert "model_answer" not in pushed[1]["questions"][0]
        assert "secret model" not in first
        assert "secret model" not in second

        slug1 = url1.rsplit("/", 1)[-1]
        slug2 = url2.rsplit("/", 1)[-1]
        client = TestClient(_app)
        assert client.get(f"/api/quizzes/{slug1}").json()["title"] == "One"
        assert client.get(f"/api/quizzes/{slug2}").json()["title"] == "Two"
        assert client.get(f"/api/quizzes/{slug1}").json()["questions"][0]["question"] == "Q1"

    def test_http_mode_uses_service_url(self, monkeypatch):
        from dynamic_prompt.tools import quiz

        monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.setenv("SERVICE_URL", "https://quiz.example.com/")
        text = quiz.send_quiz("Http", json.dumps([_mc("Q")]))
        assert "URL: https://quiz.example.com/q/" in text

    def test_http_mode_service_url_unset_or_empty(self, monkeypatch):
        from dynamic_prompt.tools import quiz

        monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
        monkeypatch.setenv("TRANSPORT", "http")
        monkeypatch.delenv("SERVICE_URL", raising=False)
        unset = quiz.send_quiz("Unset", json.dumps([_mc("Q")]))
        monkeypatch.setenv("SERVICE_URL", "")
        empty = quiz.send_quiz("Empty", json.dumps([_mc("Q")]))
        assert "URL: http://localhost:8080/q/" in unset
        assert "URL: /q/" in empty

    def test_stdio_prefers_active_port_then_configured_port(self, monkeypatch):
        from dynamic_prompt.config import config_store
        from dynamic_prompt.tools import quiz

        monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
        monkeypatch.setenv("TRANSPORT", "stdio")
        monkeypatch.setenv("SERVICE_URL", "https://quiz.example.com")
        configured = config_store.app_config.quiz_server_port
        active = configured + 1
        monkeypatch.setattr(quiz, "get_active_port", lambda: active)
        running = quiz.send_quiz("Running", json.dumps([_mc("Q")]))
        monkeypatch.setattr(quiz, "get_active_port", lambda: None)
        stopped = quiz.send_quiz("Stopped", json.dumps([_mc("Q")]))
        assert f"URL: http://127.0.0.1:{active}/q/" in running
        assert f"URL: http://127.0.0.1:{configured}/q/" in stopped
