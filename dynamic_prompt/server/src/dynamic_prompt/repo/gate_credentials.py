"""クイズ入口の資格情報更新。"""

from collections.abc import Callable

from dynamic_prompt.repo.base import GateCredential


class CredentialWritesMixin:
    """資格情報の更新を計算する。保存は各バックエンドの _write_credential が担う。"""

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

    def _write_credential(
        self, owner: str, mutate: Callable[[GateCredential], GateCredential]
    ) -> GateCredential:
        raise NotImplementedError
