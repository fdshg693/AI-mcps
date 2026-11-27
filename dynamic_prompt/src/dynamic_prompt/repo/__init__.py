"""リポジトリ層のエントリポイント。

``init_repo()`` でバックエンドを選択して初期化し、``get_repo()`` でシングルトンの
``RepoBundle`` を取得する。呼び出し側 (tools / quiz_server / main) はこの2関数だけを
使い、具体的なバックエンド実装には依存しない。
"""

import os

from dynamic_prompt.repo.base import (
    QuizAccessRepo,
    QuizRepo,
    RepoBundle,
    TopicRepo,
    VocabRepo,
)

__all__ = [
    "QuizAccessRepo",
    "QuizRepo",
    "RepoBundle",
    "TopicRepo",
    "VocabRepo",
    "build_firestore_repo",
    "init_repo",
    "get_repo",
]

_repo: RepoBundle | None = None


def build_firestore_repo(project: str | None = None) -> RepoBundle:
    """Firestore バックエンドの ``RepoBundle`` を構築する。

    ``project`` 未指定時は環境変数 ``GOOGLE_CLOUD_PROJECT`` から取得する。
    ``FIRESTORE_EMULATOR_HOST`` がセットされていれば自動的にエミュレータへ接続する
    (google-cloud-firestore SDK の標準挙動)。
    """
    from google.cloud import firestore

    from dynamic_prompt.repo.firestore_repo.gate import FirestoreQuizAccessRepo
    from dynamic_prompt.repo.firestore_repo.quiz import FirestoreQuizRepo
    from dynamic_prompt.repo.firestore_repo.topic import FirestoreTopicRepo
    from dynamic_prompt.repo.firestore_repo.vocab import FirestoreVocabRepo

    if project is None:
        project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    client = firestore.Client(project=project)
    return RepoBundle(
        vocab=FirestoreVocabRepo(client),
        quiz=FirestoreQuizRepo(client),
        topic=FirestoreTopicRepo(client),
        gate=FirestoreQuizAccessRepo(client),
    )


def init_repo(backend: str | None = None) -> RepoBundle:
    """バックエンドを初期化してシングルトンに設定する。

    ``backend`` 未指定時は環境変数 ``DATA_BACKEND`` (既定 ``"sqlite"``) を参照する。
    """
    global _repo
    if backend is None:
        backend = os.environ.get("DATA_BACKEND", "sqlite")

    if backend == "sqlite":
        from dynamic_prompt.repo.sqlite_repo import build_sqlite_repo

        _repo = build_sqlite_repo()
    elif backend == "firestore":
        _repo = build_firestore_repo()
    else:
        raise ValueError(f"unknown backend: {backend}")

    _repo.vocab.init()  # マイグレーション / 接続確認等
    if backend == "firestore":
        # 移行スクリプトは既存文書を上書きするため触らない。欠けているスラッグだけ埋める。
        _repo.quiz.backfill_missing_slugs()
    return _repo


def get_repo() -> RepoBundle:
    """初期化済みの ``RepoBundle`` を返す。未初期化なら自動で SQLite を初期化する。"""
    if _repo is None:
        return init_repo()
    return _repo
