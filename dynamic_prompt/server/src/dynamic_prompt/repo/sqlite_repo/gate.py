"""クイズ入口の SQLite 実装。資格情報は所有者ごとに 1 行。失敗回数の加算は即時トランザクション。"""

from collections.abc import Callable

from dynamic_prompt.repo.base import (
    GateCredential,
    TempKey,
    admin_temp_key_view,
    normalize_owner,
)
from dynamic_prompt.repo.sqlite_repo.connection import _connect_db

_CREDENTIAL_COLUMNS = "owner, password_hash, generation, updated_at, failure_count, locked_until"


def _credential_from_row(row, owner: str) -> GateCredential:
    if row is None:
        return GateCredential(
            password_hash=None,
            generation=0,
            updated_at=None,
            failure_count=0,
            locked_until=None,
            owner=owner,
        )
    return GateCredential(
        password_hash=row["password_hash"],
        generation=int(row["generation"] or 0),
        updated_at=row["updated_at"],
        failure_count=int(row["failure_count"] or 0),
        locked_until=row["locked_until"],
        owner=row["owner"],
    )


def _temp_key_from_row(row) -> TempKey:
    return TempKey(
        id=int(row["id"]),
        key_hash=row["key_hash"],
        slug=row["slug"],
        session_id=int(row["session_id"]),
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
    )


class SqliteQuizAccessRepo:
    """資格情報・一時キー・失敗回数。"""

    def get_credential(self, owner: str = "") -> GateCredential:
        owner = normalize_owner(owner)
        with _connect_db() as db:
            row = db.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM quiz_gate_credentials WHERE owner = ?",
                (owner,),
            ).fetchone()
        return _credential_from_row(row, owner)

    def list_credentials(self) -> list[GateCredential]:
        with _connect_db() as db:
            rows = db.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM quiz_gate_credentials ORDER BY owner"
            ).fetchall()
        return [_credential_from_row(row, row["owner"]) for row in rows]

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
        with _connect_db() as db:
            cur = db.execute(
                "INSERT INTO quiz_temp_keys "
                "(key_hash, slug, session_id, expires_at, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (key_hash, slug, session_id, expires_at, created_at),
            )
            key_id = int(cur.lastrowid)
        return TempKey(
            id=key_id,
            key_hash=key_hash,
            slug=slug,
            session_id=session_id,
            expires_at=expires_at,
            revoked_at=None,
        )

    def keys_for_slug(self, slug: str) -> list[TempKey]:
        with _connect_db() as db:
            rows = db.execute(
                "SELECT id, key_hash, slug, session_id, expires_at, revoked_at "
                "FROM quiz_temp_keys WHERE slug = ?",
                (slug,),
            ).fetchall()
        return [_temp_key_from_row(row) for row in rows]

    def list_temp_key_views(self) -> list[dict]:
        """ハッシュ列は読まない。"""
        with _connect_db() as db:
            rows = db.execute("SELECT slug, expires_at, revoked_at FROM quiz_temp_keys").fetchall()
        return [
            admin_temp_key_view(
                slug=row["slug"],
                expires_at=row["expires_at"],
                revoked_at=row["revoked_at"],
            )
            for row in rows
        ]

    def revoke_keys_for_slug(self, slug: str, now: str) -> int:
        with _connect_db() as db:
            cur = db.execute(
                "UPDATE quiz_temp_keys SET revoked_at = ? WHERE slug = ? AND revoked_at IS NULL",
                (now, slug),
            )
            return int(cur.rowcount)

    def _write_credential(
        self, owner: str, mutate: Callable[[GateCredential], GateCredential]
    ) -> GateCredential:
        owner = normalize_owner(owner)
        db = _connect_db()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                f"SELECT {_CREDENTIAL_COLUMNS} FROM quiz_gate_credentials WHERE owner = ?",
                (owner,),
            ).fetchone()
            updated = mutate(_credential_from_row(row, owner))
            db.execute(
                "INSERT INTO quiz_gate_credentials "
                "(owner, password_hash, generation, updated_at, failure_count, locked_until) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(owner) DO UPDATE SET "
                "password_hash = excluded.password_hash, generation = excluded.generation, "
                "updated_at = excluded.updated_at, failure_count = excluded.failure_count, "
                "locked_until = excluded.locked_until",
                (
                    owner,
                    updated.password_hash,
                    updated.generation,
                    updated.updated_at,
                    updated.failure_count,
                    updated.locked_until,
                ),
            )
            db.commit()
            return updated
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
