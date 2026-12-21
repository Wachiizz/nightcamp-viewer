"""Stdlib-only update bootstrapper used by launcher.py before importing the app.

Keeping this module free of app imports means a broken new application version
can still be rolled back by the old launcher.  It is intentionally independent
of FastAPI/Playwright/OpenCV.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,39}$")
_PROTECTED_TOP = {"data", "logs", "backups", ".venv", "venv", ".git", "node_modules", ".tmp", "build", "dist"}
_PROTECTED_FILES = {
    "config/settings.yaml",
    "config/accounts.yaml",
    "config/selectors.yaml",
    "config/macros.yaml",
    ".env",
}
_EXCLUDED_BACKUP_TOP = _PROTECTED_TOP | {".pytest_cache", ".ruff_cache", ".mypy_cache", "htmlcov"}
_EXCLUDED_BACKUP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul", "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9", "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9"}


class BootstrapError(RuntimeError):
    """Fatal bootstrapper failure (including failed rollback)."""


class _FatalBootstrapError(BootstrapError):
    """Installation was touched and even rollback failed; do not start the app."""


@dataclass(slots=True)
class BootstrapResult:
    applied: bool = False
    rolled_back: bool = False
    version: str | None = None
    message: str = ""
    error: str | None = None


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise BootstrapError(f"ไฟล์สถานะอัปเดตไม่ใช่ JSON object: {path.name}")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _valid_version(version: str) -> str:
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise BootstrapError("update version ไม่ถูกต้อง")
    return version


def _is_protected(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if not parts:
        return True
    if parts[0].lower() in _PROTECTED_TOP:
        return True
    return rel.lower() in _PROTECTED_FILES


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_member(info: zipfile.ZipInfo) -> str:
    """Return a safe relative POSIX path or raise ``BootstrapError``."""

    raw = info.filename
    if not raw or "\x00" in raw or "\\" in raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise BootstrapError(f"zip มี path ที่ไม่ปลอดภัย: {raw!r}")
    path = PurePosixPath(raw)
    if any(part in ("", ".", "..") for part in path.parts):
        raise BootstrapError(f"zip มี path traversal: {raw!r}")
    if not path.parts:
        raise BootstrapError(f"zip มีชื่อไฟล์ว่าง: {raw!r}")
    for part in path.parts:
        if (
            ":" in part
            or part.endswith((" ", "."))
            or any(ord(ch) < 32 for ch in part)
            or part.split(".", 1)[0].lower() in _WINDOWS_RESERVED
        ):
            raise BootstrapError(f"zip มีชื่อไฟล์ที่ใช้บน Windows ไม่ได้: {raw!r}")
    mode = (info.external_attr >> 16) & 0xFFFF
    if stat.S_ISLNK(mode):
        raise BootstrapError(f"zip มี symlink ซึ่งไม่อนุญาต: {raw!r}")
    if info.flag_bits & 0x1:
        raise BootstrapError("zip ถูกเข้ารหัส — ไม่อนุญาต")
    return path.as_posix()


def inspect_release_zip(
    zip_path: Path,
    *,
    max_uncompressed_bytes: int,
    max_files: int = 5000,
    forbid_protected: bool = True,
) -> list[str]:
    """Validate a release archive and return its file members (no extraction)."""

    files: list[str] = []
    total = 0
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > max_files * 2:
                raise BootstrapError("zip มีจำนวน entries มากเกินกำหนด")
            for info in infos:
                rel = _validate_member(info)
                if info.is_dir():
                    continue
                if info.file_size < 0:
                    raise BootstrapError("zip มีขนาดไฟล์ติดลบ")
                total += int(info.file_size)
                if total > max_uncompressed_bytes:
                    raise BootstrapError("zip แตกไฟล์แล้วมีขนาดเกินกำหนด")
                if forbid_protected and _is_protected(rel):
                    raise BootstrapError(f"update package พยายามเขียนทับไฟล์ผู้ใช้/โฟลเดอร์ runtime: {rel}")
                files.append(rel)
                if len(files) > max_files:
                    raise BootstrapError("zip มีจำนวนไฟล์มากเกินกำหนด")
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        raise BootstrapError(f"อ่าน zip ไม่ได้: {type(exc).__name__}") from exc
    if "launcher.py" not in files or "src/nightcamp/__init__.py" not in files:
        raise BootstrapError("update package ไม่ใช่ release ของ Nightcamp Assistant (ขาด launcher.py หรือ src/nightcamp/__init__.py)")
    return files


def extract_release_zip(
    zip_path: Path,
    dest: Path,
    *,
    max_uncompressed_bytes: int,
    max_files: int = 5000,
    forbid_protected: bool = True,
) -> list[str]:
    """Safely extract an archive after validation, with a path-contained target."""

    files = inspect_release_zip(
        zip_path,
        max_uncompressed_bytes=max_uncompressed_bytes,
        max_files=max_files,
        forbid_protected=forbid_protected,
    )
    dest.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest.resolve()
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                rel = _validate_member(info)
                target = (dest / rel).resolve()
                if not target.is_relative_to(dest_resolved):
                    raise BootstrapError(f"path อยู่นอกโฟลเดอร์แตกไฟล์: {rel}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, "r") as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
    except (zipfile.BadZipFile, OSError, EOFError) as exc:
        raise BootstrapError(f"แตกไฟล์ update ไม่สำเร็จ: {type(exc).__name__}") from exc
    return files


def _overlay_files(source_root: Path, install_root: Path, files: list[str]) -> None:
    """Copy archive files over install_root using per-file temp + os.replace."""

    install_resolved = install_root.resolve()
    for rel in files:
        source = (source_root / rel).resolve()
        target = (install_root / rel).resolve()
        if not source.is_relative_to(source_root.resolve()) or not target.is_relative_to(install_resolved):
            raise BootstrapError(f"path อยู่นอก install root: {rel}")
        if not source.is_file():
            raise BootstrapError(f"ไฟล์ในแพ็กเกจหายไป: {rel}")
        if target.exists() and target.is_dir():
            raise BootstrapError(f"เป้าหมายเป็นโฟลเดอร์ ไม่สามารถเขียนทับด้วยไฟล์: {rel}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            shutil.copyfile(source, temp)
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)


def _backup_install(install_root: Path, backup_path: Path) -> int:
    """Zip the application tree, excluding runtime data, secrets, browsers and caches."""

    backup_path.parent.mkdir(parents=True, exist_ok=True)
    temp = backup_path.with_name(f".{backup_path.name}.{uuid.uuid4().hex[:8]}.tmp")
    count = 0
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
            for path in install_root.rglob("*"):
                try:
                    rel_path = path.relative_to(install_root)
                except ValueError:
                    continue
                if not rel_path.parts:
                    continue
                if rel_path.parts[0].lower() in _EXCLUDED_BACKUP_TOP:
                    continue
                if any(part in _EXCLUDED_BACKUP_DIRS for part in rel_path.parts[:-1]):
                    continue
                if path.is_symlink() or not path.is_file():
                    continue
                archive.write(path, rel_path.as_posix())
                count += 1
        os.replace(temp, backup_path)
    finally:
        temp.unlink(missing_ok=True)
    return count


def _safe_backup_path(backup_dir: Path, raw: Any) -> Path:
    if not isinstance(raw, str) or not raw:
        raise BootstrapError("applied record ไม่มี backup_zip")
    candidate = Path(raw)
    if not candidate.is_absolute():
        raise BootstrapError("backup path ต้องเป็น absolute path")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(backup_dir.resolve()):
        raise BootstrapError("backup path อยู่นอก backup directory — ปฏิเสธการ rollback")
    if not resolved.is_file():
        raise BootstrapError("ไม่พบไฟล์ backup สำหรับ rollback")
    return resolved


def _remove_created(install_root: Path, created_files: Any) -> None:
    if not isinstance(created_files, list):
        return
    root = install_root.resolve()
    for raw in created_files:
        if not isinstance(raw, str):
            continue
        rel_path = PurePosixPath(raw)
        if rel_path.is_absolute() or ".." in rel_path.parts or "\\" in raw or _is_protected(raw):
            continue
        target = (install_root / raw).resolve()
        if target.is_relative_to(root) and target.is_file():
            try:
                target.unlink()
            except OSError:
                pass


def _rollback_record(
    install_root: Path,
    state_dir: Path,
    backup_dir: Path,
    record: dict[str, Any],
    *,
    max_uncompressed_bytes: int,
    max_files: int = 5000,
) -> None:
    backup_zip = _safe_backup_path(backup_dir, record.get("backup_zip"))
    temp_dir = state_dir / f"rollback-{uuid.uuid4().hex[:10]}"
    try:
        backup_limit = max(max_uncompressed_bytes, backup_zip.stat().st_size * 8)
        files = extract_release_zip(
            backup_zip,
            temp_dir,
            max_uncompressed_bytes=backup_limit,
            max_files=max_files,
            forbid_protected=False,
        )
        _overlay_files(temp_dir, install_root, files)
        _remove_created(install_root, record.get("created_files", []))
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _failure_result(
    state_dir: Path, version: str | None, message: str
) -> BootstrapResult:
    try:
        _write_json(
            state_dir / "last_result.json",
            {"status": "error", "version": version, "at": _utc_now(), "error": message[:1000]},
        )
    except OSError:
        pass
    return BootstrapResult(version=version, message=message, error=message)


def bootstrap_before_start(
    install_root: Path,
    state_dir: Path,
    backup_dir: Path,
    *,
    max_uncompressed_bytes: int = 400 * 1024 * 1024,
    max_files: int = 5000,
) -> BootstrapResult:
    """Apply pending update or finalize/rollback a previous update attempt.

    Order of precedence:
      1. ``applied.json`` + successful health marker → finalize success.
      2. ``applied.json`` with zero boot attempts → allow first start of new code.
      3. ``applied.json`` still unverified after a boot → rollback backup.
      4. ``apply.json`` → verify archive SHA-256, backup old tree, overlay new tree.
    """

    install_root = install_root.resolve()
    state_dir = state_dir.resolve()
    backup_dir = backup_dir.resolve()
    state_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    applied_path = state_dir / "applied.json"
    health_path = state_dir / "health.json"
    apply_path = state_dir / "apply.json"

    try:
        finalized: BootstrapResult | None = None
        if applied_path.exists():
            applied = _read_json(applied_path)
            version = _valid_version(str(applied.get("version", "")))
            health = None
            if health_path.exists():
                try:
                    health = _read_json(health_path)
                except (BootstrapError, OSError, ValueError):
                    health = None
            if isinstance(health, dict) and str(health.get("version")) == version:
                _write_json(
                    state_dir / "last_backup.json",
                    {
                        "version": version,
                        "backup_zip": applied.get("backup_zip"),
                        "created_files": applied.get("created_files", []),
                        "finalized_at": _utc_now(),
                    },
                )
                _write_json(
                    state_dir / "last_result.json",
                    {"status": "success", "version": version, "at": _utc_now()},
                )
                applied_path.unlink(missing_ok=True)
                health_path.unlink(missing_ok=True)
                finalized = BootstrapResult(version=version, message=f"อัปเดต v{version} ผ่าน health check แล้ว")
            else:
                attempts = int(applied.get("boots_attempted", 0) or 0)
                if attempts == 0:
                    applied["boots_attempted"] = 1
                    applied["first_boot_at"] = _utc_now()
                    _write_json(applied_path, applied)
                    return BootstrapResult(
                        version=version,
                        message=f"เริ่มระบบครั้งแรกหลังติดตั้ง v{version} — รอ health confirmation",
                    )
                # New code never confirmed health: restore the complete previous tree.
                _rollback_record(
                    install_root,
                    state_dir,
                    backup_dir,
                    applied,
                    max_uncompressed_bytes=max_uncompressed_bytes,
                    max_files=max_files,
                )
                applied_path.unlink(missing_ok=True)
                health_path.unlink(missing_ok=True)
                _write_json(
                    state_dir / "last_result.json",
                    {"status": "rolled_back", "version": version, "at": _utc_now(), "reason": "health check not confirmed"},
                )
                return BootstrapResult(
                    rolled_back=True,
                    version=version,
                    message=f"rollback v{version} อัตโนมัติแล้ว เนื่องจากไม่ผ่าน health check",
                )

        if not apply_path.exists():
            return finalized or BootstrapResult()

        try:
            request = _read_json(apply_path)
            version = _valid_version(str(request.get("version", "")))
            sha_expected = str(request.get("sha256", "")).lower()
            if not re.fullmatch(r"[0-9a-f]{64}", sha_expected):
                raise BootstrapError("apply.json ไม่มี SHA-256 ที่ถูกต้อง")
            staging_root = (state_dir / "staging").resolve()
            stage_dir = (staging_root / version).resolve()
            if not stage_dir.is_relative_to(staging_root):
                raise BootstrapError("version path อยู่นอก staging")
            archive = stage_dir / "package.zip"
            if not archive.is_file():
                raise BootstrapError("ไม่พบ package.zip ของเวอร์ชันที่ขอติดตั้ง")
            actual_sha = sha256_file(archive)
            if actual_sha.lower() != sha_expected:
                raise BootstrapError("SHA-256 ของ package ไม่ตรงกับที่ตรวจสอบไว้ — ยกเลิกการติดตั้ง")
            stage_manifest = _read_json(stage_dir / "manifest.json")
            if str(stage_manifest.get("version")) != version:
                raise BootstrapError("manifest ใน staging ไม่ตรงกับ version ที่ขอติดตั้ง")

            temp_extract = state_dir / f"apply-{version}-{uuid.uuid4().hex[:8]}"
            try:
                files = extract_release_zip(
                    archive,
                    temp_extract,
                    max_uncompressed_bytes=max_uncompressed_bytes,
                    max_files=max_files,
                    forbid_protected=True,
                )
                if "launcher.py" not in files or "src/nightcamp/__init__.py" not in files:
                    raise BootstrapError("release ไม่มี launcher.py หรือ src/nightcamp/__init__.py")
                backup_stamp = time.strftime("%Y%m%d-%H%M%S")
                backup_path = (backup_dir / f"v{version}-{backup_stamp}.zip").resolve()
                if not backup_path.is_relative_to(backup_dir):
                    raise BootstrapError("backup path อยู่นอก backup directory")
                if backup_path.exists():
                    backup_path = (backup_dir / f"v{version}-{backup_stamp}-{uuid.uuid4().hex[:6]}.zip").resolve()
                _backup_install(install_root, backup_path)
                created = [rel for rel in files if not (install_root / rel).exists()]
                try:
                    _overlay_files(temp_extract, install_root, files)
                except Exception as exc:
                    # Installation touched some files: restore before reporting failure.
                    try:
                        _rollback_record(
                            install_root,
                            state_dir,
                            backup_dir,
                            {"backup_zip": str(backup_path), "created_files": created},
                            max_uncompressed_bytes=max_uncompressed_bytes,
                            max_files=max_files,
                        )
                    except Exception as rollback_exc:
                        raise _FatalBootstrapError(
                            f"ติดตั้งไม่สำเร็จและ rollback ไม่สำเร็จ: {type(rollback_exc).__name__}"
                        ) from rollback_exc
                    raise BootstrapError(f"ติดตั้งไม่สำเร็จ — คืนไฟล์เดิมแล้ว: {type(exc).__name__}") from exc
                applied = {
                    "version": version,
                    "applied_at": _utc_now(),
                    "boots_attempted": 0,
                    "backup_zip": str(backup_path),
                    "created_files": created,
                }
                # A new update supersedes any manually rollback-able earlier backup.
                (state_dir / "last_backup.json").unlink(missing_ok=True)
                _write_json(applied_path, applied)
                health_path.unlink(missing_ok=True)
                apply_path.unlink(missing_ok=True)
                _write_json(
                    state_dir / "last_result.json",
                    {"status": "applied_pending_health", "version": version, "at": _utc_now()},
                )
                result = BootstrapResult(
                    applied=True,
                    version=version,
                    message=f"ติดตั้ง v{version} แล้ว — ต้องเริ่มระบบใหม่และยืนยัน health",
                )
            finally:
                shutil.rmtree(temp_extract, ignore_errors=True)
            # The archive is no longer needed after a verified overlay + backup.
            shutil.rmtree(stage_dir, ignore_errors=True)
            return result
        except _FatalBootstrapError:
            raise
        except BootstrapError as exc:
            # Pre-install validation failure: do not keep retrying the same bad request.
            try:
                apply_path.unlink(missing_ok=True)
            except OSError:
                pass
            return _failure_result(state_dir, locals().get("version"), str(exc))
        except Exception as exc:
            try:
                apply_path.unlink(missing_ok=True)
            except OSError:
                pass
            return _failure_result(
                state_dir, locals().get("version"), f"เตรียมติดตั้งไม่สำเร็จ: {type(exc).__name__}"
            )
    except BootstrapError:
        raise
    except Exception as exc:
        raise BootstrapError(f"bootstrap ล้มเหลว: {type(exc).__name__}") from exc


def rollback_last_backup(
    install_root: Path,
    state_dir: Path,
    backup_dir: Path,
    *,
    max_uncompressed_bytes: int = 400 * 1024 * 1024,
    max_files: int = 5000,
) -> str:
    """Manually restore the most recently finalized update backup."""

    install_root = install_root.resolve()
    state_dir = state_dir.resolve()
    backup_dir = backup_dir.resolve()
    if (state_dir / "applied.json").exists():
        raise BootstrapError("มี update ที่ยังรอ health confirmation — ห้าม rollback ซ้อน")
    record_path = state_dir / "last_backup.json"
    if not record_path.exists():
        raise BootstrapError("ยังไม่มี backup ของการอัปเดตที่ผ่าน health check")
    record = _read_json(record_path)
    version = _valid_version(str(record.get("version", "")))
    _rollback_record(
        install_root,
        state_dir,
        backup_dir,
        record,
        max_uncompressed_bytes=max_uncompressed_bytes,
        max_files=max_files,
    )
    _write_json(
        state_dir / "last_result.json",
        {"status": "manual_rollback", "version": version, "at": _utc_now()},
    )
    record_path.unlink(missing_ok=True)
    return f"rollback ไป backup ก่อน v{version} แล้ว"


__all__ = [
    "BootstrapError",
    "BootstrapResult",
    "bootstrap_before_start",
    "extract_release_zip",
    "inspect_release_zip",
    "rollback_last_backup",
    "sha256_file",
]
