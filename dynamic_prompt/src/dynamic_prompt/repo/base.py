"""リポジトリ層のインタフェース定義。

データアクセスを Protocol で抽象化し、後続の Firestore 移行リスクを下げる。
シグネチャは既存 SQLite 実装 (``sqlite_repo.py`) の戻り値形式に合わせてある。
"""

import secrets
from dataclasses import dataclass
from collections.abc import Callable
from typing import Protocol, runtime_checkable

# 語彙ステータス。sqlite と firestore とツールが同じ3文字列を使う。
STATUS_UNLEARNED = "unlearned"
STATUS_WRONG = "wrong"
STATUS_MEMORY_TEST = "memory_test"


def new_quiz_slug() -> str:
    """URL-safe な 128bit 乱数。セッション ID とは別の公開 URL 用スラッグ。"""
    return secrets.token_urlsafe(16)


@runtime_checkable
class VocabRepo(Protocol):
    """単語と復習プールへのアクセス。"""

    def init(self) -> None:
        """スキーマ作成・マイグレーション等の初期化。"""
        ...

    def save_words(self, lang: str, words: list[str], context: str = "") -> list[str]:
        """単語を保存し、保存された (正規化済み) 単語のリストを返す。"""
        ...

    def get_review_pool(self, lang: str, limit: int, memory_test_period_hours: int) -> list[dict]:
        """復習対象の単語 (``word`` / ``context`` / ``status``) をランダムに返す。"""
        ...

    def process_answers(self, lang: str, correct: list[str], incorrect: list[str]) -> list[str]:
        """正答・誤答にステータス遷移を適用し、結果メッセージのリストを返す。"""
        ...


@runtime_checkable
class QuizRepo(Protocol):
    """クイズセッション・問題・採点へのアクセス。"""

    def create_session(
        self, lang: str, title: str, questions: list[dict], slug: str | None = None
    ) -> int:
        """クイズセッション (MC / free 混在可) を保存し、セッションIDを返す。

        ``slug`` を省略すると URL-safe な 128bit 乱数を付ける。
        """
        ...

    def submit_answers(self, session_id: int, answers: list) -> dict:
        """回答を保存・採点し、結果 dict を返す。"""
        ...

    def get_pending(self) -> dict | None:
        """未回答の最新クイズを返す。なければ None。"""
        ...

    def get_by_slug(self, slug: str) -> dict | None:
        """スラッグでセッションを 1 件返す。形は ``get_pending`` と同じ。無ければ None。"""
        ...

    def session_slug(self, session_id: int) -> str | None:
        """セッションのスラッグ。無ければ None。"""
        ...

    def backfill_missing_slugs(self) -> int:
        """スラッグの無いセッションへスラッグを埋める。書いた件数を返す。

        SQLite はマイグレーションが担当するので 0。Firestore は初期化時に呼ぶ。
        """
        ...

    def get_recent_results(self, lang: str, limit: int = 5) -> list[dict]:
        """直近の完了済みクイズ結果を返す。"""
        ...

    def get_unscored(self, lang: str, limit: int = 5) -> list[dict]:
        """提出済みだが未採点の自由回答クイズを返す。"""
        ...

    def score_free_answers(self, session_id: int, scores: list[dict]) -> dict:
        """自由回答の採点結果を保存する。"""
        ...


@runtime_checkable
class TopicRepo(Protocol):
    """物語の話題へのアクセス。"""

    def save_topic(self, lang: str, topic: str, summary: str = "") -> int:
        """話題を保存し、IDを返す。"""
        ...

    def list_recent(self, lang: str, limit: int = 20) -> list[dict]:
        """直近の話題を新しい順に返す。"""
        ...


@dataclass(frozen=True)
class GateCredential:
    """クイズ入口の資格情報。平文のパスワードは持たない。

    未設定は ``generation == 0`` かつ ``password_hash is None``。
    失効は ``generation >= 1`` かつ ``password_hash is None``。
    """

    password_hash: str | None
    generation: int
    updated_at: str | None
    failure_count: int
    locked_until: str | None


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
    """資格情報・一時キー・失敗回数。時刻は UTC の ``YYYY-MM-DD HH:MM:SS``。"""

    def get_credential(self) -> GateCredential:
        """無ければ未設定（世代 0、ハッシュなし、失敗 0）を返す。"""
        ...

    def set_password_hash(self, password_hash: str, now: str) -> GateCredential:
        """ハッシュを書き、世代を 1 進め、失敗回数とロックを消す。"""
        ...

    def revoke_password(self, now: str) -> GateCredential:
        """ハッシュを消し、世代を 1 進める。失敗回数とロックも消す。"""
        ...

    def record_failure(self, lock_for: Callable[[int], str | None]) -> GateCredential:
        """失敗回数をトランザクションで 1 増やし、新しい回数からロック期限を書く。"""
        ...

    def clear_failures(self) -> GateCredential:
        """失敗回数とロック期限を消す。世代とハッシュは変えない。"""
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


@dataclass
class RepoBundle:
    """バックエンド非依存のリポジトリ束。"""

    vocab: VocabRepo
    quiz: QuizRepo
    topic: TopicRepo
    gate: QuizAccessRepo
