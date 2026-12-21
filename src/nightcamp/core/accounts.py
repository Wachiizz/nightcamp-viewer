"""Dynamic account catalog backed by YAML, with CSV import and vault integration."""

from __future__ import annotations

import csv
import io
import logging
import re
import threading
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

from .config import (
    TAG_RE,
    AccountConfig,
    AccountsFile,
    ConfigError,
    parse_accounts_data,
    validate_account_list,
)
from .secrets import atomic_write_text
from .vault import Credential, CredentialVault, VaultError

_log = logging.getLogger("nightcamp.accounts")
_CSV_COLUMNS = ("id", "display_name", "username", "password", "tags", "role", "enabled", "game_url", "credential_ref")
_TRUTHY = {"1", "true", "yes", "y", "on", "enabled", "เปิด"}


class AccountStoreError(ValueError):
    """Invalid account data, duplicate id or account file I/O failure."""


class ImportSummary(BaseModel):
    imported: int = 0
    updated: int = 0
    skipped: int = 0
    credentials_saved: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _slug_id(username: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", username).strip("-_").lower()
    return (slug or "acc")[:24]


def _unique_id(username: str, taken_folded: set[str]) -> str:
    base = _slug_id(username)
    candidate = base
    counter = 2
    while candidate.casefold() in taken_folded:
        suffix = f"-{counter}"
        candidate = f"{base[:32 - len(suffix)]}{suffix}"
        counter += 1
    return candidate


def _parse_tags(raw: Any) -> list[str]:
    if isinstance(raw, list):
        parts = [str(item) for item in raw]
    else:
        parts = re.split(r"[|;,]", str(raw or ""))
    tags: list[str] = []
    for part in parts:
        tag = part.strip()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def _parse_enabled(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if not text:
        return True
    return text in _TRUTHY


class AccountStore:
    """Thread-safe YAML account catalog. There is deliberately no account-count cap."""

    def __init__(self, accounts_file: Path | str, vault: CredentialVault) -> None:
        self.file = Path(accounts_file).expanduser().resolve()
        self.vault = vault
        self._lock = threading.RLock()
        self.accounts: list[AccountConfig] = []
        self.reload()

    # ------------------------------------------------------------------ persistence

    def reload(self) -> list[AccountConfig]:
        """Re-read the YAML file, raising ``AccountStoreError`` when invalid."""

        with self._lock:
            if not self.file.exists():
                accounts: list[AccountConfig] = []
            else:
                try:
                    raw = yaml.safe_load(self.file.read_text(encoding="utf-8-sig"))
                    accounts = parse_accounts_data(raw)
                except ConfigError as exc:
                    raise AccountStoreError(str(exc)) from exc
                except (OSError, yaml.YAMLError) as exc:
                    raise AccountStoreError(f"อ่าน {self.file.name} ไม่ได้: {type(exc).__name__}") from exc
            self.accounts = accounts
            return self.list_accounts()

    def _write(self, accounts: list[AccountConfig]) -> None:
        validate_account_list(accounts)
        payload = AccountsFile(accounts=accounts).model_dump(mode="json")
        text = yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, default_flow_style=False)
        try:
            atomic_write_text(self.file, "# Nightcamp Assistant accounts — passwords stay in the encrypted vault\n" + text)
        except OSError as exc:
            raise AccountStoreError(f"บันทึก {self.file.name} ไม่ได้: {type(exc).__name__}") from exc

    # ------------------------------------------------------------------ queries

    def list_accounts(self) -> list[AccountConfig]:
        with self._lock:
            return [account.model_copy(deep=True) for account in self.accounts]

    def get(self, account_id: str) -> AccountConfig | None:
        with self._lock:
            for account in self.accounts:
                if account.id == account_id:
                    return account.model_copy(deep=True)
        return None

    def credential_present(self, account: AccountConfig) -> bool:
        try:
            return self.vault.exists(account.credential_name)
        except VaultError:
            return False

    # ------------------------------------------------------------------ mutations

    def upsert(self, account: AccountConfig, credential: Credential | None = None) -> AccountConfig:
        """Add or replace an account by id; store the optional credential encrypted."""

        with self._lock:
            for existing in self.accounts:
                if existing.id.casefold() == account.id.casefold() and existing.id != account.id:
                    raise AccountStoreError(
                        f"id {account.id!r} ชนกับ {existing.id!r} แบบไม่สนตัวพิมพ์เล็ก/ใหญ่ (profile บน Windows จะชนกัน)"
                    )
            if credential is not None:
                if credential.username != account.username and account.username:
                    # The caller normally passes the same username. Keep the credential's own value explicit.
                    pass
                try:
                    self.vault.set(account.credential_name, credential)
                except VaultError as exc:
                    raise AccountStoreError(f"บันทึก credential ไม่ได้: {exc}") from exc
            candidate = account.model_copy(deep=True)
            updated = list(self.accounts)
            replaced = False
            for index, existing in enumerate(updated):
                if existing.id == candidate.id:
                    updated[index] = candidate
                    replaced = True
                    break
            if not replaced:
                updated.append(candidate)
            self._write(updated)
            self.accounts = updated
            return candidate.model_copy(deep=True)

    def delete(self, account_id: str, *, delete_credential: bool = True) -> AccountConfig | None:
        """Remove an account and its credential if no other account references it."""

        with self._lock:
            target = next((account for account in self.accounts if account.id == account_id), None)
            if target is None:
                return None
            remaining = [account for account in self.accounts if account.id != account_id]
            self._write(remaining)
            self.accounts = remaining
            if delete_credential:
                still_used = any(account.credential_name == target.credential_name for account in remaining)
                if not still_used:
                    try:
                        self.vault.delete(target.credential_name)
                    except VaultError as exc:
                        _log.warning("ลบ credential ของ %s ไม่สำเร็จ: %s", account_id, type(exc).__name__)
            return target.model_copy(deep=True)

    def import_csv(
        self,
        csv_text: str,
        *,
        default_game_url: str | None = None,
    ) -> ImportSummary:
        """Import/update accounts from CSV. Passwords go straight into the encrypted vault.

        Required column: ``username``. Optional: id, display_name, password, tags
        (separated by ``|``, ``;`` or ``,``), role (main/alt), enabled, game_url,
        credential_ref. Rows without a valid username or with invalid fields are
        skipped and reported; valid rows are written once.
        """

        if not isinstance(csv_text, str) or not csv_text.strip():
            raise AccountStoreError("CSV ว่างเปล่า")
        if len(csv_text.encode("utf-8")) > 512_000:
            raise AccountStoreError("ไฟล์ CSV ใหญ่เกิน 512 KB")
        with self._lock:
            reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
            if not reader.fieldnames:
                raise AccountStoreError("CSV ต้องมี header อย่างน้อยคอลัมน์ username")
            header_map = {name.strip().lower(): name for name in reader.fieldnames if name}
            if "username" not in header_map:
                raise AccountStoreError("CSV ต้องมีคอลัมน์ username (header แถวแรก)")

            working: dict[str, AccountConfig] = {account.id: account.model_copy(deep=True) for account in self.accounts}
            folded_to_id: dict[str, str] = {account.id.casefold(): account.id for account in self.accounts}
            summary = ImportSummary()
            pending_credentials: list[tuple[str, Credential]] = []
            changed = False

            def value(row: dict[str, Any], key: str) -> str:
                original = header_map.get(key)
                if original is None:
                    return ""
                raw = row.get(original)
                return "" if raw is None else str(raw)

            for row_number, row in enumerate(reader, start=2):
                if not any(str(item or "").strip() for item in row.values()):
                    continue
                try:
                    username = value(row, "username").strip()
                    if not username:
                        raise ValueError("ไม่มี username")
                    explicit_id = value(row, "id").strip()
                    if explicit_id:
                        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", explicit_id):
                            raise ValueError("id ต้องเป็น A-Z a-z 0-9 _ - ยาว 1-32")
                        existing_id = folded_to_id.get(explicit_id.casefold())
                        if existing_id is not None and existing_id != explicit_id:
                            raise ValueError(f"id ชนกับ {existing_id!r} แบบไม่สนตัวพิมพ์เล็ก/ใหญ่")
                        account_id = existing_id or explicit_id
                    else:
                        account_id = _unique_id(username, set(folded_to_id))

                    raw_tags = _parse_tags(value(row, "tags"))
                    tags: list[str] = []
                    for tag in raw_tags:
                        if TAG_RE.fullmatch(tag):
                            if tag not in tags and len(tags) < 12:
                                tags.append(tag)
                        else:
                            summary.warnings.append(f"แถว {row_number}: ข้าม tag ไม่ถูกต้อง {tag!r}")
                    role = value(row, "role").strip().lower() or "alt"
                    if role not in {"main", "alt"}:
                        raise ValueError("role ต้องเป็น main หรือ alt")
                    game_url = value(row, "game_url").strip() or default_game_url or None
                    display_name = value(row, "display_name").strip()
                    credential_ref = value(row, "credential_ref").strip() or None
                    account = AccountConfig.model_validate(
                        {
                            "id": account_id,
                            "display_name": display_name,
                            "enabled": _parse_enabled(value(row, "enabled")),
                            "role": role,
                            "username": username,
                            "credential_ref": credential_ref,
                            "game_url": game_url,
                            "tags": tags,
                        }
                    )
                    password = value(row, "password")
                    if password != "":
                        pending_credentials.append(
                            (account.credential_name, Credential(username=username, password=password))
                        )
                    existed = account_id in working
                    working[account_id] = account
                    folded_to_id[account_id.casefold()] = account_id
                    if existed:
                        summary.updated += 1
                    else:
                        summary.imported += 1
                    changed = True
                except (ValueError, ValidationError) as exc:
                    summary.skipped += 1
                    if isinstance(exc, ValidationError):
                        first = exc.errors(include_url=False)[0]
                        detail = f"{'.'.join(str(p) for p in first.get('loc', ()))}: {first.get('msg')}"
                    else:
                        detail = str(exc)
                    summary.errors.append(f"แถว {row_number}: {detail}")

            if changed:
                updated = list(working.values())
                self._write(updated)
                # Save credentials only after the account file write has succeeded.
                for name, credential in pending_credentials:
                    try:
                        self.vault.set(name, credential)
                        summary.credentials_saved += 1
                    except VaultError as exc:
                        summary.errors.append(f"บันทึก credential {name}: {exc}")
                self.accounts = updated
            return summary

    def export_csv(self) -> str:
        """Export account metadata WITHOUT passwords (for sharing/editing in a spreadsheet)."""

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(_CSV_COLUMNS))
        writer.writeheader()
        for account in self.list_accounts():
            writer.writerow(
                {
                    "id": account.id,
                    "display_name": account.display_name,
                    "username": account.username,
                    "password": "",
                    "tags": "|".join(account.tags),
                    "role": account.role,
                    "enabled": "true" if account.enabled else "false",
                    "game_url": account.game_url or "",
                    "credential_ref": account.credential_ref or "",
                }
            )
        return buffer.getvalue()


__all__ = ["AccountStore", "AccountStoreError", "ImportSummary"]
