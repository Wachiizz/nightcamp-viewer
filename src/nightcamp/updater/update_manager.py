"""Manifest-based updater with semantic versions, SHA-256, staging and rollback hand-off."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from functools import total_ordering
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..core.config import UpdaterSettings
from ..core.models import UpdateStatus, utcnow
from ..core.secrets import atomic_write_text
from .bootstrapper import (
    BootstrapError,
    extract_release_zip,
    inspect_release_zip,
    sha256_file,
)

_log = logging.getLogger("nightcamp.updater")

_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)


class UpdateError(RuntimeError):
    """User-facing update check/download/apply failure."""


@total_ordering
@dataclass(frozen=True, slots=True)
class SemVer:
    """Strict SemVer 2.0.0 precedence (build metadata is ignored for ordering)."""

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()

    @classmethod
    def parse(cls, value: str) -> SemVer:
        if not isinstance(value, str):
            raise ValueError("semantic version ต้องเป็น string")
        match = _SEMVER_RE.fullmatch(value.strip())
        if match is None:
            raise ValueError(f"semantic version ไม่ถูกต้อง: {value!r} (ต้องเป็น MAJOR.MINOR.PATCH)")
        prerelease = tuple(match.group(4).split(".")) if match.group(4) else ()
        for identifier in prerelease:
            if identifier.isdigit() and len(identifier) > 1 and identifier.startswith("0"):
                raise ValueError("numeric prerelease identifier ห้ามมี leading zero")
        build = tuple(match.group(5).split(".")) if match.group(5) else ()
        return cls(int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease, build)

    def _precedence_key(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self._precedence_key() == other._precedence_key() and self.prerelease == other.prerelease

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        if self._precedence_key() != other._precedence_key():
            return self._precedence_key() < other._precedence_key()
        if self.prerelease == other.prerelease:
            return False
        if not self.prerelease:
            return False  # release > prerelease
        if not other.prerelease:
            return True
        for left, right in zip(self.prerelease, other.prerelease, strict=False):
            if left == right:
                continue
            left_numeric, right_numeric = left.isdigit(), right.isdigit()
            if left_numeric and right_numeric:
                return int(left) < int(right)
            if left_numeric != right_numeric:
                return left_numeric  # numeric identifiers sort before alphanumeric
            return left < right
        return len(self.prerelease) < len(other.prerelease)

    def __hash__(self) -> int:
        return hash((self._precedence_key(), self.prerelease))

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + ".".join(self.build)
        return text


class _Manifest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    schema_version: Literal[1] = Field(1, alias="schema")
    version: str
    channel: Literal["stable", "beta"] = "stable"
    published_at: str | None = Field(None, max_length=64)
    notes: str = Field("", max_length=8000)
    url: str = Field(min_length=1, max_length=2048)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    size: int | None = Field(None, ge=1, le=20 * 1024 * 1024 * 1024)

    @field_validator("version")
    @classmethod
    def _valid_version(cls, value: str) -> str:
        SemVer.parse(value)
        return value.strip()


def _url_allowed(url: str, allow_insecure_http: bool) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme == "https" and parts.hostname:
        return True
    if parts.scheme == "http" and parts.hostname:
        return allow_insecure_http or parts.hostname in {"localhost", "127.0.0.1", "::1"}
    return False


def _check_url(url: str, allow_insecure_http: bool, what: str) -> None:
    if not _url_allowed(url, allow_insecure_http):
        raise UpdateError(
            f"{what} ต้องใช้ HTTPS (หรือ http://localhost สำหรับ dev) — "
            "อนุญาต HTTP เฉพาะเมื่อตั้ง updater.allow_insecure_http=true และเข้าใจความเสี่ยงแล้ว"
        )


def _fetch_manifest_sync(url: str, *, timeout: float, max_bytes: int, allow_insecure_http: bool) -> dict[str, Any]:
    _check_url(url, allow_insecure_http, "manifest_url")
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "Nightcamp-Suite-Updater/1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
            _check_url(final_url, allow_insecure_http, "manifest redirect URL")
            raw = response.read(max_bytes + 1)
    except UpdateError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"ดาวน์โหลด manifest ไม่สำเร็จ: {type(exc).__name__} ({str(reason)[:160]})") from exc
    if len(raw) > max_bytes:
        raise UpdateError(f"manifest ใหญ่เกิน {max_bytes} bytes")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UpdateError("manifest ไม่ใช่ JSON ที่ถูกต้อง") from exc
    if not isinstance(data, dict):
        raise UpdateError("manifest ต้องเป็น JSON object")
    return data


def _github_get_json(
    url: str,
    *,
    timeout: float,
    max_bytes: int,
    allow_insecure_http: bool,
    token: str = "",
) -> Any:
    """Fetch a GitHub API JSON document (or a local mock during tests)."""

    _check_url(url, allow_insecure_http, "GitHub API URL")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Nightcamp-Viewer-Updater/1",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
            _check_url(final_url, allow_insecure_http, "GitHub API redirect URL")
            raw = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(
                "ไม่พบ GitHub repository / Releases (404) — ตรวจ updater.github_repo และต้องเป็น repo public"
            ) from exc
        if exc.code in {403, 429}:
            raise UpdateError(
                "GitHub API ปฏิเสธคำขอหรือเกิน rate limit — ลองใหม่ภายหลัง "
                "(ตั้ง env NIGHTCAMP_GITHUB_TOKEN ช่วยเพิ่มโควตาได้)"
            ) from exc
        raise UpdateError(f"GitHub API ตอบกลับ HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"เชื่อมต่อ GitHub API ไม่ได้: {type(exc).__name__} ({str(reason)[:160]})") from exc
    if len(raw) > max_bytes:
        raise UpdateError(f"ข้อมูลจาก GitHub API ใหญ่เกิน {max_bytes} bytes")
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UpdateError("GitHub API ตอบกลับไม่ใช่ JSON") from exc


def _fetch_github_manifest_sync(
    settings: UpdaterSettings,
    *,
    timeout: float,
    max_bytes: int,
    allow_insecure_http: bool,
) -> tuple[str, dict[str, Any]]:
    """Resolve the newest suitable GitHub Release's manifest.json asset."""

    api_base = os.environ.get("NIGHTCAMP_GITHUB_API_BASE", "https://api.github.com").rstrip("/")
    releases_url = f"{api_base}/repos/{settings.github_repo}/releases?per_page=20"
    token = os.environ.get("NIGHTCAMP_GITHUB_TOKEN", "").strip()
    releases = _github_get_json(
        releases_url,
        timeout=timeout,
        max_bytes=max_bytes,
        allow_insecure_http=allow_insecure_http,
        token=token,
    )
    if not isinstance(releases, list):
        raise UpdateError("GitHub API ไม่ได้คืนรายการ releases")
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        if release.get("prerelease") and settings.channel != "beta":
            continue
        assets = release.get("assets")
        if not isinstance(assets, list):
            continue
        manifest_asset = next(
            (asset for asset in assets if isinstance(asset, dict) and asset.get("name") == "manifest.json"),
            None,
        )
        if manifest_asset is None:
            continue
        manifest_url = manifest_asset.get("browser_download_url")
        if not isinstance(manifest_url, str) or not manifest_url:
            continue
        try:
            raw = _fetch_manifest_sync(
                manifest_url,
                timeout=timeout,
                max_bytes=max_bytes,
                allow_insecure_http=allow_insecure_http,
            )
        except UpdateError:
            # A malformed asset on an older release should not hide a valid one.
            continue
        return manifest_url, raw
    raise UpdateError(
        f"ไม่พบ GitHub Release ของ {settings.github_repo} ที่มี asset manifest.json "
        f"(channel={settings.channel}) — ตรวจว่า release ถูก publish แล้ว"
    )


def _download_sync(
    url: str,
    part_path: Path,
    *,
    expected_sha256: str,
    max_bytes: int,
    timeout: float,
    allow_insecure_http: bool,
) -> tuple[str, int]:
    _check_url(url, allow_insecure_http, "package URL")
    request = urllib.request.Request(url, headers={"User-Agent": "Nightcamp-Suite-Updater/1"})
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            _check_url(response.geturl(), allow_insecure_http, "package redirect URL")
            length_header = response.headers.get("Content-Length")
            if length_header and length_header.isdigit() and int(length_header) > max_bytes:
                raise UpdateError("ไฟล์อัปเดตมีขนาดเกินที่กำหนด")
            part_path.parent.mkdir(parents=True, exist_ok=True)
            with part_path.open("wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise UpdateError(f"ไฟล์อัปเดตใหญ่เกิน {max_bytes // (1024 * 1024)} MB")
                    digest.update(chunk)
                    handle.write(chunk)
                handle.flush()
                os.fsync(handle.fileno())
    except UpdateError:
        part_path.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        part_path.unlink(missing_ok=True)
        reason = getattr(exc, "reason", exc)
        raise UpdateError(f"ดาวน์โหลดแพ็กเกจไม่สำเร็จ: {type(exc).__name__} ({str(reason)[:160]})") from exc
    actual = digest.hexdigest()
    if actual.lower() != expected_sha256.lower():
        part_path.unlink(missing_ok=True)
        raise UpdateError("SHA-256 ของแพ็กเกจไม่ตรงกับ manifest — ลบไฟล์ที่ดาวน์โหลดแล้ว")
    return actual, total


def _write_json_secretless(path: Path, data: dict[str, Any]) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


class UpdateManager:
    """Checks, verifies, stages and requests application of signed-by-hash updates."""

    def __init__(
        self,
        *,
        settings: UpdaterSettings,
        current_version: str,
        state_dir: Path,
        staging_dir: Path,
        backup_dir: Path,
        install_root: Path,
    ) -> None:
        self.settings = settings
        self.current_version = current_version
        self.state_dir = state_dir.resolve()
        self.staging_dir = staging_dir.resolve()
        self.backup_dir = backup_dir.resolve()
        self.install_root = install_root.resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._manifest: _Manifest | None = None
        self._staged_version: str | None = None
        self._last_check_monotonic = 0.0
        self._status = UpdateStatus(
            state="idle" if (settings.manifest_url or settings.github_repo) else "disabled",
            current_version=current_version,
            configured=bool(settings.manifest_url or settings.github_repo),
        )
        self._refresh_from_disk()

    @property
    def configured(self) -> bool:
        return bool(self.settings.manifest_url or self.settings.github_repo)

    def status(self) -> UpdateStatus:
        return self._status.model_copy(deep=True)

    def _channel_allowed(self, manifest_channel: str) -> bool:
        return self.settings.channel == "beta" or manifest_channel == "stable"

    def _stage_dir(self, version: str) -> Path:
        candidate = (self.staging_dir / version).resolve()
        if not candidate.is_relative_to(self.staging_dir):
            raise UpdateError("version path อยู่นอก staging directory")
        return candidate

    def _stage_complete(self, version: str) -> bool:
        try:
            stage = self._stage_dir(version)
        except UpdateError:
            return False
        extracted = stage / "extracted"
        return (
            (stage / "package.zip").is_file()
            and (stage / "manifest.json").is_file()
            and (extracted / "launcher.py").is_file()
            and (extracted / "src" / "nightcamp" / "__init__.py").is_file()
        )

    def _stage_matches(self, manifest: _Manifest) -> bool:
        """Complete staging whose saved manifest hash matches the current manifest."""

        if not self._stage_complete(manifest.version):
            return False
        try:
            stage_manifest = _Manifest.model_validate(
                json.loads((self._stage_dir(manifest.version) / "manifest.json").read_text(encoding="utf-8"))
            )
        except (OSError, ValueError, ValidationError, json.JSONDecodeError):
            return False
        return (
            stage_manifest.version == manifest.version
            and stage_manifest.sha256.lower() == manifest.sha256.lower()
            and self._channel_allowed(stage_manifest.channel)
        )

    def _refresh_from_disk(self) -> None:
        """Recognise a previously downloaded/staged newer version after a restart."""

        if not self.configured:
            return
        try:
            current = SemVer.parse(self.current_version)
        except ValueError:
            return
        candidates: list[tuple[SemVer, str, _Manifest]] = []
        for manifest_file in self.staging_dir.glob("*/manifest.json"):
            try:
                manifest = _Manifest.model_validate(json.loads(manifest_file.read_text(encoding="utf-8")))
                version = SemVer.parse(manifest.version)
            except (OSError, ValueError, ValidationError, json.JSONDecodeError):
                continue
            if version <= current or not self._stage_complete(manifest.version):
                continue
            if not self._channel_allowed(manifest.channel):
                continue
            candidates.append((version, manifest.version, manifest))
        if not candidates:
            return
        candidates.sort(key=lambda item: item[0], reverse=True)
        _, version_text, manifest = candidates[0]
        self._manifest = manifest
        self._staged_version = version_text
        self._status = UpdateStatus(
            state="staged",
            current_version=self.current_version,
            latest_version=version_text,
            available=True,
            downloaded=True,
            notes=manifest.notes,
            published_at=manifest.published_at,
            configured=True,
        )

    def _apply_manifest(self, manifest: _Manifest, base_url: str) -> _Manifest:
        try:
            version = SemVer.parse(manifest.version)
            current = SemVer.parse(self.current_version)
        except ValueError as exc:
            raise UpdateError(str(exc)) from exc
        if not self._channel_allowed(manifest.channel):
            raise UpdateError(
                f"manifest channel={manifest.channel!r} ไม่ตรงกับ updater.channel={self.settings.channel!r}"
            )
        max_size = self.settings.max_package_mb * 1024 * 1024
        if manifest.size is not None and manifest.size > max_size:
            raise UpdateError(f"ขนาดแพ็กเกจใน manifest เกิน {self.settings.max_package_mb} MB")
        package_url = urljoin(base_url, manifest.url)
        _check_url(package_url, self.settings.allow_insecure_http, "package URL")
        resolved = manifest.model_copy(update={"url": package_url})
        if version <= current:
            self._status.latest_version = manifest.version
            self._status.notes = manifest.notes
            self._status.published_at = manifest.published_at
            self._status.available = False
            self._status.downloaded = False
            self._status.state = "up_to_date"
            self._manifest = None
            self._staged_version = None
            return resolved
        staged = self._stage_matches(manifest)
        self._manifest = resolved
        self._status.latest_version = manifest.version
        self._status.notes = manifest.notes
        self._status.published_at = manifest.published_at
        self._status.available = True
        self._status.downloaded = staged
        self._staged_version = manifest.version if staged else None
        self._status.state = "staged" if staged else "available"
        return resolved

    async def check(self, *, force: bool = False) -> UpdateStatus:
        """Fetch/validate the manifest, respecting the periodic check interval."""

        if not self.configured:
            return self.status()
        cfg = self.settings
        async with self._lock:
            now = time.monotonic()
            if not force and self._last_check_monotonic and now - self._last_check_monotonic < cfg.check_interval_minutes * 60:
                return self.status()
            self._status.state = "checking"
            self._status.error = None
            try:
                if cfg.github_repo.strip():
                    manifest_url, raw = await asyncio.to_thread(
                        _fetch_github_manifest_sync,
                        cfg,
                        timeout=cfg.request_timeout_seconds,
                        max_bytes=cfg.max_manifest_bytes,
                        allow_insecure_http=cfg.allow_insecure_http,
                    )
                else:
                    manifest_url = cfg.manifest_url
                    raw = await asyncio.to_thread(
                        _fetch_manifest_sync,
                        cfg.manifest_url,
                        timeout=cfg.request_timeout_seconds,
                        max_bytes=cfg.max_manifest_bytes,
                        allow_insecure_http=cfg.allow_insecure_http,
                    )
                try:
                    manifest = _Manifest.model_validate(raw)
                except ValidationError as exc:
                    first = exc.errors(include_url=False)[0]
                    raise UpdateError(
                        f"manifest ไม่ถูกต้องที่ {'.'.join(str(p) for p in first.get('loc', ()))}: {first.get('msg')}"
                    ) from exc
                self._apply_manifest(manifest, manifest_url)
                self._status.error = None
            except UpdateError as exc:
                self._status.state = "error"
                self._status.error = str(exc)[:400]
                raise
            except Exception as exc:
                self._status.state = "error"
                self._status.error = f"{type(exc).__name__}: {str(exc)[:300]}"
                raise UpdateError(self._status.error) from exc
            finally:
                self._last_check_monotonic = time.monotonic()
                self._status.last_checked = utcnow()
                self._status.configured = True
                self._status.current_version = self.current_version
            return self.status()

    async def download(self) -> UpdateStatus:
        """Download the current manifest package, verify SHA-256 and safely extract it."""

        if not self.configured:
            raise UpdateError("ยังไม่ได้ตั้ง updater.github_repo หรือ updater.manifest_url")
        cfg = self.settings
        async with self._lock:
            manifest = self._manifest
            if manifest is None:
                raise UpdateError("ยังไม่มี manifest ของเวอร์ชันใหม่ — ตรวจสอบอัปเดตก่อน")
            version = manifest.version
            stage = self._stage_dir(version)
            if self._stage_complete(version):
                try:
                    existing_sha = await asyncio.to_thread(sha256_file, stage / "package.zip")
                except OSError:
                    existing_sha = ""
                if existing_sha.lower() == manifest.sha256.lower():
                    self._staged_version = version
                    self._status.state = "staged"
                    self._status.downloaded = True
                    self._status.available = True
                    self._status.error = None
                    return self.status()

            self._status.state = "downloading"
            self._status.downloaded = False
            self._status.error = None
            self._staged_version = None
            stage.mkdir(parents=True, exist_ok=True)
            zip_path = stage / "package.zip"
            part_path = stage / "package.zip.part"
            extracted_tmp = stage / f"extracted.tmp-{uuid.uuid4().hex[:8]}"
            extracted = stage / "extracted"
            max_bytes = cfg.max_package_mb * 1024 * 1024
            max_uncompressed = cfg.max_uncompressed_mb * 1024 * 1024
            try:
                part_path.unlink(missing_ok=True)
                sha, size = await asyncio.to_thread(
                    _download_sync,
                    manifest.url,
                    part_path,
                    expected_sha256=manifest.sha256,
                    max_bytes=max_bytes,
                    timeout=cfg.request_timeout_seconds,
                    allow_insecure_http=cfg.allow_insecure_http,
                )
                if manifest.size is not None and size != manifest.size:
                    raise UpdateError(f"ขนาดไฟล์จริง {size} ไม่ตรงกับ manifest ({manifest.size})")
                os.replace(part_path, zip_path)
                try:
                    await asyncio.to_thread(
                        inspect_release_zip,
                        zip_path,
                        max_uncompressed_bytes=max_uncompressed,
                        forbid_protected=True,
                    )
                    await asyncio.to_thread(
                        extract_release_zip,
                        zip_path,
                        extracted_tmp,
                        max_uncompressed_bytes=max_uncompressed,
                        forbid_protected=True,
                    )
                except BootstrapError as exc:
                    raise UpdateError(f"แพ็กเกจอัปเดตไม่ผ่านการตรวจสอบ: {exc}") from exc
                if extracted.exists():
                    await asyncio.to_thread(shutil.rmtree, extracted, True)
                os.replace(extracted_tmp, extracted)
                _write_json_secretless(
                    stage / "manifest.json",
                    manifest.model_dump(mode="json", by_alias=True),
                )
                self._status.state = "staged"
                self._status.available = True
                self._status.downloaded = True
                self._status.latest_version = version
                self._status.notes = manifest.notes
                self._status.published_at = manifest.published_at
                self._status.error = None
                self._staged_version = version
                return self.status()
            except UpdateError as exc:
                part_path.unlink(missing_ok=True)
                try:
                    if extracted_tmp.exists():
                        await asyncio.to_thread(shutil.rmtree, extracted_tmp, True)
                except OSError:
                    pass
                self._status.state = "error"
                self._status.error = str(exc)[:400]
                self._status.downloaded = False
                raise
            except Exception as exc:
                part_path.unlink(missing_ok=True)
                self._status.state = "error"
                self._status.error = f"{type(exc).__name__}: {str(exc)[:250]}"
                self._status.downloaded = False
                raise UpdateError(self._status.error) from exc

    async def request_apply(self) -> UpdateStatus:
        """Re-verify the staged archive and write ``apply.json`` for launcher.py."""

        if not self.configured:
            raise UpdateError("ยังไม่ได้ตั้ง updater.github_repo หรือ updater.manifest_url")
        async with self._lock:
            if not self._status.downloaded or not self._staged_version:
                raise UpdateError("ยังไม่ได้ดาวน์โหลดและตรวจสอบแพ็กเกจอัปเดต")
            version = self._staged_version
            stage = self._stage_dir(version)
            zip_path = stage / "package.zip"
            if not self._stage_complete(version):
                self._status.downloaded = False
                self._status.state = "available"
                raise UpdateError("staging ไม่ครบถ้วน — กรุณาดาวน์โหลดอัปเดตอีกครั้ง")
            try:
                stage_manifest = _Manifest.model_validate(
                    json.loads((stage / "manifest.json").read_text(encoding="utf-8"))
                )
                actual_sha = await asyncio.to_thread(sha256_file, zip_path)
            except (OSError, ValueError, ValidationError, json.JSONDecodeError) as exc:
                raise UpdateError("อ่าน staging manifest/package ไม่ได้ — กรุณาดาวน์โหลดใหม่") from exc
            if actual_sha.lower() != stage_manifest.sha256.lower():
                self._status.downloaded = False
                self._status.state = "available"
                self._status.error = "SHA-256 ของ staging ไม่ตรง — ยกเลิก"
                raise UpdateError(self._status.error)
            try:
                SemVer.parse(version)
            except ValueError as exc:
                raise UpdateError("เวอร์ชันใน staging ไม่ถูกต้อง") from exc
            apply_record = {
                "version": version,
                "sha256": actual_sha.lower(),
                "requested_at": utcnow().isoformat(),
                "from_version": self.current_version,
            }
            _write_json_secretless(self.state_dir / "apply.json", apply_record)
            return self.status()

    def confirm_healthy(self) -> bool:
        """Called once the new app reaches lifespan startup; consumed at next launch."""

        applied_path = self.state_dir / "applied.json"
        if not applied_path.is_file():
            return False
        try:
            applied = json.loads(applied_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not isinstance(applied, dict) or str(applied.get("version")) != self.current_version:
            return False
        try:
            _write_json_secretless(
                self.state_dir / "health.json",
                {
                    "version": self.current_version,
                    "confirmed_at": utcnow().isoformat(),
                    "pid": os.getpid(),
                },
            )
        except OSError as exc:
            _log.warning("เขียน health confirmation ไม่สำเร็จ: %s", type(exc).__name__)
            return False
        return True


__all__ = ["SemVer", "UpdateError", "UpdateManager"]
