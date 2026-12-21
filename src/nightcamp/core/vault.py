"""Fernet-encrypted credential vault backed by SQLite."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, ConfigDict, Field

from .secrets import harden_file_permissions, resolve_vault_key

_NAME_RE = re.compile(r"^[A-Za-z0-9_\-.@]{1,80}$")


class VaultError(RuntimeError):
    """Credential storage or decryption failure."""


class Credential(BaseModel):
    """Secret record; secret fields are excluded from repr/log output."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=160)
    password: str = Field(repr=False, max_length=1024)
    pin_note: str = Field("", repr=False, max_length=500)
    twofa_note: str = Field("", repr=False, max_length=1000)


class CredentialVault:
    """Thread-safe encrypted store.

    Every credential is serialized as JSON and encrypted with Fernet before it
    reaches SQLite. The key comes from ``NIGHTCAMP_VAULT_KEY`` when set (useful
    for OS keyring/secret-manager injection); otherwise a local key file is
    created with restricted permissions.
    """

    def __init__(
        self,
        db_path: Path | str,
        key_file: Path | str,
        *,
        key_env: str = "NIGHTCAMP_VAULT_KEY",
    ) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.key_file = Path(key_file).expanduser().resolve()
        self._lock = threading.RLock()
        self._closed = False
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.key_file.parent.mkdir(parents=True, exist_ok=True)
        key = resolve_vault_key(os.environ.get(key_env, ""), self.key_file)
        try:
            self._fernet = Fernet(key.encode("ascii"))
        except (ValueError, UnicodeEncodeError) as exc:
            raise VaultError("vault key ไม่ใช่ Fernet key ที่ถูกต้อง") from exc
        try:
            self._conn = sqlite3.connect(str(self.db_path), timeout=10, check_same_thread=False)
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS credentials (
                    name TEXT PRIMARY KEY,
                    payload BLOB NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.commit()
        except sqlite3.Error as exc:
            raise VaultError(f"เปิด credential vault ไม่ได้: {exc}") from exc
        harden_file_permissions(self.db_path)

    @staticmethod
    def validate_name(name: str) -> str:
        if not _NAME_RE.fullmatch(name):
            raise VaultError("ชื่อ credential ต้องเป็น A-Z a-z 0-9 _ - . @ ยาว 1-80")
        return name

    def _ensure_open(self) -> None:
        if self._closed:
            raise VaultError("vault ถูกปิดแล้ว")

    def set(self, name: str, credential: Credential) -> None:
        """Create or replace an encrypted credential record."""

        self.validate_name(name)
        self._ensure_open()
        raw = credential.model_dump_json().encode("utf-8")
        token = self._fernet.encrypt(raw)
        now = datetime.now(UTC).isoformat()
        with self._lock:
            try:
                self._conn.execute(
                    """
                    INSERT INTO credentials(name, payload, created_at, updated_at)
                    VALUES(?, ?, ?, ?)
                    ON CONFLICT(name) DO UPDATE SET
                        payload = excluded.payload,
                        updated_at = excluded.updated_at
                    """,
                    (name, sqlite3.Binary(token), now, now),
                )
                self._conn.commit()
            except sqlite3.Error as exc:
                raise VaultError(f"บันทึก credential ไม่ได้: {exc}") from exc

    def get(self, name: str) -> Credential:
        """Decrypt and return a credential, or raise ``VaultError``."""

        self.validate_name(name)
        self._ensure_open()
        with self._lock:
            try:
                row = self._conn.execute("SELECT payload FROM credentials WHERE name = ?", (name,)).fetchone()
            except sqlite3.Error as exc:
                raise VaultError(f"อ่าน credential ไม่ได้: {exc}") from exc
        if row is None:
            raise VaultError(f"ไม่พบ credential {name!r} ใน vault")
        try:
            plaintext = self._fernet.decrypt(bytes(row[0]))
            data = json.loads(plaintext.decode("utf-8"))
            return Credential.model_validate(data)
        except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise VaultError(
                f"ถอดรหัส credential {name!r} ไม่ได้ — key อาจเปลี่ยนหรือข้อมูลเสียหาย"
            ) from exc

    def exists(self, name: str) -> bool:
        self.validate_name(name)
        self._ensure_open()
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM credentials WHERE name = ?", (name,)).fetchone()
        return row is not None

    def delete(self, name: str) -> bool:
        """Delete a record and return whether it existed."""

        self.validate_name(name)
        self._ensure_open()
        with self._lock:
            cursor = self._conn.execute("DELETE FROM credentials WHERE name = ?", (name,))
            self._conn.commit()
        return cursor.rowcount > 0

    def list_names(self) -> list[str]:
        """List record names without decrypting any secrets."""

        self._ensure_open()
        with self._lock:
            rows = self._conn.execute("SELECT name FROM credentials ORDER BY name").fetchall()
        return [str(row[0]) for row in rows]

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    def __enter__(self) -> CredentialVault:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


__all__ = ["Credential", "CredentialVault", "VaultError"]
