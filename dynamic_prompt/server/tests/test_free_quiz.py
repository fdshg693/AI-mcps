"""自由回答クイズの単体テスト — DB保存・提出・採点。"""

from types import SimpleNamespace

import pytest

from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db
from dynamic_prompt.tools import quiz


# ---------------------------------------------------------------------------
# quiz.create_session (free questions)
# ---------------------------------------------------------------------------


class TestSaveFreeQuizSession:
    def test_saves_free_questions(self):
        questions = [
            {"question": "Translate: hello", "model_answer": "bonjour", "question_type": "free"},
            {
                "question": "Translate: goodbye",
                "model_answer": "au revoir",
                "question_type": "free",
            },
        ]
        sid = get_repo().quiz.create_session("fr", "Free Quiz", questions)
        assert sid is not None

        with _connect_db() as db:
            rows = db.execute(
                "SELECT question_text, question_type, model_answer, choices, correct_index "
                "FROM quiz_questions WHERE session_id = ? ORDER BY question_index",
                (sid,),
            ).fetchall()
            assert len(rows) == 2
            assert rows[0][0] == "Translate: hello"
            assert rows[0][1] == "free"
            assert rows[0][2] == "bonjour"
            assert rows[0][3] == "[]"
            assert rows[0][4] == 0

    def test_saves_mixed_questions(self):
        """MC と free が混在するクイズを保存できる。"""
        questions = [
            {"question": "MC Q1", "choices": ["A", "B"], "correct_index": 0},
            {"question": "Free Q1", "model_answer": "answer1", "question_type": "free"},
        ]
        sid = get_repo().quiz.create_session("en", "Mixed Quiz", questions)

        with _connect_db() as db:
            rows = db.execute(
                "SELECT question_type, model_answer "
                "FROM quiz_questions WHERE session_id = ? ORDER BY question_index",
                (sid,),
            ).fetchall()
            assert (rows[0]["question_type"], rows[0]["model_answer"]) == ("mc", None)
            assert (rows[1]["question_type"], rows[1]["model_answer"]) == ("free", "answer1")

    def test_free_session_starts_as_pending(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        with _connect_db() as db:
            row = db.execute(
                "SELECT submitted_at, scored_at FROM quiz_sessions WHERE id = ?",
                (sid,),
            ).fetchone()
            assert row[0] is None
            assert row[1] is None


# ---------------------------------------------------------------------------
# quiz.submit_answers (free questions)
# ---------------------------------------------------------------------------


class TestSubmitFreeQuizAnswers:
    def test_submit_free_answers(self):
        sid = get_repo().quiz.create_session(
            "fr",
            "Free Quiz",
            [
                {"question": "Translate: cat", "model_answer": "chat", "question_type": "free"},
                {"question": "Translate: dog", "model_answer": "chien", "question_type": "free"},
            ],
        )
        result = get_repo().quiz.submit_answers(sid, ["chat", "le chien"])

        assert result["session_id"] == sid
        assert result["has_free"] is True
        assert result["mc_total"] == 0
        assert result["correct_count"] == 0  # free questions are not scored yet
        assert len(result["details"]) == 2
        assert result["details"][0]["question_type"] == "free"
        assert result["details"][0]["user_answer_text"] == "chat"
        assert result["details"][0]["is_correct"] is None
        assert result["details"][1]["user_answer_text"] == "le chien"

    def test_submit_mixed_answers(self):
        """MC + free 混在クイズの回答提出。"""
        sid = get_repo().quiz.create_session(
            "en",
            "Mixed",
            [
                {"question": "MC Q", "choices": ["A", "B"], "correct_index": 0},
                {"question": "Free Q", "model_answer": "answer", "question_type": "free"},
            ],
        )
        result = get_repo().quiz.submit_answers(sid, [0, "my answer"])

        assert result["mc_total"] == 1
        assert result["has_free"] is True
        assert result["correct_count"] == 1  # MC correct
        assert result["details"][0]["question_type"] == "mc"
        assert result["details"][0]["is_correct"] is True
        assert result["details"][1]["question_type"] == "free"
        assert result["details"][1]["user_answer_text"] == "my answer"
        assert result["details"][1]["is_correct"] is None

    def test_submit_marks_submitted_at(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["answer"])
        with _connect_db() as db:
            row = db.execute(
                "SELECT submitted_at FROM quiz_sessions WHERE id = ?",
                (sid,),
            ).fetchone()
            assert row[0] is not None

    def test_user_answer_text_saved_in_db(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["my text answer"])
        with _connect_db() as db:
            row = db.execute(
                "SELECT user_answer_text FROM quiz_questions WHERE session_id = ?",
                (sid,),
            ).fetchone()
            assert row[0] == "my text answer"


# ---------------------------------------------------------------------------
# quiz.get_pending (free questions)
# ---------------------------------------------------------------------------


class TestGetPendingFreeQuiz:
    def test_returns_free_quiz_with_type(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Pending Free",
            [
                {"question": "Free Q1", "model_answer": "A1", "question_type": "free"},
            ],
        )
        pending = get_repo().quiz.get_pending()
        assert pending is not None
        assert pending["session_id"] == sid
        assert pending["questions"][0]["question_type"] == "free"
        assert "choices" not in pending["questions"][0]

    def test_returns_mixed_quiz_with_types(self):
        get_repo().quiz.create_session(
            "en",
            "Mixed",
            [
                {"question": "MC Q", "choices": ["A", "B"], "correct_index": 0},
                {"question": "Free Q", "model_answer": "ans", "question_type": "free"},
            ],
        )
        pending = get_repo().quiz.get_pending()
        assert pending["questions"][0]["question_type"] == "mc"
        assert "choices" in pending["questions"][0]
        assert pending["questions"][1]["question_type"] == "free"
        assert "choices" not in pending["questions"][1]


# ---------------------------------------------------------------------------
# quiz.get_unscored
# ---------------------------------------------------------------------------


class TestGetUnscoredSessions:
    def test_returns_submitted_unscored(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free Quiz",
            [
                {"question": "Q1", "model_answer": "A1", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["my answer"])

        sessions = get_repo().quiz.get_unscored("en")
        assert len(sessions) == 1
        assert sessions[0]["session_id"] == sid
        assert len(sessions[0]["questions"]) == 1
        assert sessions[0]["questions"][0]["user_answer_text"] == "my answer"

    def test_excludes_scored_sessions(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["ans"])
        get_repo().quiz.score_free_answers(sid, [{"question_index": 0, "is_correct": True}])

        sessions = get_repo().quiz.get_unscored("en")
        assert len(sessions) == 0

    def test_excludes_mc_only_sessions(self):
        sid = get_repo().quiz.create_session(
            "en",
            "MC Quiz",
            [
                {"question": "Q", "choices": ["A", "B"], "correct_index": 0},
            ],
        )
        get_repo().quiz.submit_answers(sid, [0])

        sessions = get_repo().quiz.get_unscored("en")
        assert len(sessions) == 0

    def test_excludes_unsubmitted(self):
        get_repo().quiz.create_session(
            "en",
            "Not submitted",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        sessions = get_repo().quiz.get_unscored("en")
        assert len(sessions) == 0

    def test_filters_by_language(self):
        sid = get_repo().quiz.create_session(
            "fr",
            "French",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["ans"])

        assert len(get_repo().quiz.get_unscored("fr")) == 1
        assert len(get_repo().quiz.get_unscored("en")) == 0

    def test_respects_limit(self):
        for i in range(5):
            sid = get_repo().quiz.create_session(
                "en",
                f"Quiz {i}",
                [
                    {"question": "Q", "model_answer": "A", "question_type": "free"},
                ],
            )
            get_repo().quiz.submit_answers(sid, ["ans"])

        sessions = get_repo().quiz.get_unscored("en", limit=3)
        assert len(sessions) == 3


# ---------------------------------------------------------------------------
# quiz.score_free_answers
# ---------------------------------------------------------------------------


class TestScoreFreeAnswers:
    def test_scores_correct_and_incorrect(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free Quiz",
            [
                {"question": "Q1", "model_answer": "A1", "question_type": "free"},
                {"question": "Q2", "model_answer": "A2", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["A1", "wrong"])

        result = get_repo().quiz.score_free_answers(
            sid,
            [
                {"question_index": 0, "is_correct": True},
                {"question_index": 1, "is_correct": False},
            ],
        )
        assert result["scored_count"] == 2
        assert result["correct_count"] == 1

        with _connect_db() as db:
            rows = db.execute(
                "SELECT question_index, is_correct "
                "FROM quiz_questions WHERE session_id = ? AND question_type = 'free' "
                "ORDER BY question_index",
                (sid,),
            ).fetchall()
            assert rows[0][1] == 1  # correct
            assert rows[1][1] == 0  # incorrect

    def test_sets_scored_at(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["ans"])
        get_repo().quiz.score_free_answers(sid, [{"question_index": 0, "is_correct": True}])

        with _connect_db() as db:
            row = db.execute(
                "SELECT scored_at FROM quiz_sessions WHERE id = ?",
                (sid,),
            ).fetchone()
            assert row[0] is not None

    def test_does_not_affect_mc_questions(self):
        """MC 問題は score_free_answers で変更されない。"""
        sid = get_repo().quiz.create_session(
            "en",
            "Mixed",
            [
                {"question": "MC Q", "choices": ["A", "B"], "correct_index": 0},
                {"question": "Free Q", "model_answer": "ans", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, [1, "my answer"])  # MC wrong, free answer

        get_repo().quiz.score_free_answers(sid, [{"question_index": 1, "is_correct": True}])

        with _connect_db() as db:
            mc_row = db.execute(
                "SELECT is_correct FROM quiz_questions WHERE session_id = ? AND question_index = 0",
                (sid,),
            ).fetchone()
            assert mc_row[0] == 0  # MC still wrong (not affected)


# ---------------------------------------------------------------------------
# quiz.get_recent_results (free questions)
# ---------------------------------------------------------------------------


class TestGetQuizResultsFree:
    def test_results_include_free_question_details(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Free Results",
            [
                {"question": "Q1", "model_answer": "A1", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["my answer"])

        results = get_repo().quiz.get_recent_results("en")
        assert len(results) == 1
        q = results[0]["questions"][0]
        assert q["question_type"] == "free"
        assert q["model_answer"] == "A1"
        assert q["user_answer_text"] == "my answer"
        assert q["is_correct"] is None  # not scored yet

    def test_results_include_scored_at(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Scored",
            [
                {"question": "Q", "model_answer": "A", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, ["A"])
        get_repo().quiz.score_free_answers(sid, [{"question_index": 0, "is_correct": True}])

        results = get_repo().quiz.get_recent_results("en")
        assert results[0]["scored_at"] is not None
        assert results[0]["questions"][0]["is_correct"] is True

    def test_results_mixed_quiz(self):
        sid = get_repo().quiz.create_session(
            "en",
            "Mixed",
            [
                {"question": "MC Q", "choices": ["A", "B"], "correct_index": 0},
                {"question": "Free Q", "model_answer": "ans", "question_type": "free"},
            ],
        )
        get_repo().quiz.submit_answers(sid, [0, "my answer"])

        results = get_repo().quiz.get_recent_results("en")
        qs = results[0]["questions"]
        assert qs[0]["question_type"] == "mc"
        assert qs[0]["is_correct"] is True
        assert qs[1]["question_type"] == "free"
        assert qs[1]["user_answer_text"] == "my answer"


# ---------------------------------------------------------------------------
# tools.quiz.get_quiz_results (出力の文面)
# ---------------------------------------------------------------------------


def _fake_results(monkeypatch, results):
    """repo の戻り値を差し替え、呼び出し引数の記録を返す。"""
    calls = []

    def get_recent_results(lang, limit, owner):
        calls.append((lang, limit, owner))
        return results

    repo = SimpleNamespace(quiz=SimpleNamespace(get_recent_results=get_recent_results))
    monkeypatch.setattr(quiz, "get_repo", lambda: repo)
    monkeypatch.setattr(quiz, "caller_email", lambda: "alice@example.com")
    return calls


def _session(**overrides):
    return {
        "title": "Title",
        "submitted_at": "2026-01-02 03:04:05",
        "correct_count": 1,
        "total_count": 1,
        "questions": [],
        **overrides,
    }


def _free_question(**overrides):
    return {
        "question_type": "free",
        "index": 0,
        "question_text": "FQ",
        "is_correct": None,
        "user_answer_text": "mine",
        "model_answer": "model",
        **overrides,
    }


def _mc_question(**overrides):
    return {
        "index": 0,
        "question_text": "MQ",
        "is_correct": True,
        "user_choice": "A",
        "correct_choice": "A",
        **overrides,
    }


class TestGetQuizResultsText:
    def test_formats_sessions_and_questions_in_order(self, monkeypatch):
        _fake_results(
            monkeypatch,
            [
                _session(
                    title="First",
                    correct_count=2,
                    total_count=3,
                    scored_at="2026-01-03 00:00:00",
                    questions=[
                        _free_question(index=0, is_correct=True),
                        _free_question(index=1, is_correct=False),
                        _free_question(index=2, is_correct=None),
                        _mc_question(index=3),
                        _mc_question(
                            index=4,
                            question_type="mc",
                            is_correct=False,
                            user_choice="B",
                        ),
                        _mc_question(index=5, is_correct=None, user_choice=None),
                    ],
                ),
                _session(title="Second", submitted_at="2026-01-01 00:00:00", scored_at=None),
            ],
        )

        assert quiz.get_quiz_results("fr") == (
            "## First (2026-01-02 03:04:05)\n"
            "Score: 2/3 (67%)\n"
            "Free answers scored at: 2026-01-03 00:00:00\n"
            "  - Q1 [free]: FQ [correct] (user: mine, expected: model)\n"
            "  - Q2 [free]: FQ [wrong] (user: mine, expected: model)\n"
            "  - Q3 [free]: FQ [unscored] (user: mine, expected: model)\n"
            "  - Q4: MQ [correct] (answered: A, correct: A)\n"
            "  - Q5: MQ [wrong] (answered: B, correct: A)\n"
            "  - Q6: MQ [wrong] (answered: None, correct: A)\n"
            "\n"
            "## Second (2026-01-01 00:00:00)\n"
            "Score: 1/1 (100%)\n"
        )

    @pytest.mark.parametrize(
        ("score", "total", "line"),
        [
            (0, 0, "Score: 0/0 (0%)"),
            (1, 0, "Score: 1/0 (0%)"),
            (1, -1, "Score: 1/-1 (0%)"),
            (1, 1, "Score: 1/1 (100%)"),
            (1, 2, "Score: 1/2 (50%)"),
        ],
    )
    def test_percentage_boundaries(self, monkeypatch, score, total, line):
        _fake_results(monkeypatch, [_session(correct_count=score, total_count=total)])

        assert quiz.get_quiz_results("en") == f"## Title (2026-01-02 03:04:05)\n{line}\n"

    @pytest.mark.parametrize("value", [1, 0])
    def test_free_status_requires_real_bool(self, monkeypatch, value):
        _fake_results(monkeypatch, [_session(questions=[_free_question(is_correct=value)])])

        assert "  - Q1 [free]: FQ [unscored] " in quiz.get_quiz_results("en")

    @pytest.mark.parametrize(("value", "mark"), [(1, "correct"), (0, "wrong")])
    def test_choice_mark_uses_truthiness(self, monkeypatch, value, mark):
        _fake_results(monkeypatch, [_session(questions=[_mc_question(is_correct=value)])])

        assert f"  - Q1: MQ [{mark}] " in quiz.get_quiz_results("en")

    @pytest.mark.parametrize("results", [[], None])
    def test_no_results_message(self, monkeypatch, results):
        _fake_results(monkeypatch, results)

        assert quiz.get_quiz_results("en") == "No completed quizzes found."

    def test_passes_language_limit_and_owner_to_repo(self, monkeypatch):
        calls = _fake_results(monkeypatch, [])

        quiz.get_quiz_results(" fr ")
        quiz.get_quiz_results("en", limit=2)

        assert calls == [("fr", 5, "alice@example.com"), ("en", 2, "alice@example.com")]

    def test_blank_language_raises_before_reading_repo(self, monkeypatch):
        calls = _fake_results(monkeypatch, [])

        with pytest.raises(ValueError, match="No language given"):
            quiz.get_quiz_results("  ")

        assert calls == []

    @pytest.mark.parametrize(
        "key", ["title", "submitted_at", "correct_count", "total_count", "questions"]
    )
    def test_missing_session_key_raises(self, monkeypatch, key):
        session = _session()
        del session[key]
        _fake_results(monkeypatch, [session])

        with pytest.raises(KeyError, match=key):
            quiz.get_quiz_results("en")

    @pytest.mark.parametrize(
        ("make", "key"),
        [
            (_free_question, "index"),
            (_free_question, "question_text"),
            (_free_question, "is_correct"),
            (_free_question, "user_answer_text"),
            (_free_question, "model_answer"),
            (_mc_question, "index"),
            (_mc_question, "question_text"),
            (_mc_question, "is_correct"),
            (_mc_question, "user_choice"),
            (_mc_question, "correct_choice"),
        ],
    )
    def test_missing_question_key_raises(self, monkeypatch, make, key):
        question = make()
        del question[key]
        _fake_results(monkeypatch, [_session(questions=[question])])

        with pytest.raises(KeyError, match=key):
            quiz.get_quiz_results("en")
