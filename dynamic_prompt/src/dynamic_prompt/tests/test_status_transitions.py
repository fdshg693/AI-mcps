"""単語ステータス遷移の単体テスト — save_words / process_answers 全パターン。"""

from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.base import (
    STATUS_MEMORY_TEST,
    STATUS_UNLEARNED,
    STATUS_WRONG,
)
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_status(db, lang: str, word: str) -> str | None:
    row = db.execute(
        "SELECT status FROM unknown_words WHERE lang = ? AND word = ?",
        (lang, word),
    ).fetchone()
    return row[0] if row else None


def _word_exists(db, lang: str, word: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM unknown_words WHERE lang = ? AND word = ?",
            (lang, word),
        ).fetchone()
        is not None
    )


def _insert_word(db, lang: str, word: str, status: str):
    db.execute(
        "INSERT INTO unknown_words (lang, word, status) VALUES (?, ?, ?)",
        (lang, word, status),
    )
    db.commit()


# ---------------------------------------------------------------------------
# save_words
# ---------------------------------------------------------------------------


class TestSaveWord:
    def test_new_word_saved_as_unlearned(self):
        get_repo().vocab.save_words("en", ["apple"], "I ate an apple")
        with _connect_db() as db:
            assert _get_status(db, "en", "apple") == STATUS_UNLEARNED

    def test_saves_context(self):
        get_repo().vocab.save_words("en", ["banana"], "A yellow banana")
        with _connect_db() as db:
            row = db.execute(
                "SELECT context FROM unknown_words WHERE lang = ? AND word = ?",
                ("en", "banana"),
            ).fetchone()
            assert row[0] == "A yellow banana"

    def test_word_is_lowercased(self):
        get_repo().vocab.save_words("en", ["Apple"])
        with _connect_db() as db:
            assert _word_exists(db, "en", "apple")
            assert not _word_exists(db, "en", "Apple")

    def test_word_is_stripped(self):
        result = get_repo().vocab.save_words("en", ["  banana  "])
        assert result == ["banana"]
        with _connect_db() as db:
            assert _word_exists(db, "en", "banana")

    def test_empty_word_returns_empty(self):
        result = get_repo().vocab.save_words("en", ["  "])
        assert result == []

    def test_existing_word_updates_context(self):
        get_repo().vocab.save_words("en", ["cat"], "The cat sat")
        get_repo().vocab.save_words("en", ["cat"], "A black cat")
        with _connect_db() as db:
            row = db.execute(
                "SELECT context FROM unknown_words WHERE lang = ? AND word = ?",
                ("en", "cat"),
            ).fetchone()
            assert row[0] == "A black cat"

    def test_existing_word_preserves_status(self):
        with _connect_db() as db:
            db.execute(
                "INSERT INTO unknown_words (lang, word, status) VALUES (?, ?, ?)",
                ("en", "dog", STATUS_UNLEARNED),
            )
            db.execute(
                "UPDATE unknown_words SET status = ? WHERE lang = ? AND word = ?",
                (STATUS_WRONG, "en", "dog"),
            )
        get_repo().vocab.save_words("en", ["dog"], "New context")
        with _connect_db() as db:
            assert _get_status(db, "en", "dog") == STATUS_WRONG

    def test_empty_context_preserves_existing(self):
        """空コンテキストで再保存すると既存コンテキストが保持される。"""
        get_repo().vocab.save_words("en", ["fish"], "In the sea")
        get_repo().vocab.save_words("en", ["fish"], "")
        with _connect_db() as db:
            row = db.execute(
                "SELECT context FROM unknown_words WHERE lang = ? AND word = ?",
                ("en", "fish"),
            ).fetchone()
            assert row[0] == "In the sea"


# ---------------------------------------------------------------------------
# process_answers — ステータス遷移マトリックス
# ---------------------------------------------------------------------------


class TestProcessAnswer:
    """
    遷移図:
      unlearned + correct → DELETE
      unlearned + wrong   → wrong
      wrong     + correct → memory_test
      wrong     + wrong   → stays wrong
      memory_test + correct → DELETE
      memory_test + wrong   → wrong
    """

    # --- unlearned ---

    def test_unlearned_correct_deletes(self):
        with _connect_db() as db:
            _insert_word(db, "en", "easy", STATUS_UNLEARNED)
        result = get_repo().vocab.process_answers("en", ["easy"], [])
        assert "removed" in result[0]
        with _connect_db() as db:
            assert not _word_exists(db, "en", "easy")

    def test_unlearned_wrong_to_wrong(self):
        with _connect_db() as db:
            _insert_word(db, "en", "hard", STATUS_UNLEARNED)
        result = get_repo().vocab.process_answers("en", [], ["hard"])
        assert "difficult" in result[0]
        with _connect_db() as db:
            assert _get_status(db, "en", "hard") == STATUS_WRONG

    # --- wrong ---

    def test_wrong_correct_to_memory_test(self):
        with _connect_db() as db:
            _insert_word(db, "en", "medium", STATUS_WRONG)
        result = get_repo().vocab.process_answers("en", ["medium"], [])
        assert "review" in result[0]
        with _connect_db() as db:
            assert _get_status(db, "en", "medium") == STATUS_MEMORY_TEST

    def test_wrong_correct_sets_reviewed_at(self):
        with _connect_db() as db:
            _insert_word(db, "en", "timed", STATUS_WRONG)
        get_repo().vocab.process_answers("en", ["timed"], [])
        with _connect_db() as db:
            row = db.execute(
                "SELECT reviewed_at FROM unknown_words WHERE lang = ? AND word = ?",
                ("en", "timed"),
            ).fetchone()
            assert row[0] is not None

    def test_wrong_wrong_stays_wrong(self):
        with _connect_db() as db:
            _insert_word(db, "en", "tough", STATUS_WRONG)
        result = get_repo().vocab.process_answers("en", [], ["tough"])
        assert "stays difficult" in result[0]
        with _connect_db() as db:
            assert _get_status(db, "en", "tough") == STATUS_WRONG

    # --- memory_test ---

    def test_memory_test_correct_deletes(self):
        with _connect_db() as db:
            _insert_word(db, "en", "learned", STATUS_MEMORY_TEST)
        result = get_repo().vocab.process_answers("en", ["learned"], [])
        assert "fully learned" in result[0]
        with _connect_db() as db:
            assert not _word_exists(db, "en", "learned")

    def test_memory_test_wrong_to_wrong(self):
        with _connect_db() as db:
            _insert_word(db, "en", "forgot", STATUS_MEMORY_TEST)
        result = get_repo().vocab.process_answers("en", [], ["forgot"])
        assert "back to difficult" in result[0]
        with _connect_db() as db:
            assert _get_status(db, "en", "forgot") == STATUS_WRONG

    def test_memory_test_wrong_clears_reviewed_at(self):
        with _connect_db() as db:
            _insert_word(db, "en", "reset", STATUS_MEMORY_TEST)
            db.execute(
                "UPDATE unknown_words SET reviewed_at = datetime('now') WHERE word = 'reset'"
            )
        get_repo().vocab.process_answers("en", [], ["reset"])
        with _connect_db() as db:
            row = db.execute(
                "SELECT reviewed_at FROM unknown_words WHERE lang = ? AND word = ?",
                ("en", "reset"),
            ).fetchone()
            assert row[0] is None

    # --- edge case ---

    def test_not_found_word(self):
        result = get_repo().vocab.process_answers("en", ["nonexistent"], [])
        assert "not found" in result[0]

    def test_handles_leading_trailing_spaces(self):
        with _connect_db() as db:
            _insert_word(db, "en", "spaced", STATUS_UNLEARNED)
        result = get_repo().vocab.process_answers("en", ["  spaced  "], [])
        assert "removed" in result[0]
