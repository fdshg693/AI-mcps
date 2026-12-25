"""時刻変換、整数 ID の採番、コレクション名。

書き込みの時刻は ``SERVER_TIMESTAMP``。読み出しは ``_to_iso`` で UTC の
``YYYY-MM-DD HH:MM:SS`` にする。整数 ID は ``counters/{name}`` を
トランザクションで +1 する。移行は ``_set_counter`` で現在値を置く。
複合インデックスが要るクエリは足さない。
非同期版 ``AsyncClient`` は使わない。
"""

from datetime import datetime, timezone

from google.cloud import firestore

# コレクション名
_WORDS = "unknown_words"
_SESSIONS = "quiz_sessions"
_QUESTIONS = "questions"  # quiz_sessions/{id} のサブコレクション
_TOPICS = "story_topics"
_COUNTERS = "counters"
_GATE = "quiz_gate"
# 所有者ごとになる前の 1 文書。読まず、消しもしない。
_LEGACY_GATE_DOC = "credential"
_TEMP_KEYS = "quiz_temp_keys"


def _doc_part(value: str) -> str:
    """文書 ID の区切り ``__`` と ``/`` を部品の中に残さない。"""
    return value.replace("%", "%25").replace("/", "%2F").replace("__", "%5F%5F")


def _gate_doc_id(owner: str) -> str:
    """所有者ごとの資格情報の文書 ID。旧 ``credential`` とは衝突しない。"""
    return f"owner__{_doc_part(owner)}"


def _to_iso(value) -> str | None:
    """Firestore の Timestamp (tz-aware datetime) を ISO 8601 文字列へ変換する。

    ``None`` はそのまま ``None`` を返す。SQLite の ``datetime('now')`` 形式
    (``"YYYY-MM-DD HH:MM:SS"``) に近づけるため、UTC の秒精度・スペース区切りにする。
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _next_id(client: firestore.Client, name: str) -> int:
    """``counters/{name}`` をトランザクションで +1 し、新しい整数値を返す。

    SQLite の AUTOINCREMENT を模倣する。1 始まり。
    """
    ref = client.collection(_COUNTERS).document(name)
    transaction = client.transaction()

    @firestore.transactional
    def _incr(txn) -> int:
        snap = ref.get(transaction=txn)
        current = snap.to_dict().get("value", 0) if snap.exists else 0
        new_value = current + 1
        txn.set(ref, {"value": new_value})
        return new_value

    return _incr(transaction)


def _set_counter(client: firestore.Client, name: str, value: int) -> None:
    """``counters/{name}`` の現在値を ``value`` に置き換える。

    次の ``_next_id`` は ``value + 1`` を返す。移行で元の ID を保ったあとに使う。
    """
    client.collection(_COUNTERS).document(name).set({"value": value})
