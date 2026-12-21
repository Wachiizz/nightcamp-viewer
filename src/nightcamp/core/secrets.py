"""Local secret generation and best-effort file permission hardening."""

from __future__ import annotations

import logging
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

_log = logging.getLogger("nightcamp.security")
_CREATE_NO_WINDOW = 0x08000000


def harden_file_permissions(path: Path) -> bool:
    """Restrict a secret-bearing file to the current user (plus SYSTEM/Admins).

    On Windows this calls ``icacls`` and removes inherited entries.  Failure is
    non-fatal but logged, because some filesystems do not support ACL changes.
    """

    try:
        if os.name == "nt":
            user = os.environ.get("USERNAME", "").strip()
            if not user:
                return False
            command = [
                "icacls",
                str(path),
                "/inheritance:r",
                "/grant:r",
                f"{user}:(F)",
                "/grant:r",
                "*S-1-5-18:(F)",  # LocalSystem
                "/grant:r",
                "*S-1-5-32-544:(F)",  # Builtin Administrators
            ]
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
                creationflags=_CREATE_NO_WINDOW,
            )
            if result.returncode != 0:
                _log.debug("จำกัดสิทธิ์ไฟล์ %s ไม่สำเร็จ (icacls exit %s)", path.name, result.returncode)
                return False
        else:
            path.chmod(0o600)
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        _log.debug("จำกัดสิทธิ์ไฟล์ %s ไม่สำเร็จ: %s", path.name, type(exc).__name__)
        return False


def atomic_write_text(path: Path, text: str, *, secret: bool = False) -> None:
    """Write UTF-8 text atomically in the destination directory."""

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if secret:
            harden_file_permissions(tmp_path)
        os.replace(tmp_path, path)
        if secret:
            harden_file_permissions(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def resolve_secret(
    configured: str,
    file_path: Path,
    *,
    generate: bool = True,
    nbytes: int = 32,
    label: str = "token",
) -> str:
    """Return a configured/env token or load/create a random token file."""

    value = configured.strip()
    if value:
        return value
    try:
        existing = file_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    if existing:
        return existing
    if not generate:
        raise ValueError(f"ยังไม่ได้ตั้งค่า {label} (config/env หรือไฟล์ {file_path.name})")
    value = secrets.token_urlsafe(nbytes)
    atomic_write_text(file_path, value + "\n", secret=True)
    return value


def resolve_vault_key(env_value: str, key_file: Path) -> str:
    """Load a Fernet key from env or file, generating a file key if necessary."""

    if env_value.strip():
        return env_value.strip()
    try:
        existing = key_file.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        existing = ""
    if existing:
        return existing
    from cryptography.fernet import Fernet

    value = Fernet.generate_key().decode("ascii")
    atomic_write_text(key_file, value + "\n", secret=True)
    return value


__all__ = ["atomic_write_text", "harden_file_permissions", "resolve_secret", "resolve_vault_key"]
