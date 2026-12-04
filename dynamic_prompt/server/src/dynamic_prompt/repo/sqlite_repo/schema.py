"""スキーマ作成とバージョン管理付きマイグレーション。

新しいマイグレーションを追加するには:
  1. ``_migration_NNN(db)`` 関数を定義する
  2. ``_MIGRATIONS`` リストの末尾に ``(バージョン番号, 説明, 関数)`` を追加する
バージョン番号は連番にすること。
"""

import sqlite3
from collections.abc import Callable

from dynamic_prompt.repo.base import new_quiz_slug
from dynamic_prompt.repo.sqlite_repo import connection


def _column_exists(db: sqlite3.Connection, table: str, column: str) -> bool:
    cols = db.execute(f"PRAGMA table_info({table})").fetchall()
    return any(c[1] == column for c in cols)


def _table_exists(db: sqlite3.Connection, table: str) -> bool:
    row = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def _unique_column_sets(db: sqlite3.Connection, table: str) -> list[frozenset[str]]:
    """一意インデックスの列集合。複合インデックスの追加判断には使わない。"""
    found: list[frozenset[str]] = []
    for row in db.execute(f"PRAGMA index_list({table})").fetchall():
        if row[2] != 1:
            continue
        cols = db.execute(f"PRAGMA index_info({row[1]})").fetchall()
        found.append(frozenset(info[2] for info in cols))
    return found


# ---------------------------------------------------------------------------
# マイグレーション定義
# ---------------------------------------------------------------------------


def _migration_001(db: sqlite3.Connection) -> None:
    """既存 DB に status / reviewed_at カラムがなければ追加する。"""
    if not _column_exists(db, "unknown_words", "status"):
        db.execute("ALTER TABLE unknown_words ADD COLUMN status TEXT NOT NULL DEFAULT 'unlearned'")
    if not _column_exists(db, "unknown_words", "reviewed_at"):
        db.execute("ALTER TABLE unknown_words ADD COLUMN reviewed_at TEXT DEFAULT NULL")


def _migration_002(db: sqlite3.Connection) -> None:
    """story_topics テーブルを追加する。"""
    if not _table_exists(db, "story_topics"):
        db.execute("""
            CREATE TABLE story_topics (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                lang       TEXT NOT NULL,
                topic      TEXT NOT NULL,
                summary    TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """)


def _migration_003(db: sqlite3.Connection) -> None:
    """自由回答クイズ対応: quiz_questions に question_type / model_answer / user_answer_text、
    quiz_sessions に scored_at を追加する。"""
    if _table_exists(db, "quiz_questions"):
        if not _column_exists(db, "quiz_questions", "question_type"):
            db.execute(
                "ALTER TABLE quiz_questions ADD COLUMN question_type TEXT NOT NULL DEFAULT 'mc'"
            )
        if not _column_exists(db, "quiz_questions", "model_answer"):
            db.execute("ALTER TABLE quiz_questions ADD COLUMN model_answer TEXT DEFAULT NULL")
        if not _column_exists(db, "quiz_questions", "user_answer_text"):
            db.execute("ALTER TABLE quiz_questions ADD COLUMN user_answer_text TEXT DEFAULT NULL")
    if _table_exists(db, "quiz_sessions"):
        if not _column_exists(db, "quiz_sessions", "scored_at"):
            db.execute("ALTER TABLE quiz_sessions ADD COLUMN scored_at TEXT DEFAULT NULL")


def _migration_004(db: sqlite3.Connection) -> None:
    """quiz_sessions に推測不能な slug を足し、既存行へ埋める。"""
    if not _table_exists(db, "quiz_sessions"):
        return
    if not _column_exists(db, "quiz_sessions", "slug"):
        db.execute("ALTER TABLE quiz_sessions ADD COLUMN slug TEXT")
    rows = db.execute("SELECT id FROM quiz_sessions WHERE slug IS NULL OR slug = ''").fetchall()
    for row in rows:
        db.execute(
            "UPDATE quiz_sessions SET slug = ? WHERE id = ?",
            (new_quiz_slug(), row[0]),
        )
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_quiz_sessions_slug ON quiz_sessions(slug)")


def _migration_005(db: sqlite3.Connection) -> None:
    """クイズ入口の資格情報（1行）と一時キー。平文は置かない。"""
    db.execute("""
        CREATE TABLE IF NOT EXISTS quiz_gate_credential (
            id             INTEGER PRIMARY KEY CHECK (id = 1),
            password_hash  TEXT,
            generation     INTEGER NOT NULL DEFAULT 0,
            updated_at     TEXT,
            failure_count  INTEGER NOT NULL DEFAULT 0,
            locked_until   TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS quiz_temp_keys (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            key_hash    TEXT NOT NULL,
            slug        TEXT NOT NULL,
            session_id  INTEGER NOT NULL,
            expires_at  TEXT NOT NULL,
            revoked_at  TEXT,
            created_at  TEXT NOT NULL
        )
    """)
    db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_quiz_temp_keys_hash ON quiz_temp_keys(key_hash)"
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_quiz_temp_keys_slug ON quiz_temp_keys(slug)")


def _rebuild_vocab_unique(db: sqlite3.Connection) -> None:
    """語彙の一意を (owner, lang, word) にする。既存行の中身は移すだけ。"""
    if not _table_exists(db, "unknown_words"):
        return
    sets = _unique_column_sets(db, "unknown_words")
    wanted = frozenset({"owner", "lang", "word"})
    if wanted in sets and frozenset({"lang", "word"}) not in sets:
        return
    db.execute("DROP TABLE IF EXISTS unknown_words_old")
    db.execute("ALTER TABLE unknown_words RENAME TO unknown_words_old")
    db.execute("""
        CREATE TABLE unknown_words (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            lang        TEXT NOT NULL,
            word        TEXT NOT NULL,
            context     TEXT,
            status      TEXT NOT NULL DEFAULT 'unlearned',
            reviewed_at TEXT DEFAULT NULL,
            created_at  TEXT NOT NULL DEFAULT (datetime('now')),
            owner       TEXT NOT NULL DEFAULT '',
            UNIQUE(owner, lang, word)
        )
    """)
    old_cols = {col[1] for col in db.execute("PRAGMA table_info(unknown_words_old)").fetchall()}
    copy_cols = [
        name
        for name in (
            "id",
            "lang",
            "word",
            "context",
            "status",
            "reviewed_at",
            "created_at",
            "owner",
        )
        if name in old_cols
    ]
    col_sql = ", ".join(copy_cols)
    db.execute(f"INSERT INTO unknown_words ({col_sql}) SELECT {col_sql} FROM unknown_words_old")
    db.execute("DROP TABLE unknown_words_old")


def _add_owner_column(db: sqlite3.Connection, table: str) -> None:
    if _table_exists(db, table) and not _column_exists(db, table, "owner"):
        db.execute(f"ALTER TABLE {table} ADD COLUMN owner TEXT NOT NULL DEFAULT ''")


def _migration_006(db: sqlite3.Connection) -> None:
    """語彙・クイズ・話題に所有者列を足す。既存行は空のまま。語彙の一意に所有者を含める。"""
    _add_owner_column(db, "unknown_words")
    _rebuild_vocab_unique(db)
    _add_owner_column(db, "quiz_sessions")
    _add_owner_column(db, "story_topics")


def _migration_007(db: sqlite3.Connection) -> None:
    """クイズ入口の資格情報を所有者ごとにする。旧 1 行は空の所有者へ写す。"""
    db.execute("""
        CREATE TABLE IF NOT EXISTS quiz_gate_credentials (
            owner          TEXT PRIMARY KEY,
            password_hash  TEXT,
            generation     INTEGER NOT NULL DEFAULT 0,
            updated_at     TEXT,
            failure_count  INTEGER NOT NULL DEFAULT 0,
            locked_until   TEXT
        )
    """)
    if _table_exists(db, "quiz_gate_credential"):
        db.execute(
            "INSERT OR IGNORE INTO quiz_gate_credentials "
            "(owner, password_hash, generation, updated_at, failure_count, locked_until) "
            "SELECT '', password_hash, generation, updated_at, failure_count, locked_until "
            "FROM quiz_gate_credential WHERE id = 1"
        )
        db.execute("DROP TABLE quiz_gate_credential")


_MIGRATIONS: list[tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (1, "Add status and reviewed_at to unknown_words", _migration_001),
    (2, "Add story_topics table", _migration_002),
    (3, "Add free-answer quiz support", _migration_003),
    (4, "Add quiz_sessions.slug and backfill", _migration_004),
    (5, "Add quiz gate credential and temporary keys", _migration_005),
    (6, "Add owner to vocab, quizzes, and topics", _migration_006),
    (7, "Split the quiz gate credential per owner", _migration_007),
]


def _get_current_version(db: sqlite3.Connection) -> int:
    """現在のスキーマバージョンを返す。テーブルがなければ 0。"""
    if not _table_exists(db, "schema_version"):
        return 0
    row = db.execute("SELECT MAX(version) FROM schema_version").fetchone()
    return row[0] or 0


def _migrate(db: sqlite3.Connection) -> None:
    """未適用のマイグレーションを順番に実行する。"""
    db.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            version     INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    current = _get_current_version(db)
    for version, description, func in _MIGRATIONS:
        if version > current:
            func(db)
            db.execute(
                "INSERT INTO schema_version (version, description) VALUES (?, ?)",
                (version, description),
            )
    db.commit()


def init_db() -> None:
    """スキーマ作成とマイグレーションを実行する。サーバー起動時に1回だけ呼ぶ。"""
    db = sqlite3.connect(connection.DB_PATH)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS unknown_words (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                lang        TEXT NOT NULL,
                word        TEXT NOT NULL,
                context     TEXT,
                status      TEXT NOT NULL DEFAULT 'unlearned',
                reviewed_at TEXT DEFAULT NULL,
                created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                owner       TEXT NOT NULL DEFAULT '',
                UNIQUE(owner, lang, word)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_sessions (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                lang         TEXT NOT NULL,
                title        TEXT NOT NULL DEFAULT '',
                created_at   TEXT NOT NULL DEFAULT (datetime('now')),
                submitted_at TEXT DEFAULT NULL,
                scored_at    TEXT DEFAULT NULL,
                slug         TEXT,
                owner        TEXT NOT NULL DEFAULT ''
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS quiz_questions (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id       INTEGER NOT NULL REFERENCES quiz_sessions(id),
                question_index   INTEGER NOT NULL,
                question_text    TEXT NOT NULL,
                choices          TEXT NOT NULL DEFAULT '[]',
                correct_index    INTEGER NOT NULL DEFAULT 0,
                user_answer      INTEGER DEFAULT NULL,
                is_correct       INTEGER DEFAULT NULL,
                question_type    TEXT NOT NULL DEFAULT 'mc',
                model_answer     TEXT DEFAULT NULL,
                user_answer_text TEXT DEFAULT NULL,
                UNIQUE(session_id, question_index)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS story_topics (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                lang       TEXT NOT NULL,
                topic      TEXT NOT NULL,
                summary    TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                owner      TEXT NOT NULL DEFAULT ''
            )
        """)
        _migrate(db)
    finally:
        db.close()
