"""リポジトリ層のバックエンド非依存な契約テスト。

``get_repo()`` 経由でのみデータ操作し、SQLite と Firestore の両実装が同じ振る舞いを
することを保証する。

- ``sqlite`` は常に実行する。
- ``firestore`` は ``FIRESTORE_EMULATOR_HOST`` がセットされている時だけ実行する
  (未設定なら自動でスキップ)。CI 高速化のため、デフォルトでは sqlite のみ走る。

エミュレータ起動例:
    gcloud beta emulators firestore start --host-port=127.0.0.1:8085
    $env:FIRESTORE_EMULATOR_HOST="127.0.0.1:8085"
    $env:GOOGLE_CLOUD_PROJECT="dynamic-prompt-mcp-test"
    uv run --project . pytest server/tests/test_repo_contract.py -v
"""

import os

import pytest

from dynamic_prompt.repo import init_repo

_BACKENDS = ["sqlite"]
if os.environ.get("FIRESTORE_EMULATOR_HOST"):
    _BACKENDS.append("firestore")


def _clear_firestore() -> None:
    """エミュレータ上の全コレクションを削除する。"""
    from dynamic_prompt.repo import build_firestore_repo
    from dynamic_prompt.repo.firestore_repo.support import (
        _COUNTERS,
        _GATE,
        _SESSIONS,
        _TEMP_KEYS,
        _TOPICS,
        _WORDS,
    )

    client = build_firestore_repo().vocab._client
    for coll_name in (_WORDS, _TOPICS, _COUNTERS, _TEMP_KEYS, _GATE):
        for doc in client.collection(coll_name).list_documents():
            doc.delete()
    for doc in client.collection(_SESSIONS).list_documents():
        for sub in doc.collections():
            for q in sub.list_documents():
                q.delete()
        doc.delete()


@pytest.fixture(params=_BACKENDS)
def repo(request):
    """各バックエンドで初期化済みの RepoBundle を返す。データは事前にクリアする。"""
    backend = request.param
    if backend == "sqlite":
        from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

        bundle = init_repo("sqlite")
        with conn_mod._connect_db() as db:
            for table in (
                "quiz_questions",
                "quiz_sessions",
                "unknown_words",
                "story_topics",
                "quiz_temp_keys",
                "quiz_gate_credentials",
            ):
                db.execute(f"DELETE FROM {table}")
    else:
        _clear_firestore()
        bundle = init_repo("firestore")
    yield bundle
    # 後続テスト (SQLite 前提の autouse フィクスチャ等) のため既定へ戻す。
    init_repo("sqlite")


# ---------------------------------------------------------------------------
# Vocab
# ---------------------------------------------------------------------------


class TestVocab:
    def test_save_and_review_pool(self, repo):
        saved = repo.vocab.save_words("en", ["  Apple ", "banana", "", "  "])
        assert saved == ["apple", "banana"]
        pool = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        words = {p["word"] for p in pool}
        assert words == {"apple", "banana"}
        assert all(p["status"] == "unlearned" for p in pool)

    def test_save_preserves_status_updates_context(self, repo):
        repo.vocab.save_words("en", ["grape"])
        # grape を wrong にする (incorrect 回答経由)
        repo.vocab.process_answers("en", [], ["grape"])
        repo.vocab.save_words("en", ["grape"], context="new context")
        pool = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        grape = next(p for p in pool if p["word"] == "grape")
        assert grape["status"] == "wrong"
        assert grape["context"] == "new context"

    def test_correct_unlearned_removes(self, repo):
        repo.vocab.save_words("en", ["x"])
        msgs = repo.vocab.process_answers("en", ["x"], [])
        assert "removed" in msgs[0]
        pool = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        assert pool == []

    def test_wrong_then_correct_moves_to_memory_test_hidden(self, repo):
        repo.vocab.save_words("en", ["y"])
        repo.vocab.process_answers("en", [], ["y"])  # -> wrong
        repo.vocab.process_answers("en", ["y"], [])  # -> memory_test (hidden)
        # period 大: まだ隠れている
        pool = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        assert all(p["word"] != "y" for p in pool)
        # period 0: 即復習対象
        pool2 = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=0)
        assert any(p["word"] == "y" and p["status"] == "memory_test" for p in pool2)

    def test_process_answer_not_found(self, repo):
        msgs = repo.vocab.process_answers("en", ["ghost"], [])
        assert "not found" in msgs[0]

    def test_admin_round_trip_keeps_timestamps(self, repo):
        repo.vocab.save_words("En", ["Apple"], context="note")
        repo.vocab.process_answers("En", [], ["apple"])
        repo.vocab.process_answers("En", ["apple"], [])
        rows = repo.vocab.list_for_admin()
        assert len(rows) == 1
        row = rows[0]
        assert set(row) == {
            "id",
            "lang",
            "word",
            "context",
            "status",
            "reviewed_at",
            "created_at",
            "owner",
        }
        assert row["owner"] == ""
        assert isinstance(row["id"], str) and row["id"]
        assert row["lang"] == "En"
        assert row["word"] == "apple"
        assert row["context"] == "note"
        assert row["status"] == "memory_test"
        assert row["created_at"]
        assert row["reviewed_at"]

        cleared = repo.vocab.update_for_admin(row["id"], {"status": "unlearned", "context": ""})
        assert cleared["id"] == row["id"]
        assert cleared["status"] == "unlearned"
        assert cleared["context"] is None
        assert cleared["created_at"] == row["created_at"]
        assert cleared["reviewed_at"] == row["reviewed_at"]

        context_only = repo.vocab.update_for_admin(row["id"], {"context": "next"})
        assert context_only["status"] == "unlearned"
        assert context_only["context"] == "next"
        assert context_only["created_at"] == row["created_at"]
        assert context_only["reviewed_at"] == row["reviewed_at"]

        assert repo.vocab.update_for_admin("missing-word", {"status": "wrong"}) is None
        assert repo.vocab.delete_for_admin("missing-word") is False
        assert repo.vocab.delete_for_admin(row["id"]) is True
        assert repo.vocab.list_for_admin() == []

    def test_same_word_does_not_cross_owners(self, repo):
        repo.vocab.save_words("en", ["apple"], context="mine")
        repo.vocab.save_words("en", ["Apple"], context="theirs", owner="B@Example.com")
        mine = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        theirs = repo.vocab.get_review_pool(
            "en", limit=10, memory_test_period_hours=24, owner="b@example.com"
        )
        assert [(p["word"], p["context"], p["status"]) for p in mine] == [
            ("apple", "mine", "unlearned")
        ]
        assert [(p["word"], p["context"]) for p in theirs] == [("apple", "theirs")]
        repo.vocab.process_answers("en", [], ["apple"], owner="b@example.com")
        mine_again = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        assert mine_again[0]["status"] == "unlearned"
        theirs_again = repo.vocab.get_review_pool(
            "en", limit=10, memory_test_period_hours=24, owner="b@example.com"
        )
        assert theirs_again[0]["status"] == "wrong"
        assert {row["owner"] for row in repo.vocab.list_for_admin()} == {"", "b@example.com"}

    def test_legacy_firestore_word_is_left_in_place(self, repo):
        from dynamic_prompt.repo.firestore_repo.support import _WORDS
        from dynamic_prompt.repo.firestore_repo.vocab import FirestoreVocabRepo, _word_doc_id

        if not isinstance(repo.vocab, FirestoreVocabRepo):
            return
        legacy_id = "en__apple"
        repo.vocab._client.collection(_WORDS).document(legacy_id).set(
            {
                "lang": "en",
                "word": "apple",
                "context": "legacy",
                "status": "unlearned",
            }
        )
        repo.vocab.save_words("en", ["apple"], context="fresh")
        legacy = repo.vocab._client.collection(_WORDS).document(legacy_id).get().to_dict()
        assert legacy["context"] == "legacy"
        fresh_id = _word_doc_id("", "en", "apple")
        assert fresh_id != legacy_id
        fresh = repo.vocab._client.collection(_WORDS).document(fresh_id).get().to_dict()
        assert fresh["context"] == "fresh"
        assert fresh["owner"] == ""
        pool = repo.vocab.get_review_pool("en", limit=10, memory_test_period_hours=24)
        assert [p["context"] for p in pool] == ["fresh"]
        listed = [row for row in repo.vocab.list_for_admin() if row["word"] == "apple"]
        assert len(listed) == 2


# ---------------------------------------------------------------------------
# Vocab status transitions (backend specific writes)
# ---------------------------------------------------------------------------

# (開始 status, 正答か, メッセージ末尾, 遷移後 status。None は削除)
_TRANSITIONS = [
    ("unlearned", True, "correct, removed", None),
    ("wrong", True, "correct, moved to review", "memory_test"),
    ("memory_test", True, "correct, fully learned", None),
    ("mystery", True, "correct, fully learned", None),
    ("unlearned", False, "incorrect, marked difficult", "wrong"),
    ("wrong", False, "incorrect, stays difficult", "wrong"),
    ("memory_test", False, "incorrect, back to difficult", "wrong"),
    ("mystery", False, "incorrect, back to difficult", "wrong"),
]
_OLD_REVIEWED_AT = "2000-01-01 00:00:00"


class _FakeSnapshot:
    def __init__(self, data):
        self.exists = data is not None
        self._data = data

    def to_dict(self):
        return None if self._data is None else dict(self._data)


class _FakeDocument:
    def __init__(self, client, key):
        self._client = client
        self._key = key

    def get(self):
        return _FakeSnapshot(self._client.docs.get(self._key))

    def set(self, data):
        self._client.writes.append(("set", self._key, dict(data)))
        self._client.docs[self._key] = dict(data)

    def update(self, data):
        self._client.writes.append(("update", self._key, dict(data)))
        self._client.docs[self._key].update(data)

    def delete(self):
        self._client.writes.append(("delete", self._key, None))
        del self._client.docs[self._key]


class _FakeCollection:
    def __init__(self, client, name):
        self._client = client
        self._name = name

    def document(self, doc_id):
        return _FakeDocument(self._client, (self._name, doc_id))


class _FakeFirestore:
    """エミュレータ無しで書き込み内容を確かめるための最小の代役。"""

    def __init__(self):
        self.docs = {}
        self.writes = []

    def collection(self, name):
        return _FakeCollection(self, name)


def _fake_firestore_vocab(words, lang="en", owner=""):
    from dynamic_prompt.repo.firestore_repo.vocab import FirestoreVocabRepo

    client = _FakeFirestore()
    vocab = FirestoreVocabRepo(client)
    vocab.save_words(lang, words, owner=owner)
    client.writes.clear()
    return vocab, client


class TestFirestoreVocabTransitions:
    @pytest.mark.parametrize(
        "status,is_correct,tail,after",
        [
            *_TRANSITIONS,
            (None, True, "correct, fully learned", None),
            (None, False, "incorrect, back to difficult", "wrong"),
        ],
    )
    def test_transition(self, status, is_correct, tail, after):
        from google.cloud import firestore

        vocab, client = _fake_firestore_vocab(["apple"])
        ((key, doc),) = client.docs.items()
        if status is None:
            del doc["status"]
        else:
            doc["status"] = status
        doc["reviewed_at"] = _OLD_REVIEWED_AT

        answers = (["  ApPle "], []) if is_correct else ([], ["  ApPle "])
        assert vocab.process_answers("en", *answers) == [f"'ApPle': {tail}"]

        if after is None:
            assert client.writes == [("delete", key, None)]
            assert client.docs == {}
        elif is_correct:
            expected = {"status": "memory_test", "reviewed_at": firestore.SERVER_TIMESTAMP}
            assert client.writes == [("update", key, expected)]
        elif status == "wrong":
            assert client.writes == []
            assert client.docs[key]["reviewed_at"] == _OLD_REVIEWED_AT
        elif status == "unlearned":
            assert client.writes == [("update", key, {"status": "wrong"})]
        else:
            assert client.writes == [("update", key, {"status": "wrong", "reviewed_at": None})]

    def test_not_found_writes_nothing(self):
        vocab, client = _fake_firestore_vocab(["apple"])
        assert vocab.process_answers("en", [" Ghost "], ["Phantom"]) == [
            "'Ghost': not found",
            "'Phantom': not found",
        ]
        assert vocab.process_answers("fr", ["apple"], []) == ["'apple': not found"]
        assert vocab.process_answers("en", ["apple"], [], owner="b@example.com") == [
            "'apple': not found"
        ]
        assert client.writes == []

    def test_correct_first_and_owner_is_normalized(self):
        vocab, client = _fake_firestore_vocab(["a", "b"], owner="b@example.com")
        msgs = vocab.process_answers("en", ["b"], ["a", "b"], owner="B@Example.com")
        assert msgs == [
            "'b': correct, removed",
            "'a': incorrect, marked difficult",
            "'b': not found",
        ]
        assert [(d["word"], d["status"]) for d in client.docs.values()] == [("a", "wrong")]


@pytest.fixture
def sqlite_vocab():
    from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

    bundle = init_repo("sqlite")
    with conn_mod._connect_db() as db:
        db.execute("DELETE FROM unknown_words")
    return bundle.vocab


def _sqlite_word_rows():
    from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

    with conn_mod._connect_db() as db:
        rows = db.execute("SELECT owner, lang, word, status, reviewed_at FROM unknown_words")
        return {(r["owner"], r["lang"], r["word"]): (r["status"], r["reviewed_at"]) for r in rows}


class TestSqliteVocabTransitions:
    @pytest.mark.parametrize("status,is_correct,tail,after", _TRANSITIONS)
    def test_transition_touches_only_the_target_row(
        self, sqlite_vocab, status, is_correct, tail, after
    ):
        from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

        sqlite_vocab.save_words("en", ["apple", "banana"])
        sqlite_vocab.save_words("fr", ["apple"])
        sqlite_vocab.save_words("en", ["apple"], owner="b@example.com")
        with conn_mod._connect_db() as db:
            db.execute(
                "UPDATE unknown_words SET status = ?, reviewed_at = ?", (status, _OLD_REVIEWED_AT)
            )
        expected = _sqlite_word_rows()

        answers = (["  ApPle "], []) if is_correct else ([], ["  ApPle "])
        assert sqlite_vocab.process_answers("en", *answers) == [f"'ApPle': {tail}"]

        rows = _sqlite_word_rows()
        target = ("", "en", "apple")
        if after is None:
            del expected[target]
        elif is_correct:
            reviewed_at = rows[target][1]
            assert reviewed_at is not None and reviewed_at > _OLD_REVIEWED_AT
            expected[target] = (after, reviewed_at)
        elif status in ("unlearned", "wrong"):
            expected[target] = (after, _OLD_REVIEWED_AT)
        else:
            expected[target] = (after, None)
        assert rows == expected

    def test_not_found_and_answer_order(self, sqlite_vocab):
        sqlite_vocab.save_words("en", ["a", "b"], owner="b@example.com")
        msgs = sqlite_vocab.process_answers("en", [" Ghost ", "b"], ["a", "b"], "B@Example.com")
        assert msgs == [
            "'Ghost': not found",
            "'b': correct, removed",
            "'a': incorrect, marked difficult",
            "'b': not found",
        ]
        assert _sqlite_word_rows() == {("b@example.com", "en", "a"): ("wrong", None)}


# ---------------------------------------------------------------------------
# Quiz (MC)
# ---------------------------------------------------------------------------


class TestQuizMc:
    def _make(self, repo, lang="en", title="Quiz"):
        return repo.quiz.create_session(
            lang,
            title,
            [
                {"question": "Q1", "choices": ["A", "B"], "correct_index": 0},
                {"question": "Q2", "choices": ["X", "Y"], "correct_index": 1},
            ],
        )

    def test_create_returns_int_id(self, repo):
        sid = self._make(repo)
        assert isinstance(sid, int)

    def test_pending_then_submit(self, repo):
        sid = self._make(repo, title="Pending")
        pending = repo.quiz.get_pending()
        assert pending["session_id"] == sid
        assert pending["title"] == "Pending"
        assert pending["lang"] == "en"
        assert len(pending["questions"]) == 2
        assert pending["questions"][0]["question"] == "Q1"

        result = repo.quiz.submit_answers(sid, [0, 1])
        assert result["session_id"] == sid
        assert result["correct_count"] == 2
        assert result["total_count"] == 2
        assert result["mc_total"] == 2
        assert result["has_free"] is False
        assert all(d["is_correct"] for d in result["details"])
        # 提出後は pending から消える
        assert repo.quiz.get_pending() is None

    def test_mixed_answers(self, repo):
        sid = self._make(repo)
        result = repo.quiz.submit_answers(sid, [0, 0])  # Q1 correct, Q2 wrong
        assert result["correct_count"] == 1

    def test_results_filter_and_limit(self, repo):
        for i in range(3):
            s = self._make(repo, title=f"Q{i}")
            repo.quiz.submit_answers(s, [0, 1])
        self._make(repo, lang="fr", title="French")  # pending, excluded
        en = repo.quiz.get_recent_results("en")
        assert len(en) == 3
        assert all(r["correct_count"] == 2 for r in en)
        assert repo.quiz.get_recent_results("fr") == []
        assert len(repo.quiz.get_recent_results("en", limit=2)) == 2

    def test_results_detail_structure(self, repo):
        sid = self._make(repo, title="Detail")
        repo.quiz.submit_answers(sid, [0, 0])
        res = repo.quiz.get_recent_results("en")[0]
        qs = res["questions"]
        assert qs[0]["question_type"] == "mc"
        assert qs[0]["correct_choice"] == "A"
        assert qs[0]["is_correct"] is True
        assert qs[1]["is_correct"] is False

    def test_get_by_slug_does_not_mix_sessions(self, repo):
        sid_a = repo.quiz.create_session(
            "en",
            "Alpha",
            [{"question": "QA", "choices": ["A", "B"], "correct_index": 0}],
            slug="slug-alpha",
        )
        sid_b = repo.quiz.create_session(
            "en",
            "Beta",
            [{"question": "QB", "choices": ["X", "Y"], "correct_index": 1}],
            slug="slug-beta",
        )
        got_a = repo.quiz.get_by_slug("slug-alpha")
        got_b = repo.quiz.get_by_slug("slug-beta")
        assert got_a["session_id"] == sid_a
        assert got_a["title"] == "Alpha"
        assert got_a["slug"] == "slug-alpha"
        assert got_a["questions"][0]["question"] == "QA"
        assert got_b["session_id"] == sid_b
        assert got_b["questions"][0]["question"] == "QB"
        assert got_a["questions"][0]["question"] != got_b["questions"][0]["question"]
        assert repo.quiz.get_by_slug("missing-slug") is None

    def test_quiz_reads_stay_inside_owner(self, repo):
        mine = repo.quiz.create_session(
            "en",
            "Mine",
            [{"question": "Q", "choices": ["A"], "correct_index": 0}],
            slug="slug-mine",
        )
        theirs = repo.quiz.create_session(
            "en",
            "Theirs",
            [{"question": "Q2", "choices": ["B"], "correct_index": 0}],
            slug="slug-theirs",
            owner="b@example.com",
        )
        assert repo.quiz.get_pending()["session_id"] == mine
        assert repo.quiz.get_pending(owner="b@example.com")["session_id"] == theirs
        assert repo.quiz.get_by_slug("slug-theirs") is None
        assert repo.quiz.get_by_slug("slug-theirs", owner="b@example.com")["title"] == "Theirs"
        assert repo.quiz.session_slug(theirs) is None
        assert repo.quiz.session_slug(theirs, owner="B@Example.com") == "slug-theirs"
        assert repo.quiz.submit_answers(theirs, [0])["total_count"] == 0
        assert repo.quiz.get_pending(owner="b@example.com")["session_id"] == theirs
        repo.quiz.submit_answers(theirs, [0], owner="b@example.com")
        assert repo.quiz.get_recent_results("en") == []
        assert repo.quiz.get_recent_results("en", owner="b@example.com")[0]["session_id"] == theirs
        assert {row["owner"] for row in repo.quiz.list_session_summaries()} == {
            "",
            "b@example.com",
        }

    def test_admin_list_omits_questions_and_key_hash(self, repo):
        sid = repo.quiz.create_session(
            "ja",
            "Secret title",
            [
                {
                    "question": "SECRET-QUESTION",
                    "choices": ["SECRET-A", "SECRET-B"],
                    "correct_index": 1,
                }
            ],
            slug="slug-admin",
        )
        repo.gate.add_temp_key(
            key_hash="SECRET-HASH",
            slug="slug-admin",
            session_id=sid,
            expires_at="2020-01-01 00:00:00",
            created_at="2020-01-01 00:00:00",
        )
        summaries = repo.quiz.list_session_summaries()
        assert summaries == [
            {
                "id": sid,
                "lang": "ja",
                "title": "Secret title",
                "slug": "slug-admin",
                "created_at": summaries[0]["created_at"],
                "owner": "",
            }
        ]
        assert isinstance(summaries[0]["id"], int)
        assert summaries[0]["created_at"]
        assert "SECRET-QUESTION" not in repr(summaries)
        assert "SECRET-A" not in repr(summaries)
        assert "questions" not in summaries[0]

        views = repo.gate.list_temp_key_views()
        assert views == [
            {
                "slug": "slug-admin",
                "expires_at": "2020-01-01 00:00:00",
                "revoked": False,
            }
        ]
        assert "SECRET-HASH" not in repr(views)
        assert "key_hash" not in views[0]

        repo.gate.revoke_keys_for_slug("slug-admin", "2026-06-01 00:00:00")
        revoked = repo.gate.list_temp_key_views()
        assert revoked[0]["revoked"] is True
        assert "revoked_at" not in revoked[0]
        assert "SECRET-HASH" not in repr(revoked)

    def test_create_assigns_slug_when_omitted(self, repo):
        sid = self._make(repo, title="Auto")
        pending = repo.quiz.get_pending()
        assert pending["session_id"] == sid
        assert pending["slug"]
        assert repo.quiz.get_by_slug(pending["slug"])["session_id"] == sid

    def test_backfill_missing_slug(self, repo):
        from dynamic_prompt.repo.firestore_repo.quiz import FirestoreQuizRepo

        if not isinstance(repo.quiz, FirestoreQuizRepo):
            assert repo.quiz.backfill_missing_slugs() == 0
            return
        from dynamic_prompt.repo.firestore_repo.support import _SESSIONS

        repo.quiz._client.collection(_SESSIONS).document("4242").set(
            {
                "id": 4242,
                "lang": "en",
                "title": "Legacy",
                "owner": "",
                "submitted_at": None,
                "scored_at": None,
            }
        )
        repo.quiz._client.collection(_SESSIONS).document("4243").set(
            {
                "id": 4243,
                "lang": "en",
                "title": "No owner field",
                "slug": "slug-no-owner",
                "submitted_at": None,
                "scored_at": None,
            }
        )
        assert repo.quiz.backfill_missing_slugs() == 1
        assert repo.quiz.backfill_missing_slugs() == 0
        slug = repo.quiz._client.collection(_SESSIONS).document("4242").get().to_dict()["slug"]
        got = repo.quiz.get_by_slug(slug)
        assert got["session_id"] == 4242
        assert got["title"] == "Legacy"
        assert repo.quiz.get_by_slug("slug-no-owner") is None
        assert repo.quiz.get_pending()["session_id"] != 4243


# ---------------------------------------------------------------------------
# Quiz (free-answer)
# ---------------------------------------------------------------------------


class TestQuizFree:
    def _make_free(self, repo, lang="en"):
        return repo.quiz.create_session(
            lang,
            "Free Quiz",
            [
                {
                    "question": "Describe your day",
                    "question_type": "free",
                    "model_answer": "A good answer",
                },
            ],
        )

    def test_submit_free_stays_unscored(self, repo):
        sid = self._make_free(repo)
        result = repo.quiz.submit_answers(sid, ["my answer"])
        assert result["has_free"] is True
        assert result["mc_total"] == 0
        assert result["details"][0]["is_correct"] is None
        assert result["details"][0]["user_answer_text"] == "my answer"

        unscored = repo.quiz.get_unscored("en")
        assert len(unscored) == 1
        assert unscored[0]["session_id"] == sid
        assert unscored[0]["questions"][0]["user_answer_text"] == "my answer"
        assert unscored[0]["questions"][0]["model_answer"] == "A good answer"

    def test_score_free(self, repo):
        sid = self._make_free(repo)
        repo.quiz.submit_answers(sid, ["my answer"])
        out = repo.quiz.score_free_answers(sid, [{"question_index": 0, "is_correct": True}])
        assert out["scored_count"] == 1
        assert out["correct_count"] == 1
        # 採点後は unscored から消える
        assert repo.quiz.get_unscored("en") == []
        res = repo.quiz.get_recent_results("en")[0]
        assert res["questions"][0]["is_correct"] is True


# ---------------------------------------------------------------------------
# Topic
# ---------------------------------------------------------------------------


class TestTopic:
    def test_save_and_list_recent_first(self, repo):
        id1 = repo.topic.save_topic("en", "first", "summary one")
        id2 = repo.topic.save_topic("en", "second", "")
        assert isinstance(id1, int) and id1 != id2
        topics = repo.topic.list_recent("en")
        assert [t["topic"] for t in topics] == ["second", "first"]
        assert topics[1]["summary"] == "summary one"

    def test_filter_by_language_and_limit(self, repo):
        repo.topic.save_topic("en", "english", "")
        repo.topic.save_topic("fr", "french", "")
        assert [t["topic"] for t in repo.topic.list_recent("en")] == ["english"]
        assert [t["topic"] for t in repo.topic.list_recent("fr")] == ["french"]
        for i in range(5):
            repo.topic.save_topic("de", f"t{i}", "")
        assert len(repo.topic.list_recent("de", limit=3)) == 3

    def test_empty(self, repo):
        assert repo.topic.list_recent("en") == []

    def test_topics_do_not_cross_owners(self, repo):
        repo.topic.save_topic("en", "mine", "")
        repo.topic.save_topic("en", "theirs", "", owner="b@example.com")
        assert [t["topic"] for t in repo.topic.list_recent("en")] == ["mine"]
        assert [t["topic"] for t in repo.topic.list_recent("en", owner="b@example.com")] == [
            "theirs"
        ]


# ---------------------------------------------------------------------------
# Quiz gate (credential, temporary keys, failure count)
# ---------------------------------------------------------------------------


class TestQuizAccess:
    def test_unset_set_and_revoke_advance_generation(self, repo):
        initial = repo.gate.get_credential()
        assert initial.generation == 0
        assert initial.password_hash is None
        assert initial.failure_count == 0

        active = repo.gate.set_password_hash("hash-1", "2026-01-01 00:00:00")
        assert active.generation == 1
        assert active.password_hash == "hash-1"
        assert active.updated_at == "2026-01-01 00:00:00"
        assert active.failure_count == 0

        updated = repo.gate.set_password_hash("hash-2", "2026-01-02 00:00:00")
        assert updated.generation == 2
        assert updated.password_hash == "hash-2"

        revoked = repo.gate.revoke_password("2026-01-03 00:00:00")
        assert revoked.generation == 3
        assert revoked.password_hash is None
        assert repo.gate.get_credential().generation == 3

    def test_failure_count_is_reread_with_lock(self, repo):
        repo.gate.set_password_hash("hash-1", "2026-01-01 00:00:00")

        def lock_for(count: int) -> str | None:
            if count >= 2:
                return "2026-01-01 00:05:00"
            return None

        first = repo.gate.record_failure(lock_for)
        assert first.failure_count == 1
        assert first.locked_until is None
        assert first.password_hash == "hash-1"
        assert first.generation == 1

        second = repo.gate.record_failure(lock_for)
        assert second.failure_count == 2
        assert second.locked_until == "2026-01-01 00:05:00"
        # 次の読みは別接続（SQLite）または別 get（Firestore）で同じ値を見る。
        reread = repo.gate.get_credential()
        assert reread.failure_count == 2
        assert reread.locked_until == "2026-01-01 00:05:00"

        cleared = repo.gate.clear_failures()
        assert cleared.failure_count == 0
        assert cleared.locked_until is None
        assert cleared.generation == 1
        assert cleared.password_hash == "hash-1"

    def test_credentials_are_per_owner(self, repo):
        repo.gate.set_password_hash("hash-a", "2026-01-01 00:00:00", owner="A@Example.com")
        repo.gate.set_password_hash("hash-a2", "2026-01-02 00:00:00", owner="a@example.com")
        repo.gate.set_password_hash("hash-b", "2026-01-01 00:00:00", owner="b@example.com")
        repo.gate.record_failure(lambda count: None, owner="b@example.com")

        alice = repo.gate.get_credential("a@example.com")
        assert alice.owner == "a@example.com"
        assert alice.generation == 2
        assert alice.password_hash == "hash-a2"
        assert alice.failure_count == 0
        bob = repo.gate.get_credential("b@example.com")
        assert bob.generation == 1
        assert bob.failure_count == 1
        empty = repo.gate.get_credential()
        assert empty.owner == ""
        assert empty.generation == 0
        assert empty.password_hash is None

        repo.gate.revoke_password("2026-01-03 00:00:00", owner="b@example.com")
        assert repo.gate.get_credential("a@example.com").password_hash == "hash-a2"
        listed = [(cred.owner, cred.generation) for cred in repo.gate.list_credentials()]
        assert listed == [("a@example.com", 2), ("b@example.com", 2)]

    def test_slug_owner_ignores_the_caller(self, repo):
        repo.quiz.create_session(
            "en",
            "T",
            [{"question": "Q", "choices": ["A", "B"], "correct_index": 0}],
            slug="slug-owned",
            owner="A@Example.com",
        )
        repo.quiz.create_session(
            "en",
            "T",
            [{"question": "Q", "choices": ["A", "B"], "correct_index": 0}],
            slug="slug-local",
        )
        assert repo.quiz.slug_owner("slug-owned") == "a@example.com"
        assert repo.quiz.slug_owner("slug-local") == ""
        assert repo.quiz.slug_owner("missing") is None
        assert repo.quiz.slug_owner("") is None

    def test_temp_key_stores_hash_and_revoke_stops_slug(self, repo):
        kept = repo.gate.add_temp_key(
            key_hash="hash-kept",
            slug="slug-a",
            session_id=1,
            expires_at="2026-02-01 00:00:00",
            created_at="2026-01-01 00:00:00",
        )
        repo.gate.add_temp_key(
            key_hash="hash-other",
            slug="slug-b",
            session_id=2,
            expires_at="2026-02-01 00:00:00",
            created_at="2026-01-01 00:00:00",
        )
        assert kept.id != 0
        assert kept.revoked_at is None
        hashes = {key.key_hash for key in repo.gate.keys_for_slug("slug-a")}
        assert hashes == {"hash-kept"}

        stopped = repo.gate.revoke_keys_for_slug("slug-a", "2026-01-01 01:00:00")
        assert stopped == 1
        revoked = repo.gate.keys_for_slug("slug-a")[0]
        assert revoked.revoked_at == "2026-01-01 01:00:00"
        assert repo.gate.revoke_keys_for_slug("slug-a", "2026-01-01 02:00:00") == 0
        other = repo.gate.keys_for_slug("slug-b")[0]
        assert other.revoked_at is None


# ---------------------------------------------------------------------------
# Quiz exact behavior (SQLite and an in-memory Firestore stand-in)
# ---------------------------------------------------------------------------


class _QuizSnapshot:
    def __init__(self, client, path):
        self.reference = _QuizDocument(client, path)
        self.exists = path in client.docs
        self._data = client.docs.get(path)

    def to_dict(self):
        return None if self._data is None else dict(self._data)


class _QuizDocument:
    def __init__(self, client, path):
        self._client = client
        self.path = path

    def get(self):
        return _QuizSnapshot(self._client, self.path)

    def collection(self, name):
        return _QuizQuery(self._client, (*self.path, name))


class _QuizQuery:
    def __init__(self, client, path, filters=(), order=None, count=None):
        self._client = client
        self._path = path
        self._filters = filters
        self._order = order
        self._count = count

    def document(self, doc_id):
        return _QuizDocument(self._client, (*self._path, doc_id))

    def where(self, *, filter):
        filters = (*self._filters, (filter.field_path, filter.value))
        return _QuizQuery(self._client, self._path, filters, self._order, self._count)

    def order_by(self, field):
        return _QuizQuery(self._client, self._path, self._filters, field, self._count)

    def limit(self, count):
        return _QuizQuery(self._client, self._path, self._filters, self._order, count)

    def stream(self):
        paths = [
            path
            for path, data in self._client.docs.items()
            if path[:-1] == self._path
            and all(field in data and data[field] == value for field, value in self._filters)
        ]
        if self._order:
            paths.sort(key=lambda path: self._client.docs[path][self._order])
        return iter([_QuizSnapshot(self._client, path) for path in paths[: self._count]])


class _QuizBatch:
    def __init__(self, client):
        self._client = client
        self._updates = []

    def update(self, reference, data):
        self._updates.append((reference.path, dict(data)))

    def commit(self):
        for path, data in self._updates:
            self._client.docs[path].update(data)


class _QuizFirestore:
    def __init__(self):
        self.docs = {}

    def collection(self, name):
        return _QuizQuery(self, (name,))

    def batch(self):
        return _QuizBatch(self)


class _SqliteQuizHarness:
    backend = "sqlite"

    def __init__(self):
        from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

        self.quiz = init_repo("sqlite").quiz
        self._connect = conn_mod._connect_db
        with self._connect() as db:
            db.execute("DELETE FROM quiz_questions")
            db.execute("DELETE FROM quiz_sessions")

    def seed(self, title, questions, lang="en", owner="", slug=None):
        return self.quiz.create_session(lang, title, questions, slug=slug, owner=owner)

    def time(self, day):
        return f"2026-01-0{day} 00:00:00"

    def set_session(self, sid, **fields):
        with self._connect() as db:
            for name, value in fields.items():
                db.execute(f"UPDATE quiz_sessions SET {name} = ? WHERE id = ?", (value, sid))

    def set_question(self, sid, index, **fields):
        with self._connect() as db:
            for name, value in fields.items():
                db.execute(
                    f"UPDATE quiz_questions SET {name} = ? "
                    "WHERE session_id = ? AND question_index = ?",
                    (value, sid, index),
                )

    def session(self, sid):
        with self._connect() as db:
            return dict(db.execute("SELECT * FROM quiz_sessions WHERE id = ?", (sid,)).fetchone())

    def answers(self, sid):
        with self._connect() as db:
            rows = db.execute(
                "SELECT user_answer, is_correct, user_answer_text FROM quiz_questions "
                "WHERE session_id = ? ORDER BY question_index",
                (sid,),
            ).fetchall()
        return [(r["user_answer"], r["is_correct"], r["user_answer_text"]) for r in rows]


class _FirestoreQuizHarness:
    backend = "firestore"

    def __init__(self):
        from dynamic_prompt.repo.firestore_repo.quiz import FirestoreQuizRepo
        from dynamic_prompt.repo.firestore_repo.support import _QUESTIONS, _SESSIONS

        self._sessions = _SESSIONS
        self._questions = _QUESTIONS
        self.client = _QuizFirestore()
        self.quiz = FirestoreQuizRepo(self.client)
        self._last_id = 0

    def seed(self, title, questions, lang="en", owner="", slug=None):
        self._last_id += 1
        sid = self._last_id
        path = (self._sessions, str(sid))
        self.client.docs[path] = {
            "id": sid,
            "lang": lang,
            "title": title,
            "slug": slug or f"slug-{sid}",
            "owner": owner,
            "created_at": None,
            "submitted_at": None,
            "scored_at": None,
        }
        # 逆順に入れて、question_index で並べ直されることを確かめる。
        for i, q in reversed(list(enumerate(questions))):
            self.client.docs[(*path, self._questions, str(i))] = {
                "question_index": i,
                "question_text": q["question"],
                "question_type": q.get("question_type", "mc"),
                "choices": list(q.get("choices", [])),
                "correct_index": q.get("correct_index", 0),
                "model_answer": q.get("model_answer"),
                "user_answer": None,
                "is_correct": None,
                "user_answer_text": None,
            }
        return sid

    def time(self, day):
        from datetime import datetime, timedelta, timezone

        return datetime(2026, 1, day, 9, tzinfo=timezone(timedelta(hours=9)))

    def set_session(self, sid, **fields):
        self.client.docs[(self._sessions, str(sid))].update(fields)

    def set_question(self, sid, index, **fields):
        self.client.docs[(self._sessions, str(sid), self._questions, str(index))].update(fields)

    def session(self, sid):
        return dict(self.client.docs[(self._sessions, str(sid))])

    def answers(self, sid):
        prefix = (self._sessions, str(sid), self._questions)
        rows = sorted(
            (d for p, d in self.client.docs.items() if p[:-1] == prefix),
            key=lambda d: d["question_index"],
        )
        return [(d["user_answer"], d["is_correct"], d["user_answer_text"]) for d in rows]


@pytest.fixture(params=[_SqliteQuizHarness, _FirestoreQuizHarness], ids=["sqlite", "fake_fs"])
def quiz_h(request):
    return request.param()


def _mc(text, correct=0):
    return {"question": text, "choices": ["A", "B"], "correct_index": correct}


def _free(text, model="model"):
    return {"question": text, "question_type": "free", "model_answer": model}


class TestQuizExact:
    def test_submit_full_result_and_stored_values(self, quiz_h):
        sid = quiz_h.seed("T", [_mc("Q1", 1), _free("Q2"), _mc("Q3", 0)])
        result = quiz_h.quiz.submit_answers(sid, ["1", 42, 1.9, "extra"])
        # repr でキー順と bool / int の区別まで固定する。
        assert repr(result) == repr(
            {
                "session_id": sid,
                "correct_count": 1,
                "total_count": 3,
                "mc_total": 2,
                "has_free": True,
                "details": [
                    {
                        "question_index": 0,
                        "question_text": "Q1",
                        "question_type": "mc",
                        "choices": ["A", "B"],
                        "correct_index": 1,
                        "user_answer": 1,
                        "is_correct": True,
                    },
                    {
                        "question_index": 1,
                        "question_text": "Q2",
                        "question_type": "free",
                        "user_answer_text": "42",
                        "model_answer": "model",
                        "is_correct": None,
                    },
                    {
                        "question_index": 2,
                        "question_text": "Q3",
                        "question_type": "mc",
                        "choices": ["A", "B"],
                        "correct_index": 0,
                        "user_answer": 1,
                        "is_correct": False,
                    },
                ],
            }
        )
        true, false = (1, 0) if quiz_h.backend == "sqlite" else (True, False)
        assert repr(quiz_h.answers(sid)) == repr(
            [(1, true, None), (None, None, "42"), (1, false, None)]
        )
        submitted_at = quiz_h.session(sid)["submitted_at"]
        if quiz_h.backend == "sqlite":
            assert isinstance(submitted_at, str)
        else:
            from google.cloud import firestore

            assert submitted_at is firestore.SERVER_TIMESTAMP

    def test_submit_short_answers_leaves_rest(self, quiz_h):
        sid = quiz_h.seed("T", [_mc("Q1"), _free("Q2")])
        result = quiz_h.quiz.submit_answers(sid, [0])
        assert result["total_count"] == 2
        assert result["correct_count"] == 1
        assert result["mc_total"] == 1
        assert result["has_free"] is False
        assert [d["question_text"] for d in result["details"]] == ["Q1"]
        assert quiz_h.answers(sid)[1] == (None, None, None)

    @pytest.mark.parametrize("qtype", ["", "essay"])
    def test_unknown_question_type_is_mc(self, quiz_h, qtype):
        sid = quiz_h.seed("T", [_mc("Q1")], slug="s-type")
        quiz_h.set_question(sid, 0, question_type=qtype)
        question = {
            "question": "Q1",
            "question_type": "mc",
            "choices": ["A", "B"],
            "correct_index": 0,
        }
        assert quiz_h.quiz.get_pending()["questions"] == [question]
        assert quiz_h.quiz.get_by_slug("s-type")["questions"] == [question]
        result = quiz_h.quiz.submit_answers(sid, [0])
        assert result["details"][0]["question_type"] == "mc"
        assert result["mc_total"] == 1
        assert quiz_h.quiz.get_recent_results("en")[0]["questions"][0]["question_type"] == "mc"
        assert quiz_h.quiz.get_unscored("en") == []

    @pytest.mark.parametrize("bad,error", [("x", ValueError), (None, TypeError)])
    def test_bad_mc_answer_commits_nothing(self, quiz_h, bad, error):
        sid = quiz_h.seed("T", [_free("Q1"), _mc("Q2"), _mc("Q3")])
        with pytest.raises(error):
            quiz_h.quiz.submit_answers(sid, ["text", 0, bad])
        assert quiz_h.answers(sid) == [(None, None, None)] * 3
        assert quiz_h.session(sid)["submitted_at"] is None

    def test_submit_by_other_owner_or_missing_writes_nothing(self, quiz_h):
        sid = quiz_h.seed("T", [_mc("Q1")], owner="a@example.com")
        for session_id, owner in ((sid, ""), (sid, "b@example.com"), (999, "a@example.com")):
            assert repr(quiz_h.quiz.submit_answers(session_id, [0], owner=owner)) == repr(
                {
                    "session_id": session_id,
                    "correct_count": 0,
                    "total_count": 0,
                    "mc_total": 0,
                    "has_free": False,
                    "details": [],
                }
            )
        assert quiz_h.answers(sid) == [(None, None, None)]
        assert quiz_h.session(sid)["submitted_at"] is None
        result = quiz_h.quiz.submit_answers(sid, [0], owner=" A@Example.com ")
        assert result["correct_count"] == 1

    def test_pending_and_slug_payload(self, quiz_h):
        old = quiz_h.seed("Old", [_mc("Q0")], slug="s-old")
        new = quiz_h.seed("New", [_mc("Q1", 1), _free("Q2")], slug="s-new", owner="a@example.com")
        quiz_h.set_session(old, owner="a@example.com", created_at=quiz_h.time(1))
        quiz_h.set_session(new, created_at=quiz_h.time(2))
        expected = {
            "session_id": new,
            "lang": "en",
            "title": "New",
            "slug": "s-new",
            "questions": [
                {
                    "question": "Q1",
                    "question_type": "mc",
                    "choices": ["A", "B"],
                    "correct_index": 1,
                },
                {"question": "Q2", "question_type": "free"},
            ],
        }
        assert repr(quiz_h.quiz.get_pending(" A@Example.com ")) == repr(expected)
        assert repr(quiz_h.quiz.get_by_slug("s-new", " A@Example.com ")) == repr(expected)
        assert quiz_h.quiz.get_by_slug("s-new") is None
        assert quiz_h.quiz.get_by_slug("", "a@example.com") is None
        assert quiz_h.quiz.get_by_slug("missing", "a@example.com") is None
        assert quiz_h.quiz.get_pending("b@example.com") is None
        quiz_h.set_session(new, slug=None)
        assert quiz_h.quiz.get_pending("a@example.com")["slug"] == ""

    def test_pending_treats_missing_created_at_as_oldest(self):
        h = _FirestoreQuizHarness()
        dated = h.seed("Dated", [_mc("Q")])
        h.set_session(dated, created_at=h.time(1))
        h.seed("Undated", [_mc("Q")])
        assert h.quiz.get_pending()["session_id"] == dated

    def test_recent_results_exact(self, quiz_h):
        sid = quiz_h.seed("T", [_mc("Q1", 1), _mc("Q2"), _free("Q3"), _free("Q4", None)])
        quiz_h.set_session(sid, submitted_at=quiz_h.time(2), scored_at=quiz_h.time(3))
        quiz_h.set_question(sid, 0, user_answer=0, is_correct=False)
        quiz_h.set_question(sid, 2, user_answer_text="mine", is_correct=True)
        assert repr(quiz_h.quiz.get_recent_results("en")) == repr(
            [
                {
                    "session_id": sid,
                    "title": "T",
                    "submitted_at": "2026-01-02 00:00:00",
                    "scored_at": "2026-01-03 00:00:00",
                    "correct_count": 1,
                    "total_count": 4,
                    "questions": [
                        {
                            "index": 0,
                            "question_text": "Q1",
                            "question_type": "mc",
                            "correct_choice": "B",
                            "user_choice": "A",
                            "is_correct": False,
                        },
                        {
                            "index": 1,
                            "question_text": "Q2",
                            "question_type": "mc",
                            "correct_choice": "A",
                            "user_choice": "(未回答)",
                            "is_correct": False,
                        },
                        {
                            "index": 2,
                            "question_text": "Q3",
                            "question_type": "free",
                            "model_answer": "model",
                            "user_answer_text": "mine",
                            "is_correct": True,
                        },
                        {
                            "index": 3,
                            "question_text": "Q4",
                            "question_type": "free",
                            "model_answer": "",
                            "user_answer_text": "",
                            "is_correct": None,
                        },
                    ],
                }
            ]
        )
        quiz_h.set_question(sid, 2, is_correct=False)
        quiz_h.set_session(sid, scored_at=None)
        result = quiz_h.quiz.get_recent_results("en")[0]
        assert result["scored_at"] is None
        assert result["questions"][2]["is_correct"] is False

    def test_recent_results_order_limit_and_filters(self, quiz_h):
        sids = [quiz_h.seed(f"T{i}", [_mc("Q")]) for i in range(7)]
        for sid, day in zip(sids, [3, 7, 1, 6, 2, 5, 4], strict=True):
            quiz_h.set_session(sid, submitted_at=quiz_h.time(day))
        quiz_h.seed("pending", [_mc("Q")])
        other = quiz_h.seed("other", [_mc("Q")], owner="b@example.com")
        french = quiz_h.seed("fr", [_mc("Q")], lang="fr")
        for sid in (other, french):
            quiz_h.set_session(sid, submitted_at=quiz_h.time(9))

        def titles(**kwargs):
            return [r["title"] for r in quiz_h.quiz.get_recent_results("en", **kwargs)]

        assert titles() == ["T1", "T3", "T5", "T6", "T0"]
        assert titles(limit=1) == ["T1"]
        assert titles(limit=0) == []
        assert titles(owner=" B@Example.com ") == ["other"]

    def test_unscored_exact(self, quiz_h):
        sid = quiz_h.seed("T", [_mc("Q1"), _free("Q2", None), _free("Q3"), _free("Q4")])
        quiz_h.set_session(sid, submitted_at=quiz_h.time(2))
        quiz_h.set_question(sid, 1, user_answer_text="")
        quiz_h.set_question(sid, 2, user_answer_text="x", is_correct=False)
        expected = [
            {
                "question_index": 1,
                "question_text": "Q2",
                "model_answer": "",
                "user_answer_text": "",
                "is_correct": None,
            },
            {
                "question_index": 2,
                "question_text": "Q3",
                "model_answer": "model",
                "user_answer_text": "x",
                "is_correct": False,
            },
        ]
        # 未回答の free は SQLite では含まれ、Firestore では除かれる。
        if quiz_h.backend == "sqlite":
            expected.append(
                {
                    "question_index": 3,
                    "question_text": "Q4",
                    "model_answer": "model",
                    "user_answer_text": "",
                    "is_correct": None,
                }
            )
        assert repr(quiz_h.quiz.get_unscored("en")) == repr(
            [
                {
                    "session_id": sid,
                    "title": "T",
                    "submitted_at": "2026-01-02 00:00:00",
                    "questions": expected,
                }
            ]
        )

    def test_unscored_order_limit_and_filters(self, quiz_h):
        def make(title, day, answered=True, **kwargs):
            sid = quiz_h.seed(title, [_free("Q")], **kwargs)
            quiz_h.set_session(sid, submitted_at=quiz_h.time(day) if day else None)
            if answered:
                quiz_h.set_question(sid, 0, user_answer_text="a")
            return sid

        for day in (2, 7, 3, 6, 4, 5):
            make(f"T{day}", day)
        make("unanswered", 9, answered=False)
        make("pending", None)
        scored = make("scored", 9)
        quiz_h.set_session(scored, scored_at=quiz_h.time(9))
        make("other", 9, owner="b@example.com")
        make("fr", 9, lang="fr")

        def titles(**kwargs):
            return [r["title"] for r in quiz_h.quiz.get_unscored("en", **kwargs)]

        assert titles() == ["T7", "T6", "T5", "T4", "T3"]
        assert titles(limit=1) == ["T7"]
        assert titles(limit=6) == ["T7", "T6", "T5", "T4", "T3", "T2"]
        assert titles(owner=" B@Example.com ") == ["other"]


# ---------------------------------------------------------------------------
# Quiz creation stored values (SQLite and an in-memory Firestore stand-in)
# ---------------------------------------------------------------------------


class _CreateDocument(_QuizDocument):
    def get(self, transaction=None):
        return super().get()


class _CreateCollection(_QuizQuery):
    def document(self, doc_id):
        return _CreateDocument(self._client, (*self._path, doc_id))


class _CreateTransaction:
    def set(self, reference, data):
        reference._client.docs[reference.path] = dict(data)


class _CreateBatch:
    def __init__(self, client):
        self._client = client
        self._sets = []

    def set(self, reference, data):
        self._sets.append((reference.path, dict(data)))

    def commit(self):
        for path, data in self._sets:
            self._client.docs[path] = data


class _CreateFirestore(_QuizFirestore):
    def collection(self, name):
        return _CreateCollection(self, (name,))

    def transaction(self):
        return _CreateTransaction()

    def batch(self):
        return _CreateBatch(self)


@pytest.fixture
def fake_create_fs(monkeypatch):
    from google.cloud import firestore

    from dynamic_prompt.repo.firestore_repo.quiz import FirestoreQuizRepo

    # 代役のトランザクションは、デコレータ無しでそのまま呼ぶ。
    monkeypatch.setattr(firestore, "transactional", lambda func: func)
    client = _CreateFirestore()
    return FirestoreQuizRepo(client), client


# question_type が "free" と一致しないものはすべて mc。
_NOT_FREE = [{}, *({"question_type": v} for v in (None, "", "essay", "FREE", "mc"))]


def _creation_questions():
    free = [
        {"question": "F0", "question_type": "free", "model_answer": "模範"},
        {"question": "F1", "question_type": "free"},
        {
            "question": "F2",
            "question_type": "free",
            "model_answer": None,
            "choices": ["ignored"],
            "correct_index": 3,
        },
    ]
    mc = [
        {
            "question": f"M{i}",
            "choices": ("あ", "B"),
            "correct_index": 1,
            "model_answer": "ignored",
            **extra,
        }
        for i, extra in enumerate(_NOT_FREE)
    ]
    return free + mc


_BAD_QUESTIONS = [
    ({}, "question"),
    ({"question_type": "free"}, "question"),
    ({"question": "Q"}, "choices"),
    ({"question": "Q", "correct_index": 0}, "choices"),
    ({"question": "Q", "choices": ["A"]}, "correct_index"),
]


class TestFirestoreCreateSession:
    def test_stored_documents(self, fake_create_fs):
        from google.cloud import firestore

        quiz, client = fake_create_fs
        questions = _creation_questions()
        sid = quiz.create_session("ja", "題", questions, slug="s-1", owner=" A@Example.com ")
        assert repr(sid) == "1"
        assert client.docs.pop(("counters", "quiz_sessions")) == {"value": 1}
        session = client.docs.pop(("quiz_sessions", "1"))
        assert session.pop("created_at") is firestore.SERVER_TIMESTAMP
        assert session == {
            "id": 1,
            "lang": "ja",
            "title": "題",
            "slug": "s-1",
            "owner": "a@example.com",
            "submitted_at": None,
            "scored_at": None,
        }
        unanswered = {"user_answer": None, "is_correct": None, "user_answer_text": None}
        expected = {}
        for i, model_answer in enumerate(["模範", "", None]):
            expected[("quiz_sessions", "1", "questions", str(i))] = {
                "question_index": i,
                "question_text": f"F{i}",
                "question_type": "free",
                "model_answer": model_answer,
                "choices": [],
                "correct_index": 0,
                **unanswered,
            }
        for n in range(len(_NOT_FREE)):
            i = 3 + n
            expected[("quiz_sessions", "1", "questions", str(i))] = {
                "question_index": i,
                "question_text": f"M{n}",
                "question_type": "mc",
                "model_answer": None,
                "choices": ["あ", "B"],
                "correct_index": 1,
                **unanswered,
            }
        assert client.docs == expected

    def test_choices_are_copied(self, fake_create_fs):
        quiz, client = fake_create_fs
        choices = ["A", "B"]
        quiz.create_session("en", "T", [{"question": "Q", "choices": choices, "correct_index": 0}])
        choices.append("C")
        assert client.docs[("quiz_sessions", "1", "questions", "0")]["choices"] == ["A", "B"]

    def test_defaults_and_sequential_ids(self, fake_create_fs):
        quiz, client = fake_create_fs
        assert quiz.create_session("en", "T", []) == 1
        assert quiz.create_session("en", "T", [], slug="") == 2
        first = client.docs[("quiz_sessions", "1")]
        second = client.docs[("quiz_sessions", "2")]
        assert first["owner"] == ""
        assert isinstance(first["slug"], str) and first["slug"]
        assert isinstance(second["slug"], str) and second["slug"]
        assert first["slug"] != second["slug"]

    @pytest.mark.parametrize("bad,missing", _BAD_QUESTIONS)
    def test_missing_key_consumes_id_and_writes_nothing(self, fake_create_fs, bad, missing):
        quiz, client = fake_create_fs
        with pytest.raises(KeyError) as error:
            quiz.create_session("en", "T", [_mc("ok"), bad])
        assert error.value.args == (missing,)
        assert client.docs == {("counters", "quiz_sessions"): {"value": 1}}


def _sqlite_quiz_rows(table):
    from dynamic_prompt.repo.sqlite_repo import connection as conn_mod

    order = "session_id, question_index" if table == "quiz_questions" else "id"
    with conn_mod._connect_db() as db:
        return [dict(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY {order}")]


class TestSqliteCreateSession:
    def test_stored_rows(self):
        quiz = _SqliteQuizHarness().quiz
        sid = quiz.create_session(
            "ja", "題", _creation_questions(), slug="s-1", owner=" A@Example.com "
        )
        assert isinstance(sid, int)
        (session,) = _sqlite_quiz_rows("quiz_sessions")
        assert (
            session["id"],
            session["lang"],
            session["title"],
            session["slug"],
            session["owner"],
        ) == (sid, "ja", "題", "s-1", "a@example.com")
        columns = (
            "session_id",
            "question_index",
            "question_text",
            "question_type",
            "model_answer",
            "choices",
            "correct_index",
            "user_answer",
            "is_correct",
            "user_answer_text",
        )
        rows = [tuple(r[c] for c in columns) for r in _sqlite_quiz_rows("quiz_questions")]
        unanswered = (None, None, None)
        free = [
            (sid, i, f"F{i}", "free", model_answer, "[]", 0, *unanswered)
            for i, model_answer in enumerate(["模範", "", None])
        ]
        mc = [
            (sid, 3 + n, f"M{n}", "mc", None, '["あ", "B"]', 1, *unanswered)
            for n in range(len(_NOT_FREE))
        ]
        assert rows == free + mc

    def test_omitted_slug_and_owner(self):
        quiz = _SqliteQuizHarness().quiz
        first = quiz.create_session("en", "T", [])
        second = quiz.create_session("en", "T", [], slug="")
        assert second > first
        rows = _sqlite_quiz_rows("quiz_sessions")
        assert [r["owner"] for r in rows] == ["", ""]
        assert rows[0]["slug"] and rows[1]["slug"]
        assert rows[0]["slug"] != rows[1]["slug"]

    @pytest.mark.parametrize("bad,missing", _BAD_QUESTIONS)
    def test_missing_key_rolls_back(self, bad, missing):
        quiz = _SqliteQuizHarness().quiz
        with pytest.raises(KeyError) as error:
            quiz.create_session("en", "T", [_mc("ok"), bad])
        assert error.value.args == (missing,)
        assert _sqlite_quiz_rows("quiz_sessions") == []
        assert _sqlite_quiz_rows("quiz_questions") == []
