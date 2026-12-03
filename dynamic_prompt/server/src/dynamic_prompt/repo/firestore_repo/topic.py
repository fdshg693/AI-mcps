"""物語の話題の Firestore リポジトリ。"""

from google.cloud import firestore

from dynamic_prompt.repo.firestore_repo.support import _TOPICS, _next_id, _to_iso


class FirestoreTopicRepo:
    """物語の話題の Firestore リポジトリ。"""

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def save_topic(self, lang: str, topic: str, summary: str = "") -> int:
        """話題を保存し、IDを返す。"""
        topic_id = _next_id(self._client, _TOPICS)
        self._client.collection(_TOPICS).document(str(topic_id)).set(
            {
                "id": topic_id,
                "lang": lang,
                "topic": topic,
                "summary": summary,
                "created_at": firestore.SERVER_TIMESTAMP,
            }
        )
        return topic_id

    def list_recent(self, lang: str, limit: int = 20) -> list[dict]:
        """直近の話題を新しい順 (id 降順) に返す。"""
        query = self._client.collection(_TOPICS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        topics = [s.to_dict() for s in query.stream()]
        topics.sort(key=lambda d: d["id"], reverse=True)
        topics = topics[:limit]
        return [
            {
                "id": t["id"],
                "topic": t["topic"],
                "summary": t.get("summary", ""),
                "created_at": _to_iso(t.get("created_at")),
            }
            for t in topics
        ]
