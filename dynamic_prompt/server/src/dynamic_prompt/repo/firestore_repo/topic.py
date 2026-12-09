"""物語の話題の Firestore リポジトリ。"""

from google.cloud import firestore

from dynamic_prompt.repo.base import normalize_owner, stored_owner_matches
from dynamic_prompt.repo.firestore_repo.support import _TOPICS, _next_id, _to_iso


class FirestoreTopicRepo:
    """物語の話題の Firestore リポジトリ。"""

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def save_topic(self, lang: str, topic: str, summary: str = "", owner: str = "") -> int:
        """話題を保存し、IDを返す。文書 ID は整数のまま。一意制約は足さない。"""
        owner = normalize_owner(owner)
        topic_id = _next_id(self._client, _TOPICS)
        self._client.collection(_TOPICS).document(str(topic_id)).set(
            {
                "id": topic_id,
                "lang": lang,
                "topic": topic,
                "summary": summary,
                "owner": owner,
                "created_at": firestore.SERVER_TIMESTAMP,
            }
        )
        return topic_id

    def list_recent(self, lang: str, limit: int = 20, owner: str = "") -> list[dict]:
        """直近の話題を新しい順 (id 降順) に返す。所有者は Python で絞る。"""
        owner = normalize_owner(owner)
        query = self._client.collection(_TOPICS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        topics = [
            d
            for d in (s.to_dict() or {} for s in query.stream())
            if stored_owner_matches(d.get("owner"), owner)
        ]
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
