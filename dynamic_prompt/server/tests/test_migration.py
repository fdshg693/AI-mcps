"""マイグレーションシステムの単体テスト。"""

import sqlite3
import tempfile
from pathlib import Path

from dynamic_prompt.repo.sqlite_repo.schema import (
    _MIGRATIONS,
    _column_exists,
    _get_current_version,
    _migrate,
    _table_exists,
)


def _fresh_db() -> sqlite3.Connection:
    """テスト用の一時 DB 接続を返す（ファイルベース）。"""
    path = Path(tempfile.mkdtemp()) / "test_migrate.db"
    return sqlite3.connect(str(path))


# ---------------------------------------------------------------------------
# _table_exists / _column_exists
# ---------------------------------------------------------------------------


class TestHelpers:
    def test_table_exists_true(self):
        db = _fresh_db()
        db.execute("CREATE TABLE t (id INTEGER)")
        assert _table_exists(db, "t") is True
        db.close()

    def test_table_exists_false(self):
        db = _fresh_db()
        assert _table_exists(db, "nonexistent") is False
        db.close()

    def test_column_exists_true(self):
        db = _fresh_db()
        db.execute("CREATE TABLE t (id INTEGER, name TEXT)")
        assert _column_exists(db, "t", "name") is True
        db.close()

    def test_column_exists_false(self):
        db = _fresh_db()
        db.execute("CREATE TABLE t (id INTEGER)")
        assert _column_exists(db, "t", "name") is False
        db.close()


# ---------------------------------------------------------------------------
# schema_version テーブルとバージョン管理
# ---------------------------------------------------------------------------


class TestSchemaVersion:
    def test_migrate_creates_schema_version_table(self):
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT)")
        _migrate(db)
        assert _table_exists(db, "schema_version") is True
        db.close()

    def test_initial_version_is_zero(self):
        db = _fresh_db()
        assert _get_current_version(db) == 0
        db.close()

    def test_version_after_migrate(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER, lang TEXT, word TEXT, "
            "status TEXT DEFAULT 'unlearned', reviewed_at TEXT)"
        )
        _migrate(db)
        expected_max = max(v for v, _, _ in _MIGRATIONS)
        assert _get_current_version(db) == expected_max
        db.close()

    def test_schema_version_records_description(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER, lang TEXT, word TEXT, "
            "status TEXT DEFAULT 'unlearned', reviewed_at TEXT)"
        )
        _migrate(db)
        rows = db.execute(
            "SELECT version, description FROM schema_version ORDER BY version"
        ).fetchall()
        assert len(rows) == len(_MIGRATIONS)
        for (ver, desc), (expected_ver, expected_desc, _) in zip(rows, _MIGRATIONS, strict=False):
            assert ver == expected_ver
            assert desc == expected_desc
        db.close()

    def test_schema_version_has_applied_at(self):
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT)")
        _migrate(db)
        row = db.execute("SELECT applied_at FROM schema_version WHERE version = 1").fetchone()
        assert row[0] is not None
        db.close()


# ---------------------------------------------------------------------------
# マイグレーションの冪等性
# ---------------------------------------------------------------------------


class TestMigrationIdempotency:
    def test_migrate_twice_is_safe(self):
        """_migrate を2回呼んでもエラーにならず、バージョンが重複しない。"""
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT)")
        _migrate(db)
        _migrate(db)
        count = db.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
        assert count == len(_MIGRATIONS)
        db.close()

    def test_skips_already_applied(self):
        """既に適用済みのバージョンはスキップされる。"""
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT)")
        _migrate(db)
        v1 = _get_current_version(db)
        _migrate(db)
        v2 = _get_current_version(db)
        assert v1 == v2
        db.close()


# ---------------------------------------------------------------------------
# migration_001: status / reviewed_at カラム追加
# ---------------------------------------------------------------------------


class TestMigration001:
    def test_adds_status_column(self):
        """status カラムがない DB に追加される。"""
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT, context TEXT)")
        _migrate(db)
        assert _column_exists(db, "unknown_words", "status") is True
        db.close()

    def test_adds_reviewed_at_column(self):
        """reviewed_at カラムがない DB に追加される。"""
        db = _fresh_db()
        db.execute("CREATE TABLE unknown_words (id INTEGER, lang TEXT, word TEXT, context TEXT)")
        _migrate(db)
        assert _column_exists(db, "unknown_words", "reviewed_at") is True
        db.close()

    def test_noop_if_columns_exist(self):
        """カラムが既にある場合はエラーなくスキップされる。"""
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER, lang TEXT, word TEXT, "
            "status TEXT DEFAULT 'unlearned', reviewed_at TEXT)"
        )
        _migrate(db)
        assert _column_exists(db, "unknown_words", "status") is True
        assert _column_exists(db, "unknown_words", "reviewed_at") is True
        db.close()


# ---------------------------------------------------------------------------
# migration_003: 自由回答クイズ対応カラム追加
# ---------------------------------------------------------------------------


class TestMigration003:
    def _db_with_quiz_tables(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER, lang TEXT, word TEXT, "
            "status TEXT DEFAULT 'unlearned', reviewed_at TEXT)"
        )
        db.execute(
            "CREATE TABLE quiz_sessions ("
            "id INTEGER PRIMARY KEY, lang TEXT, title TEXT, "
            "created_at TEXT, submitted_at TEXT)"
        )
        db.execute(
            "CREATE TABLE quiz_questions ("
            "id INTEGER PRIMARY KEY, session_id INTEGER, question_index INTEGER, "
            "question_text TEXT, choices TEXT, correct_index INTEGER, "
            "user_answer INTEGER, is_correct INTEGER)"
        )
        return db

    def test_adds_question_type_column(self):
        db = self._db_with_quiz_tables()
        _migrate(db)
        assert _column_exists(db, "quiz_questions", "question_type") is True
        db.close()

    def test_adds_model_answer_column(self):
        db = self._db_with_quiz_tables()
        _migrate(db)
        assert _column_exists(db, "quiz_questions", "model_answer") is True
        db.close()

    def test_adds_user_answer_text_column(self):
        db = self._db_with_quiz_tables()
        _migrate(db)
        assert _column_exists(db, "quiz_questions", "user_answer_text") is True
        db.close()

    def test_adds_scored_at_to_sessions(self):
        db = self._db_with_quiz_tables()
        _migrate(db)
        assert _column_exists(db, "quiz_sessions", "scored_at") is True
        db.close()

    def test_noop_if_columns_exist(self):
        db = self._db_with_quiz_tables()
        _migrate(db)
        _migrate(db)
        assert _column_exists(db, "quiz_questions", "question_type") is True
        assert _column_exists(db, "quiz_sessions", "scored_at") is True
        db.close()


class TestMigration004:
    def test_backfills_slug_on_existing_sessions(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER, lang TEXT, word TEXT, "
            "status TEXT DEFAULT 'unlearned', reviewed_at TEXT)"
        )
        db.execute(
            "CREATE TABLE quiz_sessions ("
            "id INTEGER PRIMARY KEY, lang TEXT, title TEXT, "
            "created_at TEXT, submitted_at TEXT)"
        )
        db.execute("INSERT INTO quiz_sessions (id, lang, title) VALUES (1, 'en', 'Old')")
        db.execute("INSERT INTO quiz_sessions (id, lang, title) VALUES (2, 'fr', 'Older')")
        _migrate(db)
        rows = db.execute("SELECT id, slug FROM quiz_sessions ORDER BY id").fetchall()
        slugs = [row[1] for row in rows]
        assert all(slugs)
        assert len(set(slugs)) == 2
        assert _column_exists(db, "quiz_sessions", "slug") is True
        db.close()


class TestMigration006:
    def test_adds_blank_owner_and_keeps_existing_rows(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE unknown_words ("
            "id INTEGER PRIMARY KEY, lang TEXT NOT NULL, word TEXT NOT NULL, "
            "context TEXT, status TEXT NOT NULL DEFAULT 'unlearned', "
            "reviewed_at TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')), "
            "UNIQUE(lang, word))"
        )
        db.execute("INSERT INTO unknown_words (lang, word, status) VALUES ('en', 'apple', 'wrong')")
        db.execute(
            "CREATE TABLE quiz_sessions ("
            "id INTEGER PRIMARY KEY, lang TEXT, title TEXT, slug TEXT, created_at TEXT)"
        )
        db.execute("INSERT INTO quiz_sessions (id, lang, title, slug) VALUES (1, 'en', 'T', 's')")
        db.execute(
            "CREATE TABLE story_topics ("
            "id INTEGER PRIMARY KEY, lang TEXT, topic TEXT, summary TEXT, created_at TEXT)"
        )
        db.execute("INSERT INTO story_topics (id, lang, topic, summary) VALUES (1, 'en', 't', 's')")
        _migrate(db)
        word = db.execute("SELECT word, status, owner FROM unknown_words").fetchone()
        assert word == ("apple", "wrong", "")
        db.execute(
            "INSERT INTO unknown_words (lang, word, owner, status) "
            "VALUES ('en', 'apple', 'a@b.c', 'unlearned')"
        )
        try:
            db.execute(
                "INSERT INTO unknown_words (lang, word, owner, status) "
                "VALUES ('en', 'apple', '', 'unlearned')"
            )
            raise AssertionError("duplicate empty owner should fail")
        except sqlite3.IntegrityError:
            pass
        assert db.execute("SELECT owner FROM quiz_sessions").fetchone()[0] == ""
        assert db.execute("SELECT owner FROM story_topics").fetchone()[0] == ""
        assert db.execute("SELECT slug FROM quiz_sessions").fetchone()[0] == "s"
        db.close()

    def test_word_doc_id_does_not_reuse_legacy_id(self):
        from dynamic_prompt.migrate_to_firestore import _word_payload
        from dynamic_prompt.repo.firestore_repo.vocab import _word_doc_id

        legacy = "en__apple"
        assert _word_doc_id("", "en", "apple") != legacy
        assert _word_doc_id("a@example.com", "en", "apple") != legacy
        assert _word_doc_id("", "en", "apple") != _word_doc_id("a@example.com", "en", "apple")
        blank = _word_payload(
            {"lang": "en", "word": "apple", "context": None, "status": "unlearned"}, ""
        )
        named = _word_payload(
            {"lang": "en", "word": "apple", "context": None, "status": "unlearned"},
            "A@Example.com",
        )
        assert blank["owner"] == ""
        assert named["owner"] == "a@example.com"


class TestMigration007:
    def test_moves_the_single_credential_row_to_the_empty_owner(self):
        db = _fresh_db()
        db.execute(
            "CREATE TABLE schema_version ("
            "version INTEGER PRIMARY KEY, description TEXT NOT NULL, applied_at TEXT)"
        )
        for version, description, _ in _MIGRATIONS:
            if version <= 6:
                db.execute(
                    "INSERT INTO schema_version (version, description) VALUES (?, ?)",
                    (version, description),
                )
        db.execute(
            "CREATE TABLE quiz_gate_credential ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), password_hash TEXT, "
            "generation INTEGER NOT NULL DEFAULT 0, updated_at TEXT, "
            "failure_count INTEGER NOT NULL DEFAULT 0, locked_until TEXT)"
        )
        db.execute(
            "INSERT INTO quiz_gate_credential "
            "(id, password_hash, generation, updated_at, failure_count, locked_until) "
            "VALUES (1, 'scrypt$x', 3, '2026-01-01 00:00:00', 2, NULL)"
        )
        _migrate(db)
        assert _table_exists(db, "quiz_gate_credential") is False
        rows = db.execute(
            "SELECT owner, password_hash, generation, failure_count FROM quiz_gate_credentials"
        ).fetchall()
        assert rows == [("", "scrypt$x", 3, 2)]
        db.close()
