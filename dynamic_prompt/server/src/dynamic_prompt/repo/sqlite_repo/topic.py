"""物語の話題の SQLite アクセス。"""

from dynamic_prompt.repo.base import normalize_owner
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db


def save_story_topic_db(lang: str, topic: str, summary: str = "", owner: str = "") -> int:
    """話題を保存し、IDを返す。一意制約は足さない。"""
    owner = normalize_owner(owner)
    with _connect_db() as db:
        cursor = db.execute(
            "INSERT INTO story_topics (lang, topic, summary, owner) VALUES (?, ?, ?, ?)",
            (lang, topic, summary, owner),
        )
        return cursor.lastrowid


def get_past_topics_db(lang: str, limit: int = 20, owner: str = "") -> list[dict]:
    """直近の話題を新しい順に返す。所有者は ``owner`` だけ。"""
    owner = normalize_owner(owner)
    with _connect_db() as db:
        rows = db.execute(
            "SELECT id, topic, summary, created_at FROM story_topics "
            "WHERE lang = ? AND owner = ? ORDER BY id DESC LIMIT ?",
            (lang, owner, limit),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "topic": r["topic"],
            "summary": r["summary"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


class SqliteTopicRepo:
    """話題の SQLite リポジトリ。"""

    def save_topic(self, lang: str, topic: str, summary: str = "", owner: str = "") -> int:
        return save_story_topic_db(lang, topic, summary, owner)

    def list_recent(self, lang: str, limit: int = 20, owner: str = "") -> list[dict]:
        return get_past_topics_db(lang, limit, owner)
