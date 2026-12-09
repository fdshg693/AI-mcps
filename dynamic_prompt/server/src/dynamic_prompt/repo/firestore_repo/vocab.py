"""単語・復習プールの Firestore リポジトリ。"""

import logging
import random
from datetime import datetime, timedelta, timezone

from google.cloud import firestore

from dynamic_prompt.repo.base import (
    STATUS_MEMORY_TEST,
    STATUS_UNLEARNED,
    STATUS_WRONG,
    admin_vocab_row,
    admin_vocab_updates,
    normalize_owner,
    stored_owner_matches,
)
from dynamic_prompt.repo.firestore_repo.support import _WORDS, _doc_part, _to_iso

logger = logging.getLogger(__name__)


def _word_doc_id(owner: str, lang: str, word: str) -> str:
    """所有者を含む文書 ID。旧 ``{lang}__{word}`` とは別文書になる。"""
    return f"v2__{_doc_part(owner)}__{_doc_part(lang)}__{_doc_part(word)}"


class FirestoreVocabRepo:
    """単語・復習プールの Firestore リポジトリ。"""

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def init(self) -> None:
        # Firestore はスキーマレス。接続確認のみ。
        logger.info("Firestore backend initialized (project=%s)", self._client.project)

    def save_words(
        self, lang: str, words: list[str], context: str = "", owner: str = ""
    ) -> list[str]:
        """単語を保存し、保存された (正規化済み) 単語のリストを返す。

        既存の単語はコンテキストのみ更新し、ステータス・created_at は保持する。
        同じ所有者の新しい文書 ID だけを書く。旧 ``{lang}__{word}`` は上書きしない。
        """
        owner = normalize_owner(owner)
        ctx = context.strip()
        saved: list[str] = []
        for word in words:
            w = word.strip().lower()
            if not w:
                continue
            ref = self._client.collection(_WORDS).document(_word_doc_id(owner, lang, w))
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
                        "owner": owner,
                    }
                )
            saved.append(w)
        return saved

    def get_review_pool(
        self, lang: str, limit: int, memory_test_period_hours: int, owner: str = ""
    ) -> list[dict]:
        """復習対象の単語をランダムに返す。

        ``unlearned`` / ``wrong`` は常に対象。``memory_test`` は ``reviewed_at`` から
        ``memory_test_period_hours`` 時間経過したものだけ含める。各要素は
        ``word`` / ``context`` / ``status``。所有者は ``owner`` だけ。
        言語の単一フィールドで読み、所有者は Python で絞る。複合インデックスは足さない。
        """
        owner = normalize_owner(owner)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=memory_test_period_hours)
        query = self._client.collection(_WORDS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        pool: list[dict] = []
        for snap in query.stream():
            d = snap.to_dict() or {}
            if not stored_owner_matches(d.get("owner"), owner):
                continue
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

    def list_for_admin(self) -> list[dict]:
        """管理画面向けの全件。文書 ID をそのまま ``id`` にする。絞り込みはしない。"""
        return [self._admin_view(snap) for snap in self._client.collection(_WORDS).stream()]

    def update_for_admin(self, word_id: str, changes: dict) -> dict | None:
        """``status`` と ``context`` だけを更新する。``created_at`` と ``reviewed_at`` は触らない。"""
        ref = self._client.collection(_WORDS).document(word_id)
        snap = ref.get()
        if not snap.exists:
            return None
        updates = admin_vocab_updates(changes)
        if updates:
            ref.update(updates)
            snap = ref.get()
        return self._admin_view(snap)

    def delete_for_admin(self, word_id: str) -> bool:
        """文書 ID の1件を消す。消したら True。"""
        ref = self._client.collection(_WORDS).document(word_id)
        snap = ref.get()
        if not snap.exists:
            return False
        ref.delete()
        return True

    def _admin_view(self, snap) -> dict:
        data = snap.to_dict() or {}
        return admin_vocab_row(
            id=snap.id,
            lang=data.get("lang") or "",
            word=data.get("word") or "",
            context=data.get("context"),
            status=data.get("status") or "",
            reviewed_at=_to_iso(data.get("reviewed_at")),
            created_at=_to_iso(data.get("created_at")),
            owner=data.get("owner") or "",
        )

    def process_answers(
        self, lang: str, correct: list[str], incorrect: list[str], owner: str = ""
    ) -> list[str]:
        """正答・誤答にステータス遷移を適用し、結果メッセージのリストを返す。"""
        owner = normalize_owner(owner)
        results: list[str] = []
        for w in correct:
            results.append(self._process_answer(lang, w, True, owner))
        for w in incorrect:
            results.append(self._process_answer(lang, w, False, owner))
        return results

    def _process_answer(self, lang: str, word: str, is_correct: bool, owner: str) -> str:
        w = word.strip().lower()
        label = word.strip()
        ref = self._client.collection(_WORDS).document(_word_doc_id(owner, lang, w))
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
