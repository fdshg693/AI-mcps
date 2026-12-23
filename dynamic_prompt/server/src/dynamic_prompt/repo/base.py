"""リポジトリ層のインタフェース定義。

データアクセスを Protocol で抽象化し、後続の Firestore 移行リスクを下げる。
シグネチャは既存 SQLite 実装 (``sqlite_repo.py`) の戻り値形式に合わせてある。
"""

import secrets
from dataclasses import dataclass
from collections.abc import Callable
from typing import Literal, Protocol, runtime_checkable

# 語彙ステータス。sqlite と firestore とツールが同じ3文字列を使う。
STATUS_UNLEARNED = "unlearned"
STATUS_WRONG = "wrong"
STATUS_MEMORY_TEST = "memory_test"
VOCAB_STATUSES = frozenset({STATUS_UNLEARNED, STATUS_WRONG, STATUS_MEMORY_TEST})


@dataclass(frozen=True)
class VocabTransition:
    """回答 1 件に対して語彙へ行う操作と、結果メッセージの末尾。"""

    action: Literal["delete", "update", "stay"]
    outcome: str
    status: str | None = None
    reviewed_at: Literal["unchanged", "now", "clear"] = "unchanged"


def vocab_transition(status: object, is_correct: bool) -> VocabTransition:
    """今の status と正誤から遷移を決める。

    unlearned と wrong 以外の status は memory_test として扱う。
    """
    if is_correct:
        if status == STATUS_UNLEARNED:
            return VocabTransition("delete", "correct, removed")
        if status == STATUS_WRONG:
            return VocabTransition("update", "correct, moved to review", STATUS_MEMORY_TEST, "now")
        return VocabTransition("delete", "correct, fully learned")

    if status == STATUS_UNLEARNED:
        return VocabTransition("update", "incorrect, marked difficult", STATUS_WRONG)
    if status == STATUS_WRONG:
        return VocabTransition("stay", "incorrect, stays difficult")
    return VocabTransition("update", "incorrect, back to difficult", STATUS_WRONG, "clear")


def normalize_owner(owner: str) -> str:
    """所有者メール。空文字は、メールの無いプロセスの唯一の利用者。比較は小文字。"""
    return owner.strip().lower()


def stored_owner_matches(stored: object, owner: str) -> bool:
    """保存済みの所有者と一致するか。フィールド欠測は空文字と一致させない。"""
    if not isinstance(stored, str):
        return False
    return normalize_owner(stored) == normalize_owner(owner)


def normalize_word(word: str) -> str:
    """語彙の単語を、保存と検索のキーにする形へ正規化する。前後の空白を除いて小文字にする。"""
    return word.strip().lower()


def empty_submit_result(session_id: int) -> dict:
    """所有者不一致などで採点しなかったときの提出結果。"""
    return {
        "session_id": session_id,
        "correct_count": 0,
        "total_count": 0,
        "mc_total": 0,
        "has_free": False,
        "details": [],
    }


def empty_score_result(session_id: int) -> dict:
    """所有者不一致などで採点を書かなかったときの結果。"""
    return {"session_id": session_id, "scored_count": 0, "correct_count": 0}


def admin_vocab_updates(changes: dict) -> dict:
    """管理画面の patch から書いてよい列だけを取り出す。空文字の context は NULL。"""
    updates: dict = {}
    if "status" in changes:
        updates["status"] = changes["status"]
    if "context" in changes:
        context = changes["context"]
        updates["context"] = None if context is None or context == "" else context
    return updates


def admin_vocab_row(
    *,
    id: str,
    lang: str,
    word: str,
    context: str | None,
    status: str,
    reviewed_at: str | None,
    created_at: str | None,
    owner: str,
) -> dict:
    """管理画面向けの語彙1件。秘密や学習用の列は持たない。所有者は絞りに使わない。"""
    if not isinstance(context, str) or context == "":
        context = None
    return {
        "id": id,
        "lang": lang or "",
        "word": word or "",
        "context": context,
        "status": status or "",
        "reviewed_at": reviewed_at or None,
        "created_at": created_at or None,
        "owner": owner or "",
    }


def admin_session_summary(
    *,
    id: int,
    lang: str,
    title: str,
    slug: str | None,
    created_at: str | None,
    owner: str,
) -> dict:
    """管理画面向けのセッション要約。問題本文と正答は持たない。所有者は絞りに使わない。"""
    return {
        "id": int(id),
        "lang": lang or "",
        "title": title or "",
        "slug": slug or "",
        "created_at": created_at or None,
        "owner": owner or "",
    }


def admin_temp_key_view(
    *,
    slug: str | None,
    expires_at: str | None,
    revoked_at: str | None,
) -> dict:
    """一時キーの公開ビュー。``revoked_at`` が空でないときだけ失効。ハッシュは持たない。"""
    revoked_text = "" if revoked_at is None else str(revoked_at).strip()
    return {
        "slug": slug or "",
        "expires_at": expires_at or None,
        "revoked": bool(revoked_text),
    }


def new_quiz_slug() -> str:
    """URL-safe な 128bit 乱数。セッション ID とは別の公開 URL 用スラッグ。"""
    return secrets.token_urlsafe(16)


@runtime_checkable
class VocabRepo(Protocol):
    """単語と復習プールへのアクセス。"""

    def init(self) -> None:
        """スキーマ作成・マイグレーション等の初期化。"""
        ...

    def save_words(
        self, lang: str, words: list[str], context: str = "", owner: str = ""
    ) -> list[str]:
        """単語を保存し、保存された (正規化済み) 単語のリストを返す。

        ``owner`` が空のときは、空の所有者の行だけを更新する。
        """
        ...

    def get_review_pool(
        self, lang: str, limit: int, memory_test_period_hours: int, owner: str = ""
    ) -> list[dict]:
        """復習対象の単語 (``word`` / ``context`` / ``status``) をランダムに返す。

        所有者は ``owner`` と一致する行だけ。
        """
        ...

    def process_answers(
        self, lang: str, correct: list[str], incorrect: list[str], owner: str = ""
    ) -> list[str]:
        """正答・誤答にステータス遷移を適用し、結果メッセージのリストを返す。

        所有者は ``owner`` と一致する行だけ。
        """
        ...

    def list_for_admin(self) -> list[dict]:
        """管理画面向けの全件。各要素は ``admin_vocab_row``。所有者では絞らない。

        ``id`` は不透明な文字列で、セッション ID のような整数ではない。
        """
        ...

    def update_for_admin(self, word_id: str, changes: dict) -> dict | None:
        """``status`` と ``context`` だけを更新し、更新後の1件を返す。無ければ None。

        ``created_at`` と ``reviewed_at`` は変えない。``context`` の空文字は NULL。
        """
        ...

    def delete_for_admin(self, word_id: str) -> bool:
        """管理用 id の1件を消す。消したら True、無ければ False。"""
        ...


@runtime_checkable
class QuizRepo(Protocol):
    """クイズセッション・問題・採点へのアクセス。"""

    def create_session(
        self,
        lang: str,
        title: str,
        questions: list[dict],
        slug: str | None = None,
        owner: str = "",
    ) -> int:
        """クイズセッション (MC / free 混在可) を保存し、セッションIDを返す。

        ``slug`` を省略すると URL-safe な 128bit 乱数を付ける。slug の一意は全表のまま。
        文書 ID と整数 ID も所有者では分けない。
        """
        ...

    def submit_answers(self, session_id: int, answers: list, owner: str = "") -> dict:
        """回答を保存・採点し、結果 dict を返す。所有者が違えば書かない。"""
        ...

    def get_pending(self, owner: str = "") -> dict | None:
        """未回答の最新クイズを返す。なければ None。所有者は ``owner`` だけ。"""
        ...

    def get_by_slug(self, slug: str, owner: str = "") -> dict | None:
        """スラッグでセッションを 1 件返す。形は ``get_pending`` と同じ。無ければ None。

        slug は全表で一意。所有者が違えば None。
        """
        ...

    def session_slug(self, session_id: int, owner: str = "") -> str | None:
        """セッションのスラッグ。無いか所有者が違えば None。"""
        ...

    def slug_owner(self, slug: str) -> str | None:
        """スラッグのセッションの所有者（小文字）。無いか所有者フィールドが欠測なら None。

        公開クイズの入口が、どの所有者のゲートで開くかを決めるためだけに使う。
        """
        ...

    def backfill_missing_slugs(self) -> int:
        """スラッグの無いセッションへスラッグを埋める。書いた件数を返す。

        SQLite はマイグレーションが担当するので 0。Firestore は初期化時に呼ぶ。
        """
        ...

    def get_recent_results(self, lang: str, limit: int = 5, owner: str = "") -> list[dict]:
        """直近の完了済みクイズ結果を返す。所有者は ``owner`` だけ。"""
        ...

    def get_unscored(self, lang: str, limit: int = 5, owner: str = "") -> list[dict]:
        """提出済みだが未採点の自由回答クイズを返す。所有者は ``owner`` だけ。"""
        ...

    def score_free_answers(self, session_id: int, scores: list[dict], owner: str = "") -> dict:
        """自由回答の採点結果を保存する。所有者が違えば書かない。"""
        ...

    def list_session_summaries(self) -> list[dict]:
        """管理画面向けのセッション要約。問題は読まず、``admin_session_summary`` を返す。

        所有者では絞らない。
        """
        ...


@runtime_checkable
class TopicRepo(Protocol):
    """物語の話題へのアクセス。"""

    def save_topic(self, lang: str, topic: str, summary: str = "", owner: str = "") -> int:
        """話題を保存し、IDを返す。一意制約は足さない。"""
        ...

    def list_recent(self, lang: str, limit: int = 20, owner: str = "") -> list[dict]:
        """直近の話題を新しい順に返す。所有者は ``owner`` だけ。"""
        ...


@dataclass(frozen=True)
class GateCredential:
    """所有者 1 人分のクイズ入口の資格情報。平文のパスワードは持たない。

    未設定は ``generation == 0`` かつ ``password_hash is None``。
    失効は ``generation >= 1`` かつ ``password_hash is None``。
    """

    password_hash: str | None
    generation: int
    updated_at: str | None
    failure_count: int
    locked_until: str | None
    owner: str = ""


@dataclass(frozen=True)
class TempKey:
    """一時キー。``key_hash`` だけを保存し、生値は持たない。"""

    id: int
    key_hash: str
    slug: str
    session_id: int
    expires_at: str
    revoked_at: str | None


@runtime_checkable
class QuizAccessRepo(Protocol):
    """資格情報・一時キー・失敗回数。時刻は UTC の ``YYYY-MM-DD HH:MM:SS``。

    資格情報は所有者ごとに 1 件。``owner`` は小文字に正規化して保存する。
    空文字は、メールの無いプロセスの唯一の利用者。一時キーは slug に付き、
    所有者は slug のセッションから引く。
    """

    def get_credential(self, owner: str = "") -> GateCredential:
        """無ければ未設定（世代 0、ハッシュなし、失敗 0）を返す。"""
        ...

    def set_password_hash(self, password_hash: str, now: str, owner: str = "") -> GateCredential:
        """ハッシュを書き、世代を 1 進め、失敗回数とロックを消す。"""
        ...

    def revoke_password(self, now: str, owner: str = "") -> GateCredential:
        """ハッシュを消し、世代を 1 進める。失敗回数とロックも消す。"""
        ...

    def record_failure(
        self, lock_for: Callable[[int], str | None], owner: str = ""
    ) -> GateCredential:
        """失敗回数をトランザクションで 1 増やし、新しい回数からロック期限を書く。"""
        ...

    def clear_failures(self, owner: str = "") -> GateCredential:
        """失敗回数とロック期限を消す。世代とハッシュは変えない。"""
        ...

    def list_credentials(self) -> list[GateCredential]:
        """保存済みの全所有者の資格情報。所有者の無い旧形式は含めない。"""
        ...

    def add_temp_key(
        self,
        *,
        key_hash: str,
        slug: str,
        session_id: int,
        expires_at: str,
        created_at: str,
    ) -> TempKey:
        """一時キーのハッシュを 1 件足す。"""
        ...

    def keys_for_slug(self, slug: str) -> list[TempKey]:
        """スラッグの一時キーを返す。期限切れと失効済みも含む。"""
        ...

    def revoke_keys_for_slug(self, slug: str, now: str) -> int:
        """そのスラッグの未失効キーをすべて止め、止めた件数を返す。"""
        ...

    def list_temp_key_views(self) -> list[dict]:
        """管理画面向けの一時キー。各要素は ``admin_temp_key_view``。``key_hash`` は含めない。"""
        ...


@dataclass
class RepoBundle:
    """バックエンド非依存のリポジトリ束。"""

    vocab: VocabRepo
    quiz: QuizRepo
    topic: TopicRepo
    gate: QuizAccessRepo
