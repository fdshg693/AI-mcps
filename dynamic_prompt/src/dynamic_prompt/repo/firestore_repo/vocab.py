"""単語・復習プールの Firestore リポジトリ。"""

import logging
import random
from datetime import datetime, timedelta, timezone

from google.cloud import firestore

from dynamic_prompt.repo.base import (
    STATUS_MEMORY_TEST,
    STATUS_UNLEARNED,
    STATUS_WRONG,
)
from dynamic_prompt.repo.firestore_repo.support import _WORDS

logger = logging.getLogger(__name__)


def _word_doc_id(lang: str, word: str) -> str:
    """``unknown_words`` の自然ID。"""
    return f"{lang}__{word}"


class FirestoreVocabRepo:
    """単語・復習プールの Firestore リポジトリ。"""

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def init(self) -> None:
        # Firestore はスキーマレス。接続確認のみ。
        logger.info("Firestore backend initialized (project=%s)", self._client.project)

    def save_words(self, lang: str, words: list[str], context: str = "") -> list[str]:
        """単語を保存し、保存された (正規化済み) 単語のリストを返す。

        既存の単語はコンテキストのみ更新し、ステータス・created_at は保持する。
        SQLite の ``ON CONFLICT(lang, word) DO UPDATE SET context = COALESCE(...)``
        と同じ挙動。
        """
        ctx = context.strip()
        saved: list[str] = []
        for word in words:
            w = word.strip().lower()
            if not w:
                continue
            ref = self._client.collection(_WORDS).document(_word_doc_id(lang, w))
            snap = ref.get()
            if snap.exists:
                # 既存: コンテキストが与えられた時だけ更新。status は保持。
                if ctx:
                    ref.update({"context": ctx})
            else:
                ref.set(
                    {
                        "lang": lang,
                        "word": w,
                        "context": ctx or None,
                        "status": STATUS_UNLEARNED,
                        "reviewed_at": None,
                        "created_at": firestore.SERVER_TIMESTAMP,
                    }
                )
            saved.append(w)
        return saved

    def get_review_pool(self, lang: str, limit: int, memory_test_period_hours: int) -> list[dict]:
        """復習対象の単語をランダムに返す。

        ``unlearned`` / ``wrong`` は常に対象。``memory_test`` は ``reviewed_at`` から
        ``memory_test_period_hours`` 時間経過したものだけ含める。各要素は
        ``word`` / ``context`` / ``status``。
        """
        cutoff = datetime.now(timezone.utc) - timedelta(hours=memory_test_period_hours)
        query = self._client.collection(_WORDS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        pool: list[dict] = []
        for snap in query.stream():
            d = snap.to_dict()
            status = d.get("status")
            if status in (STATUS_UNLEARNED, STATUS_WRONG):
                pass
            elif status == STATUS_MEMORY_TEST:
                reviewed_at = d.get("reviewed_at")
                if reviewed_at is None or reviewed_at > cutoff:
                    continue
            else:
                continue
            pool.append({"word": d.get("word"), "context": d.get("context"), "status": status})
        if len(pool) > limit:
            pool = random.sample(pool, limit)
        return pool

    def process_answers(self, lang: str, correct: list[str], incorrect: list[str]) -> list[str]:
        """正答・誤答にステータス遷移を適用し、結果メッセージのリストを返す。"""
        results: list[str] = []
        for w in correct:
            results.append(self._process_answer(lang, w, True))
        for w in incorrect:
            results.append(self._process_answer(lang, w, False))
        return results

    def _process_answer(self, lang: str, word: str, is_correct: bool) -> str:
        w = word.strip().lower()
        label = word.strip()
        ref = self._client.collection(_WORDS).document(_word_doc_id(lang, w))
        snap = ref.get()
        if not snap.exists:
            return f"'{label}': not found"
        status = snap.to_dict().get("status")

        if is_correct:
            if status == STATUS_UNLEARNED:
                ref.delete()
                return f"'{label}': correct, removed"
            if status == STATUS_WRONG:
                ref.update(
                    {
                        "status": STATUS_MEMORY_TEST,
                        "reviewed_at": firestore.SERVER_TIMESTAMP,
                    }
                )
                return f"'{label}': correct, moved to review"
            # memory_test
            ref.delete()
            return f"'{label}': correct, fully learned"

        # incorrect
        if status == STATUS_UNLEARNED:
            ref.update({"status": STATUS_WRONG})
            return f"'{label}': incorrect, marked difficult"
        if status == STATUS_WRONG:
            return f"'{label}': incorrect, stays difficult"
        # memory_test
        ref.update({"status": STATUS_WRONG, "reviewed_at": None})
        return f"'{label}': incorrect, back to difficult"
