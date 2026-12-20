"""クイズ (MC + 自由回答) の Firestore リポジトリ。"""

from google.cloud import firestore

from dynamic_prompt.repo.base import (
    admin_session_summary,
    empty_score_result,
    empty_submit_result,
    new_quiz_slug,
    normalize_owner,
    stored_owner_matches,
)
from dynamic_prompt.repo.firestore_repo.support import _QUESTIONS, _SESSIONS, _next_id, _to_iso


class FirestoreQuizRepo:
    """クイズの Firestore リポジトリ (MC + 自由回答)。"""

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def _session_ref(self, session_id: int):
        return self._client.collection(_SESSIONS).document(str(session_id))

    def _questions(self, session_id: int) -> list[dict]:
        """セッションの問題を question_index 昇順で返す (生ドキュメント dict)。"""
        snaps = (
            self._session_ref(session_id).collection(_QUESTIONS).order_by("question_index").stream()
        )
        return [s.to_dict() for s in snaps]

    def create_session(
        self,
        lang: str,
        title: str,
        questions: list[dict],
        slug: str | None = None,
        owner: str = "",
    ) -> int:
        """クイズセッション (MC / free 混在可) を保存し、セッションIDを返す。

        文書 ID は ``str(session_id)`` のまま。``slug`` は別フィールドで、全表一意のまま。
        """
        owner = normalize_owner(owner)
        session_id = _next_id(self._client, _SESSIONS)
        session_ref = self._session_ref(session_id)
        batch = self._client.batch()
        batch.set(
            session_ref,
            {
                "id": session_id,
                "lang": lang,
                "title": title,
                "slug": slug or new_quiz_slug(),
                "owner": owner,
                "created_at": firestore.SERVER_TIMESTAMP,
                "submitted_at": None,
                "scored_at": None,
            },
        )
        for i, q in enumerate(questions):
            qtype = q.get("question_type", "mc")
            qref = session_ref.collection(_QUESTIONS).document(str(i))
            if qtype == "free":
                batch.set(
                    qref,
                    {
                        "question_index": i,
                        "question_text": q["question"],
                        "question_type": "free",
                        "model_answer": q.get("model_answer", ""),
                        "choices": [],
                        "correct_index": 0,
                        "user_answer": None,
                        "is_correct": None,
                        "user_answer_text": None,
                    },
                )
            else:
                batch.set(
                    qref,
                    {
                        "question_index": i,
                        "question_text": q["question"],
                        "question_type": "mc",
                        "choices": list(q["choices"]),
                        "correct_index": q["correct_index"],
                        "user_answer": None,
                        "is_correct": None,
                        "model_answer": None,
                        "user_answer_text": None,
                    },
                )
        batch.commit()
        return session_id

    def _session_for_owner(self, session_id: int, owner: str) -> dict | None:
        snap = self._session_ref(session_id).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        if not stored_owner_matches(data.get("owner"), owner):
            return None
        return data

    def submit_answers(self, session_id: int, answers: list, owner: str = "") -> dict:
        """回答を保存・採点し、結果 dict を返す。

        MC は即時採点、free はテキストを保存して未採点のまま残す。
        ``answers`` の各要素は MC なら int、free なら str。所有者が違えば書かない。
        """
        owner = normalize_owner(owner)
        if self._session_for_owner(session_id, owner) is None:
            return empty_submit_result(session_id)
        session_ref = self._session_ref(session_id)
        question_snaps = list(
            session_ref.collection(_QUESTIONS).order_by("question_index").stream()
        )

        correct_count = 0
        mc_total = 0
        has_free = False
        details = []
        batch = self._client.batch()
        for snap, user_ans in zip(question_snaps, answers, strict=False):
            q = snap.to_dict()
            if q.get("question_type") == "free":
                has_free = True
                batch.update(snap.reference, {"user_answer_text": str(user_ans)})
                details.append(
                    {
                        "question_index": q["question_index"],
                        "question_text": q["question_text"],
                        "question_type": "free",
                        "user_answer_text": str(user_ans),
                        "model_answer": q.get("model_answer") or "",
                        "is_correct": None,
                    }
                )
            else:
                mc_total += 1
                user_ans_int = int(user_ans)
                is_correct = 1 if user_ans_int == q["correct_index"] else 0
                correct_count += is_correct
                batch.update(
                    snap.reference,
                    {"user_answer": user_ans_int, "is_correct": bool(is_correct)},
                )
                details.append(
                    {
                        "question_index": q["question_index"],
                        "question_text": q["question_text"],
                        "question_type": "mc",
                        "choices": list(q["choices"]),
                        "correct_index": q["correct_index"],
                        "user_answer": user_ans_int,
                        "is_correct": bool(is_correct),
                    }
                )

        batch.update(session_ref, {"submitted_at": firestore.SERVER_TIMESTAMP})
        batch.commit()

        return {
            "session_id": session_id,
            "correct_count": correct_count,
            "total_count": len(question_snaps),
            "mc_total": mc_total,
            "has_free": has_free,
            "details": details,
        }

    def _session_payload(self, session: dict) -> dict:
        sid = session["id"]
        result_questions = []
        for q in self._questions(sid):
            qtype = q.get("question_type") or "mc"
            if qtype == "free":
                result_questions.append({"question": q["question_text"], "question_type": "free"})
            else:
                result_questions.append(
                    {
                        "question": q["question_text"],
                        "question_type": "mc",
                        "choices": list(q["choices"]),
                        "correct_index": q["correct_index"],
                    }
                )
        return {
            "session_id": sid,
            "lang": session["lang"],
            "title": session["title"],
            "slug": session.get("slug") or "",
            "questions": result_questions,
        }

    def get_pending(self, owner: str = "") -> dict | None:
        """未回答の最新クイズを返す。なければ None。所有者は Python で絞る。"""
        owner = normalize_owner(owner)
        query = self._client.collection(_SESSIONS).where(
            filter=firestore.FieldFilter("submitted_at", "==", None)
        )
        pending = [
            d
            for d in (s.to_dict() or {} for s in query.stream())
            if stored_owner_matches(d.get("owner"), owner)
        ]
        if not pending:
            return None
        # created_at 降順で最新を選ぶ (None は最古扱い)。
        pending.sort(key=lambda d: (d.get("created_at") is not None, d.get("created_at")))
        return self._session_payload(pending[-1])

    def session_slug(self, session_id: int, owner: str = "") -> str | None:
        """セッションのスラッグ。文書が無いか所有者が違えば None。"""
        data = self._session_for_owner(session_id, normalize_owner(owner))
        if data is None:
            return None
        slug = data.get("slug")
        return slug or None

    def slug_owner(self, slug: str) -> str | None:
        """スラッグの単一フィールド等価で 1 件読み、所有者を返す。欠測なら None。"""
        if not slug:
            return None
        snaps = list(
            self._client.collection(_SESSIONS)
            .where(filter=firestore.FieldFilter("slug", "==", slug))
            .limit(1)
            .stream()
        )
        if not snaps:
            return None
        owner = (snaps[0].to_dict() or {}).get("owner")
        if not isinstance(owner, str):
            return None
        return normalize_owner(owner)

    def get_by_slug(self, slug: str, owner: str = "") -> dict | None:
        """スラッグの単一フィールド等価で 1 件返す。文書 ID は整数のまま。

        所有者は読んだあと Python で見る。複合インデックスは足さない。
        """
        if not slug:
            return None
        owner = normalize_owner(owner)
        snaps = list(
            self._client.collection(_SESSIONS)
            .where(filter=firestore.FieldFilter("slug", "==", slug))
            .limit(1)
            .stream()
        )
        if not snaps:
            return None
        data = snaps[0].to_dict()
        if not data or not stored_owner_matches(data.get("owner"), owner):
            return None
        return self._session_payload(data)

    def backfill_missing_slugs(self) -> int:
        """スラッグの無いセッション文書へだけスラッグを書く。"""
        written = 0
        for snap in self._client.collection(_SESSIONS).stream():
            data = snap.to_dict() or {}
            if data.get("slug"):
                continue
            snap.reference.update({"slug": new_quiz_slug()})
            written += 1
        return written

    def get_recent_results(self, lang: str, limit: int = 5, owner: str = "") -> list[dict]:
        """直近の完了済みクイズ結果を返す。所有者は Python で絞る。"""
        owner = normalize_owner(owner)
        query = self._client.collection(_SESSIONS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        sessions = [
            d
            for d in (s.to_dict() or {} for s in query.stream())
            if d.get("submitted_at") is not None and stored_owner_matches(d.get("owner"), owner)
        ]
        sessions.sort(key=lambda d: d["submitted_at"], reverse=True)
        sessions = sessions[:limit]

        results = []
        for s in sessions:
            questions = self._questions(s["id"])
            correct_count = sum(1 for q in questions if q.get("is_correct"))
            q_details = []
            for q in questions:
                qtype = q.get("question_type") or "mc"
                is_correct = q.get("is_correct")
                if qtype == "free":
                    q_details.append(
                        {
                            "index": q["question_index"],
                            "question_text": q["question_text"],
                            "question_type": "free",
                            "model_answer": q.get("model_answer") or "",
                            "user_answer_text": q.get("user_answer_text") or "",
                            "is_correct": bool(is_correct) if is_correct is not None else None,
                        }
                    )
                else:
                    choices = list(q["choices"])
                    user_answer = q.get("user_answer")
                    q_details.append(
                        {
                            "index": q["question_index"],
                            "question_text": q["question_text"],
                            "question_type": "mc",
                            "correct_choice": choices[q["correct_index"]],
                            "user_choice": (
                                choices[user_answer] if user_answer is not None else "(未回答)"
                            ),
                            "is_correct": bool(is_correct),
                        }
                    )
            results.append(
                {
                    "session_id": s["id"],
                    "title": s["title"],
                    "submitted_at": _to_iso(s.get("submitted_at")),
                    "scored_at": _to_iso(s.get("scored_at")),
                    "correct_count": correct_count,
                    "total_count": len(questions),
                    "questions": q_details,
                }
            )
        return results

    def get_unscored(self, lang: str, limit: int = 5, owner: str = "") -> list[dict]:
        """提出済みだが未採点の自由回答クイズを返す。所有者は Python で絞る。"""
        owner = normalize_owner(owner)
        query = self._client.collection(_SESSIONS).where(
            filter=firestore.FieldFilter("lang", "==", lang)
        )
        candidates = [
            d
            for d in (s.to_dict() or {} for s in query.stream())
            if d.get("submitted_at") is not None
            and d.get("scored_at") is None
            and stored_owner_matches(d.get("owner"), owner)
        ]
        candidates.sort(key=lambda d: d["submitted_at"], reverse=True)

        results = []
        for s in candidates:
            free_questions = [
                q
                for q in self._questions(s["id"])
                if (q.get("question_type") or "mc") == "free"
                and q.get("user_answer_text") is not None
            ]
            if not free_questions:
                continue
            results.append(
                {
                    "session_id": s["id"],
                    "title": s["title"],
                    "submitted_at": _to_iso(s.get("submitted_at")),
                    "questions": [
                        {
                            "question_index": q["question_index"],
                            "question_text": q["question_text"],
                            "model_answer": q.get("model_answer") or "",
                            "user_answer_text": q.get("user_answer_text") or "",
                            "is_correct": bool(q["is_correct"])
                            if q.get("is_correct") is not None
                            else None,
                        }
                        for q in free_questions
                    ],
                }
            )
            if len(results) >= limit:
                break
        return results

    def score_free_answers(self, session_id: int, scores: list[dict], owner: str = "") -> dict:
        """自由回答の採点結果を保存する。

        ``scores`` は ``[{"question_index": 0, "is_correct": True}, ...]`` 形式。
        所有者が違えば書かない。
        """
        owner = normalize_owner(owner)
        if self._session_for_owner(session_id, owner) is None:
            return empty_score_result(session_id)
        session_ref = self._session_ref(session_id)
        correct_count = 0
        batch = self._client.batch()
        for s in scores:
            is_correct = bool(s["is_correct"])
            correct_count += 1 if is_correct else 0
            qref = session_ref.collection(_QUESTIONS).document(str(s["question_index"]))
            batch.update(qref, {"is_correct": is_correct})
        batch.update(session_ref, {"scored_at": firestore.SERVER_TIMESTAMP})
        batch.commit()
        return {
            "session_id": session_id,
            "scored_count": len(scores),
            "correct_count": correct_count,
        }

    def list_session_summaries(self) -> list[dict]:
        """管理画面向け。問題サブコレクションは読まない。"""
        summaries = []
        for snap in self._client.collection(_SESSIONS).stream():
            data = snap.to_dict() or {}
            session_id = data.get("id", snap.id)
            summaries.append(
                admin_session_summary(
                    id=int(session_id),
                    lang=data.get("lang") or "",
                    title=data.get("title") or "",
                    slug=data.get("slug") or "",
                    created_at=_to_iso(data.get("created_at")),
                    owner=data.get("owner") or "",
                )
            )
        return summaries
