"""クイズ入口の Firestore 実装。資格情報は所有者ごとに 1 文書。失敗回数の加算はトランザクション。"""

from collections.abc import Callable

from google.cloud import firestore

from dynamic_prompt.repo.base import (
    GateCredential,
    TempKey,
    admin_temp_key_view,
    normalize_owner,
)
from dynamic_prompt.repo.firestore_repo.support import _GATE, _TEMP_KEYS, _gate_doc_id, _next_id


def _credential_from_dict(data: dict | None, owner: str) -> GateCredential:
    if not data:
        return GateCredential(
            password_hash=None,
            generation=0,
            updated_at=None,
            failure_count=0,
            locked_until=None,
            owner=owner,
        )
    return GateCredential(
        password_hash=data.get("password_hash") or None,
        generation=int(data.get("generation") or 0),
        updated_at=data.get("updated_at"),
        failure_count=int(data.get("failure_count") or 0),
        locked_until=data.get("locked_until"),
        owner=owner,
    )


def _credential_to_dict(cred: GateCredential) -> dict:
    return {
        "owner": cred.owner,
        "password_hash": cred.password_hash,
        "generation": cred.generation,
        "updated_at": cred.updated_at,
        "failure_count": cred.failure_count,
        "locked_until": cred.locked_until,
    }


def _temp_key_from_dict(data: dict) -> TempKey:
    return TempKey(
        id=int(data["id"]),
        key_hash=data["key_hash"],
        slug=data["slug"],
        session_id=int(data["session_id"]),
        expires_at=data["expires_at"],
        revoked_at=data.get("revoked_at"),
    )


class FirestoreQuizAccessRepo:
    """資格情報は ``quiz_gate/{_gate_doc_id(owner)}``。一時キーは別コレクション。

    旧 ``quiz_gate/credential`` は所有者を持たないので、誰の資格情報としても読まない。
    失敗回数の加算はトランザクション。一時キーの取得は ``slug`` の単一等価だけ。
    """

    def __init__(self, client: firestore.Client) -> None:
        self._client = client

    def _credential_ref(self, owner: str):
        return self._client.collection(_GATE).document(_gate_doc_id(owner))

    def get_credential(self, owner: str = "") -> GateCredential:
        owner = normalize_owner(owner)
        snap = self._credential_ref(owner).get()
        if not snap.exists:
            return _credential_from_dict(None, owner)
        return _credential_from_dict(snap.to_dict(), owner)

    def list_credentials(self) -> list[GateCredential]:
        creds = []
        for snap in self._client.collection(_GATE).stream():
            data = snap.to_dict() or {}
            owner = data.get("owner")
            if not isinstance(owner, str) or snap.id != _gate_doc_id(owner):
                continue
            creds.append(_credential_from_dict(data, owner))
        creds.sort(key=lambda cred: cred.owner)
        return creds

    def set_password_hash(self, password_hash: str, now: str, owner: str = "") -> GateCredential:
        def mutate(current: GateCredential) -> GateCredential:
            return GateCredential(
                password_hash=password_hash,
                generation=current.generation + 1,
                updated_at=now,
                failure_count=0,
                locked_until=None,
                owner=current.owner,
            )

        return self._write_credential(owner, mutate)

    def revoke_password(self, now: str, owner: str = "") -> GateCredential:
        def mutate(current: GateCredential) -> GateCredential:
            return GateCredential(
                password_hash=None,
                generation=current.generation + 1,
                updated_at=now,
                failure_count=0,
                locked_until=None,
                owner=current.owner,
            )

        return self._write_credential(owner, mutate)

    def record_failure(
        self, lock_for: Callable[[int], str | None], owner: str = ""
    ) -> GateCredential:
        def mutate(current: GateCredential) -> GateCredential:
            count = current.failure_count + 1
            return GateCredential(
                password_hash=current.password_hash,
                generation=current.generation,
                updated_at=current.updated_at,
                failure_count=count,
                locked_until=lock_for(count),
                owner=current.owner,
            )

        return self._write_credential(owner, mutate)

    def clear_failures(self, owner: str = "") -> GateCredential:
        def mutate(current: GateCredential) -> GateCredential:
            return GateCredential(
                password_hash=current.password_hash,
                generation=current.generation,
                updated_at=current.updated_at,
                failure_count=0,
                locked_until=None,
                owner=current.owner,
            )

        return self._write_credential(owner, mutate)

    def add_temp_key(
        self,
        *,
        key_hash: str,
        slug: str,
        session_id: int,
        expires_at: str,
        created_at: str,
    ) -> TempKey:
        key_id = _next_id(self._client, _TEMP_KEYS)
        data = {
            "id": key_id,
            "key_hash": key_hash,
            "slug": slug,
            "session_id": session_id,
            "expires_at": expires_at,
            "revoked_at": None,
            "created_at": created_at,
        }
        self._client.collection(_TEMP_KEYS).document(str(key_id)).set(data)
        return _temp_key_from_dict(data)

    def keys_for_slug(self, slug: str) -> list[TempKey]:
        query = self._client.collection(_TEMP_KEYS).where(
            filter=firestore.FieldFilter("slug", "==", slug)
        )
        return [_temp_key_from_dict(snap.to_dict() or {}) for snap in query.stream()]

    def revoke_keys_for_slug(self, slug: str, now: str) -> int:
        keys = [key for key in self.keys_for_slug(slug) if key.revoked_at is None]
        if not keys:
            return 0
        batch = self._client.batch()
        for key in keys:
            ref = self._client.collection(_TEMP_KEYS).document(str(key.id))
            batch.update(ref, {"revoked_at": now})
        batch.commit()
        return len(keys)

    def list_temp_key_views(self) -> list[dict]:
        """全件の公開ビュー。``key_hash`` はコピーしない。"""
        views = []
        for snap in self._client.collection(_TEMP_KEYS).stream():
            data = snap.to_dict() or {}
            views.append(
                admin_temp_key_view(
                    slug=data.get("slug") or "",
                    expires_at=data.get("expires_at"),
                    revoked_at=data.get("revoked_at"),
                )
            )
        return views

    def _write_credential(
        self, owner: str, mutate: Callable[[GateCredential], GateCredential]
    ) -> GateCredential:
        owner = normalize_owner(owner)
        ref = self._credential_ref(owner)
        transaction = self._client.transaction()

        @firestore.transactional
        def _apply(txn) -> dict:
            snap = ref.get(transaction=txn)
            current = _credential_from_dict(snap.to_dict() if snap.exists else None, owner)
            updated = mutate(current)
            payload = _credential_to_dict(updated)
            txn.set(ref, payload)
            return payload

        return _credential_from_dict(_apply(transaction), owner)
