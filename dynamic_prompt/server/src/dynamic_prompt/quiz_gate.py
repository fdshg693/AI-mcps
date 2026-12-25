"""クイズ入口の照合、クッキー、期限、失敗回数と、slug からのクイズ取得。

ゲートの条件は ``TRANSPORT=http`` かつ ``DATA_BACKEND=firestore``。その内側では、
資格情報・クッキー・失敗回数・世代はクイズの所有者ごと。パスワードの無い所有者は
``closed`` で、``open`` にはならない。条件の外（stdio、SQLite）は ``open``。
期限とロックの段数はこのモジュールの定数で、プロンプト YAML には置かない。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.base import GateCredential, TempKey

logger = logging.getLogger(__name__)

# 会話に載ったリンクを、その日のうちは開き直せる長さ。
TEMP_KEY_TTL = timedelta(hours=24)
# パスワードを通った証。パスワード更新で世代が上がると、期限前でも無効になる。
COOKIE_TTL = timedelta(hours=12)
# 連続失敗 → ロック時間。閾値以上のいちばん長い段を使う。永続ロックにはしない。
LOCK_TIERS: tuple[tuple[int, timedelta], ...] = (
    (5, timedelta(minutes=1)),
    (10, timedelta(minutes=15)),
    (20, timedelta(hours=1)),
)

COOKIE_NAME = "quiz_gate"
TEMP_KEY_PARAM = "k"
_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_ts(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime(_TIMESTAMP_FORMAT)


def parse_ts(value: str) -> datetime:
    return datetime.strptime(value, _TIMESTAMP_FORMAT).replace(tzinfo=timezone.utc)


def cookie_secret() -> str:
    return os.environ.get("QUIZ_COOKIE_SECRET", "").strip()


def deployment_can_gate() -> bool:
    """公開 HTTP かつ Firestore のときだけゲートの対象にする。"""
    return os.environ.get("TRANSPORT") == "http" and os.environ.get("DATA_BACKEND") == "firestore"


def credential_state(cred: GateCredential) -> str:
    """``unset`` / ``active`` / ``revoked``。ハッシュそのものは返さない。"""
    if cred.password_hash:
        return "active"
    if cred.generation >= 1:
        return "revoked"
    return "unset"


def access_mode(owner: str = "", cred: GateCredential | None = None) -> str:
    """所有者のクイズの入口。``open`` / ``gated``（パスワードと一時キー）/ ``closed``。

    ゲート条件の外は所有者を見ずに ``open``。内側は、パスワードと署名鍵が揃えば
    ``gated``、どちらかが無ければ ``closed``（データを返さない）。
    """
    if not deployment_can_gate():
        return "open"
    cred = cred if cred is not None else get_repo().gate.get_credential(owner)
    if cred.password_hash and cookie_secret():
        return "gated"
    return "closed"


def warn_if_cookie_secret_missing() -> None:
    """署名できない状態でゲートを開けない。起動時に理由を出す。"""
    if not deployment_can_gate():
        return
    if cookie_secret():
        return
    if any(cred.password_hash for cred in get_repo().gate.list_credentials()):
        logger.warning(
            "QUIZ_COOKIE_SECRET is not set while a quiz password is configured; "
            "quiz data will not be served"
        )


def public_credential(cred: GateCredential) -> dict:
    """管理 API が返す資格情報。ハッシュと平文は含めない。"""
    return {
        "owner": cred.owner,
        "state": credential_state(cred),
        "generation": cred.generation,
        "updated_at": cred.updated_at,
        "failure_count": cred.failure_count,
        "locked_until": cred.locked_until,
    }


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N,
        _SCRYPT_R,
        _SCRYPT_P,
        _b64(salt),
        _b64(derived),
    )


def verify_password(password: str, stored: str | None) -> bool:
    if not stored or not password:
        return False
    parsed = _parse_password_hash(stored)
    if parsed is None:
        return False
    n, r, p, salt, expected = parsed
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(derived, expected)


def hash_temp_key(raw_key: str) -> str:
    """高エントロピーの乱数なので scrypt にはしない。照合は ``compare_digest``。"""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def new_temp_key_raw() -> str:
    return secrets.token_urlsafe(32)


def set_password(password: str, now: datetime | None = None, *, owner: str = "") -> GateCredential:
    moment = now or utcnow()
    return get_repo().gate.set_password_hash(
        hash_password(password), format_ts(moment), owner=owner
    )


def revoke_password(now: datetime | None = None, *, owner: str = "") -> GateCredential:
    moment = now or utcnow()
    return get_repo().gate.revoke_password(format_ts(moment), owner=owner)


def lock_deadline(failure_count: int, now: datetime) -> datetime | None:
    chosen: timedelta | None = None
    for threshold, duration in LOCK_TIERS:
        if failure_count >= threshold:
            chosen = duration
    if chosen is None:
        return None
    return now + chosen


def record_password_failure(now: datetime | None = None, *, owner: str = "") -> GateCredential:
    moment = now or utcnow()

    def lock_for(count: int) -> str | None:
        deadline = lock_deadline(count, moment)
        if deadline is None:
            return None
        return format_ts(deadline)

    return get_repo().gate.record_failure(lock_for, owner=owner)


def clear_failures(*, owner: str = "") -> GateCredential:
    return get_repo().gate.clear_failures(owner=owner)


def is_locked(cred: GateCredential, now: datetime) -> bool:
    if not cred.locked_until:
        return False
    return parse_ts(cred.locked_until) > now


def issue_temp_key(slug: str, session_id: int, now: datetime | None = None) -> tuple[str, str]:
    """生の一時キーと期限を返す。保存するのはハッシュだけ。"""
    moment = now or utcnow()
    raw_key = new_temp_key_raw()
    expires_at = format_ts(moment + TEMP_KEY_TTL)
    get_repo().gate.add_temp_key(
        key_hash=hash_temp_key(raw_key),
        slug=slug,
        session_id=session_id,
        expires_at=expires_at,
        created_at=format_ts(moment),
    )
    return raw_key, expires_at


def temp_key_is_live(key: TempKey, now: datetime) -> bool:
    if key.revoked_at:
        return False
    return parse_ts(key.expires_at) > now


def matching_live_key(slug: str, raw_key: str, now: datetime) -> TempKey | None:
    if not raw_key:
        return None
    digest = hash_temp_key(raw_key)
    for key in get_repo().gate.keys_for_slug(slug):
        if not temp_key_is_live(key, now):
            continue
        if hmac.compare_digest(key.key_hash, digest):
            return key
    return None


def slug_has_live_key(slug: str, now: datetime) -> bool:
    return any(temp_key_is_live(key, now) for key in get_repo().gate.keys_for_slug(slug))


def find_quiz_by_slug(slug: str) -> tuple[str, dict] | None:
    """スラッグのセッションと、その所有者。slug は全表で一意なので所有者を問わず引く。"""
    quiz_repo = get_repo().quiz
    owner = quiz_repo.slug_owner(slug)
    if owner is None:
        return None
    quiz = quiz_repo.get_by_slug(slug, owner)
    if not quiz:
        return None
    return owner, quiz


def seal_cookie(owner: str, generation: int, expires_at: datetime, secret: str) -> str:
    """所有者・世代・期限に署名する。所有者はドットを含まないよう base64url にする。"""
    owner_part = _b64(owner.encode("utf-8"))
    payload = f"{owner_part}.{generation}.{int(expires_at.timestamp())}"
    signature = hmac.new(
        secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{payload}.{signature}"


def open_cookie(token: str, secret: str, now: datetime) -> tuple[str, int] | None:
    """署名と期限内なら（所有者, 世代）を返す。改ざん・期限切れ・旧形式は None。"""
    if not token or not secret:
        return None
    payload, separator, signature = token.rpartition(".")
    if not separator or not payload or not signature:
        return None
    expected = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return None
    parts = payload.split(".")
    if len(parts) != 3:
        return None
    owner_part, generation_text, expiry_text = parts
    try:
        owner = _b64decode(owner_part).decode("utf-8")
        generation = int(generation_text)
        expiry = int(expiry_text)
    except (ValueError, TypeError, UnicodeDecodeError):
        return None
    if expiry <= int(now.timestamp()):
        return None
    return owner, generation


def cookie_matches(token: str | None, cred: GateCredential, now: datetime) -> bool:
    """この所有者の、この世代のパスワードを通った証か。ハッシュが無い失効状態は一致しない。"""
    if not cred.password_hash:
        return False
    opened = open_cookie(token or "", cookie_secret(), now)
    if opened is None:
        return False
    owner, generation = opened
    return owner == cred.owner and generation == cred.generation


def cookie_owner(token: str | None, now: datetime) -> str | None:
    """今も有効なクッキーの所有者。世代が古い・パスワードが無いなら None。"""
    opened = open_cookie(token or "", cookie_secret(), now)
    if opened is None:
        return None
    owner, _generation = opened
    cred = get_repo().gate.get_credential(owner)
    if not cookie_matches(token, cred, now):
        return None
    return cred.owner


def public_service_url() -> str:
    """クイズリンクに使う公開 URL。``SERVICE_URL``（未設定なら localhost:8080）から末尾の ``/`` を除く。"""
    return os.environ.get("SERVICE_URL", "http://localhost:8080").rstrip("/")


def quiz_url(base_url: str, slug: str, raw_key: str | None = None) -> str:
    """スラッグのクイズページの URL。``raw_key`` があれば一時キーをクエリに付ける。"""
    url = f"{base_url.rstrip('/')}/q/{slug}"
    if raw_key is None:
        return url
    return f"{url}?{TEMP_KEY_PARAM}={quote(raw_key, safe='')}"


def gated_quiz_url(base_url: str, slug: str, session_id: int, *, owner: str = "") -> str:
    """所有者がゲート中のときだけクエリに生の一時キーを載せる。それ以外はスラッグ URL のまま。"""
    if access_mode(owner) != "gated":
        return quiz_url(base_url, slug)
    raw_key, _expires = issue_temp_key(slug, session_id)
    return quiz_url(base_url, slug, raw_key)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _parse_password_hash(stored: str) -> tuple[int, int, int, bytes, bytes] | None:
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return None
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = _b64decode(parts[4])
        expected = _b64decode(parts[5])
    except (ValueError, TypeError):
        return None
    if n < 2 or r < 1 or p < 1 or not salt or not expected:
        return None
    return n, r, p, salt, expected
