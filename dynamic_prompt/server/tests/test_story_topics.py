"""story_topics の単体テスト — 保存・取得・言語フィルタ・件数制限。"""

from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db


class TestSaveStoryTopic:
    def test_saves_and_returns_id(self):
        topic_id = get_repo().topic.save_topic("en", "weekend picnic", "A family goes on a picnic.")
        assert topic_id is not None
        assert isinstance(topic_id, int)

    def test_saved_data_in_db(self):
        get_repo().topic.save_topic("en", "space exploration", "An astronaut visits Mars.")
        with _connect_db() as db:
            row = db.execute(
                "SELECT lang, topic, summary FROM story_topics WHERE topic = ?",
                ("space exploration",),
            ).fetchone()
        assert (row["lang"], row["topic"], row["summary"]) == (
            "en",
            "space exploration",
            "An astronaut visits Mars.",
        )

    def test_allows_duplicate_topics(self):
        """同じ話題を複数回保存できること（別の物語で同じ話題を使う可能性）。"""
        id1 = get_repo().topic.save_topic("en", "cooking", "")
        id2 = get_repo().topic.save_topic("en", "cooking", "")
        assert id1 != id2

    def test_empty_summary_defaults(self):
        get_repo().topic.save_topic("fr", "travel", "")
        with _connect_db() as db:
            row = db.execute(
                "SELECT summary FROM story_topics WHERE topic = 'travel'",
            ).fetchone()
        assert row[0] == ""


class TestGetPastTopics:
    def test_returns_empty_when_no_topics(self):
        assert get_repo().topic.list_recent("en") == []

    def test_returns_saved_topics(self):
        get_repo().topic.save_topic("en", "cooking", "Chef makes pasta.")
        get_repo().topic.save_topic("en", "adventure", "A hike in the mountains.")
        topics = get_repo().topic.list_recent("en")
        assert len(topics) == 2
        topic_names = [t["topic"] for t in topics]
        assert "cooking" in topic_names
        assert "adventure" in topic_names

    def test_most_recent_first(self):
        get_repo().topic.save_topic("en", "first", "")
        get_repo().topic.save_topic("en", "second", "")
        topics = get_repo().topic.list_recent("en")
        assert topics[0]["topic"] == "second"
        assert topics[1]["topic"] == "first"

    def test_filters_by_language(self):
        get_repo().topic.save_topic("en", "english topic", "")
        get_repo().topic.save_topic("fr", "french topic", "")
        en_topics = get_repo().topic.list_recent("en")
        fr_topics = get_repo().topic.list_recent("fr")
        assert len(en_topics) == 1
        assert en_topics[0]["topic"] == "english topic"
        assert len(fr_topics) == 1
        assert fr_topics[0]["topic"] == "french topic"

    def test_respects_limit(self):
        for i in range(10):
            get_repo().topic.save_topic("en", f"topic {i}", "")
        topics = get_repo().topic.list_recent("en", limit=3)
        assert len(topics) == 3

    def test_result_structure(self):
        get_repo().topic.save_topic("en", "mystery", "A detective solves a case.")
        topics = get_repo().topic.list_recent("en")
        t = topics[0]
        assert "id" in t
        assert t["topic"] == "mystery"
        assert t["summary"] == "A detective solves a case."
        assert "created_at" in t
