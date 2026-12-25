"""SQLite -> Firestore 移行の書き込み内容と順序。

Firestore は呼び出しを記録する偽クライアントに差し替える（エミュレータもネットワークも使わない）。
"""

import sqlite3
from datetime import datetime, timezone

import pytest
from google.cloud import firestore

from dynamic_prompt import migrate_to_firestore as migration


class _Ref:
    def __init__(self, client, path):
        self._client = client
        self.path = path

    def collection(self, name):
        return _Collection(self._client, f"{self.path}/{name}")

    def set(self, payload, **kwargs):
        self._client.log.append(("set", self.path, payload, kwargs))


class _Collection:
    def __init__(self, client, path):
        self._client = client
        self._path = path

    def document(self, doc_id):
        return _Ref(self._client, f"{self._path}/{doc_id}")


class _Batch:
    def __init__(self, client):
        self._client = client
        self._sets = []

    def set(self, ref, payload, **kwargs):
        self._sets.append((ref.path, payload, kwargs))

    def commit(self):
        self._client.log.append(("commit", self._sets))


class _Client:
    """batch と直接の set だけを持つ。transaction などを使うと AttributeError。"""

    project = "fake-project"

    def __init__(self):
        self.log = []

    def collection(self, name):
        return _Collection(self, name)

    def batch(self):
        return _Batch(self)


class _Count:
    def __init__(self, value):
        self.value = value

    def count(self):
        return self

    def get(self):
        return [[self]]


class _CountingCollection(_Collection):
    def count(self):
        written = [
            path
            for entry in self._client.log
            if entry[0] == "commit"
            for path, _, _ in entry[1]
            if path.rsplit("/", 1)[0] == self._path
        ]
        return _Count(len(written))


class _CountingClient(_Client):
    """``migrate`` の件数突き合わせにも答える。"""

    def collection(self, name):
        return _CountingCollection(self, name)

    def collection_group(self, name):
        count = sum(
            1
            for entry in self.log
            if entry[0] == "commit"
            for path, _, _ in entry[1]
            if path.split("/")[-2] == name
        )
        return _Count(count)


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def _data(words=(), sessions=(), questions=(), topics=()):
    return {
        "words": list(words),
        "sessions": list(sessions),
        "questions": list(questions),
        "topics": list(topics),
    }


def _word(word):
    return {"lang": "en", "word": word}


def _session(session_id):
    return {"id": session_id, "lang": "en", "title": f"s{session_id}"}


def _question(session_id, index):
    return {"session_id": session_id, "question_index": index, "question_text": f"q{index}"}


def _topic(topic_id):
    return {"id": topic_id, "lang": "en", "topic": f"t{topic_id}"}


def _counter(name, value):
    return ("set", f"counters/{name}", {"value": value}, {})


def _commits(client):
    return [[path for path, _, _ in entry[1]] for entry in client.log if entry[0] == "commit"]


def _make_source(path):
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE unknown_words (
            lang TEXT, word TEXT, context TEXT, status TEXT,
            reviewed_at TEXT, created_at TEXT, owner TEXT
        );
        CREATE TABLE quiz_sessions (
            id INTEGER, lang TEXT, title TEXT, created_at TEXT,
            submitted_at TEXT, scored_at TEXT, owner TEXT
        );
        CREATE TABLE quiz_questions (
            session_id INTEGER, question_index INTEGER, question_text TEXT,
            question_type TEXT, choices TEXT, correct_index INTEGER,
            user_answer INTEGER, is_correct INTEGER, model_answer TEXT,
            user_answer_text TEXT
        );
        CREATE TABLE story_topics (
            id INTEGER, lang TEXT, topic TEXT, summary TEXT, created_at TEXT, owner TEXT
        );
        INSERT INTO unknown_words VALUES
            ('en', 'a/b__c', 'ctx', 'wrong', '2026-01-02 03:04:05',
             '2026-01-01 00:00:00', 'row@example.com');
        INSERT INTO quiz_sessions VALUES
            (7, 'en', 'first', '2026-02-01 10:00:00', '', NULL, 'row@example.com'),
            (3, 'fr', 'second', NULL, NULL, NULL, 'row@example.com');
        INSERT INTO quiz_questions VALUES
            (7, 0, 'pick', 'mc', '["x", "y"]', 1, 0, 0, NULL, NULL),
            (3, 0, 'write', 'free', NULL, NULL, NULL, NULL, 'model', 'mine'),
            (7, 1, 'broken', NULL, 'not json', NULL, 1, 1, NULL, NULL),
            (99, 0, 'orphan', 'mc', '[]', 0, NULL, NULL, NULL, NULL);
        INSERT INTO story_topics VALUES
            (5, 'en', 'sea', NULL, '2026-03-01 12:00:00', 'row@example.com'),
            (2, 'fr', 'sky', 'blue', NULL, 'row@example.com');
        """
    )
    db.commit()
    db.close()


def test_migrate_writes_documents_in_order(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    _make_source(source)
    client = _CountingClient()
    monkeypatch.setattr(firestore, "Client", lambda project=None: client)

    # 親の無い設問は書かれないので、件数不一致で 1
    assert migration.migrate(str(source), "p", False, " Me@Example.COM ") == 1

    owner = "me@example.com"
    words = [
        (
            "unknown_words/v2__me@example.com__en__a%2Fb%5F%5Fc",
            {
                "lang": "en",
                "word": "a/b__c",
                "context": "ctx",
                "status": "wrong",
                "reviewed_at": _utc(2026, 1, 2, 3, 4, 5),
                "created_at": _utc(2026, 1, 1),
                "owner": owner,
            },
            {},
        )
    ]
    quizzes = [
        (
            "quiz_sessions/7",
            {
                "id": 7,
                "lang": "en",
                "title": "first",
                "created_at": _utc(2026, 2, 1, 10),
                "submitted_at": None,
                "scored_at": None,
                "owner": owner,
            },
            {},
        ),
        (
            "quiz_sessions/7/questions/0",
            {
                "question_index": 0,
                "question_text": "pick",
                "question_type": "mc",
                "choices": ["x", "y"],
                "correct_index": 1,
                "user_answer": 0,
                "is_correct": False,
                "model_answer": None,
                "user_answer_text": None,
            },
            {},
        ),
        (
            "quiz_sessions/7/questions/1",
            {
                "question_index": 1,
                "question_text": "broken",
                "question_type": "mc",
                "choices": [],
                "correct_index": 0,
                "user_answer": 1,
                "is_correct": True,
                "model_answer": None,
                "user_answer_text": None,
            },
            {},
        ),
        (
            "quiz_sessions/3",
            {
                "id": 3,
                "lang": "fr",
                "title": "second",
                "created_at": None,
                "submitted_at": None,
                "scored_at": None,
                "owner": owner,
            },
            {},
        ),
        (
            "quiz_sessions/3/questions/0",
            {
                "question_index": 0,
                "question_text": "write",
                "question_type": "free",
                "choices": [],
                "correct_index": 0,
                "user_answer": None,
                "is_correct": None,
                "model_answer": "model",
                "user_answer_text": "mine",
            },
            {},
        ),
    ]
    topics = [
        (
            "story_topics/5",
            {
                "id": 5,
                "lang": "en",
                "topic": "sea",
                "summary": "",
                "created_at": _utc(2026, 3, 1, 12),
                "owner": owner,
            },
            {},
        ),
        (
            "story_topics/2",
            {
                "id": 2,
                "lang": "fr",
                "topic": "sky",
                "summary": "blue",
                "created_at": None,
                "owner": owner,
            },
            {},
        ),
    ]
    assert client.log == [
        ("commit", words),
        ("commit", quizzes),
        ("commit", topics),
        _counter("quiz_sessions", 7),
        _counter("story_topics", 5),
    ]


def test_migrate_dry_run_does_not_create_client(tmp_path, monkeypatch):
    source = tmp_path / "source.db"
    _make_source(source)

    def _fail(*args, **kwargs):
        raise AssertionError("dry-run で Firestore に接続した")

    monkeypatch.setattr(firestore, "Client", _fail)

    assert migration.migrate(str(source), "p", True) == 0


def test_empty_data_writes_only_zero_counters():
    client = _Client()

    assert migration._write_firestore(client, _data(), "") is None

    assert client.log == [_counter("quiz_sessions", 0), _counter("story_topics", 0)]


def test_owner_argument_is_used_as_given_for_word_id():
    client = _Client()
    row = {"lang": "en", "word": "w", "owner": "row@example.com"}

    migration._write_firestore(client, _data(words=[row]), " Me@Example.com ")

    ((path, payload, _),) = client.log[0][1]
    assert path == "unknown_words/v2__ Me@Example.com __en__w"
    assert payload["owner"] == "me@example.com"
    assert payload["status"] == "unlearned"


@pytest.mark.parametrize(
    ("count", "sizes"),
    [(499, [499]), (500, [500]), (501, [500, 1]), (1001, [500, 500, 1])],
)
def test_words_and_topics_are_split_into_batches(count, sizes):
    client = _Client()
    data = _data(
        words=[_word(f"w{i}") for i in range(count)],
        topics=[_topic(i) for i in range(1, count + 1)],
    )

    migration._write_firestore(client, data, "")

    commits = _commits(client)
    assert [len(c) for c in commits] == sizes + sizes
    assert [p for c in commits[: len(sizes)] for p in c] == [
        f"unknown_words/v2____en__w{i}" for i in range(count)
    ]
    assert [p for c in commits[len(sizes) :] for p in c] == [
        f"story_topics/{i}" for i in range(1, count + 1)
    ]
    assert client.log[-2:] == [
        _counter("quiz_sessions", 0),
        _counter("story_topics", count),
    ]


@pytest.mark.parametrize(
    ("question_count", "sizes"),
    [(498, [499]), (499, [500]), (500, [500, 1])],
)
def test_sessions_and_questions_share_batches(question_count, sizes):
    client = _Client()
    data = _data(
        sessions=[_session(1)],
        questions=[_question(1, i) for i in range(question_count)],
    )

    migration._write_firestore(client, data, "")

    commits = _commits(client)
    assert [len(c) for c in commits] == sizes
    assert [p for c in commits for p in c] == ["quiz_sessions/1"] + [
        f"quiz_sessions/1/questions/{i}" for i in range(question_count)
    ]
    assert client.log[-2:] == [
        _counter("quiz_sessions", 1),
        _counter("story_topics", 0),
    ]


def test_no_counter_is_written_when_a_max_cannot_be_computed():
    client = _Client()
    data = _data(sessions=[_session(1)], topics=[_topic(1), _topic("x")])

    with pytest.raises(TypeError):
        migration._write_firestore(client, data, "")

    assert _commits(client) == [
        ["quiz_sessions/1"],
        ["story_topics/1", "story_topics/x"],
    ]
    assert [entry for entry in client.log if entry[0] == "set"] == []
