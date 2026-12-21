from __future__ import annotations

import hashlib
import json
import threading
import zipfile
from contextlib import contextmanager
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from nightcamp.core.config import UpdaterSettings
from nightcamp.updater.bootstrapper import bootstrap_before_start
from nightcamp.updater.update_manager import SemVer, UpdateError, UpdateManager


@contextmanager
def serve_directory(directory: Path):
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

    handler = partial(Handler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def make_release_zip(directory: Path, filename: str, version: str, extra: dict[str, str] | None = None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("launcher.py", f"# Nightcamp Assistant launcher {version}\n")
        archive.writestr("src/nightcamp/__init__.py", f'__version__ = "{version}"\n')
        for name, text in (extra or {}).items():
            archive.writestr(name, text)
    return target


def write_manifest(directory: Path, zip_name: str, version: str, *, sha: str | None = None, url: str | None = None) -> None:
    package = directory / zip_name
    manifest = {
        "schema": 1,
        "version": version,
        "channel": "stable",
        "published_at": "2026-12-21T10:00:00+00:00",
        "notes": f"Release {version}",
        "url": url or zip_name,
        "sha256": sha or hashlib.sha256(package.read_bytes()).hexdigest(),
        "size": package.stat().st_size,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def make_install_root(tmp_path: Path) -> Path:
    root = tmp_path / "install"
    (root / "src" / "nightcamp").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "launcher.py").write_text("# old launcher 0.1.0\n", encoding="utf-8")
    (root / "src" / "nightcamp" / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
    (root / "config" / "settings.yaml").write_text("server:\n  port: 8765\n", encoding="utf-8")
    return root


def make_manager(tmp_path: Path, base_url: str, current_version: str) -> UpdateManager:
    state = tmp_path / "data" / "updates"
    return UpdateManager(
        settings=UpdaterSettings(manifest_url=f"{base_url}/manifest.json", check_on_startup=True),
        current_version=current_version,
        state_dir=state,
        staging_dir=state / "staging",
        backup_dir=state / "backups",
        install_root=tmp_path / "install",
    )


def test_semver_validation_and_precedence() -> None:
    assert SemVer.parse("1.2.3") < SemVer.parse("1.2.4")
    assert SemVer.parse("1.2.3-alpha.2") < SemVer.parse("1.2.3-alpha.10") < SemVer.parse("1.2.3")
    assert SemVer.parse("1.2.3-alpha") < SemVer.parse("1.2.3-beta")
    assert SemVer.parse("1.2.3+build.1") == SemVer.parse("1.2.3+build.99")
    assert SemVer.parse("2.0.0") > SemVer.parse("1.99.99")
    for bad in ("1.2", "01.2.3", "1.2.3-01", "v1.2.3", "1.2.3.4", ""):
        with pytest.raises(ValueError):
            SemVer.parse(bad)


async def test_check_download_apply_confirm_and_rollback(tmp_path: Path) -> None:
    releases = tmp_path / "releases"
    root = make_install_root(tmp_path)
    state_dir = tmp_path / "data" / "updates"
    backup_dir = state_dir / "backups"
    make_release_zip(releases, "release-0.2.0.zip", "0.2.0", {"src/nightcamp/new_feature.py": "VALUE = 20\n"})
    write_manifest(releases, "release-0.2.0.zip", "0.2.0")

    with serve_directory(releases) as base_url:
        manager = make_manager(tmp_path, base_url, "0.1.0")
        status = await manager.check(force=True)
        assert status.available and status.latest_version == "0.2.0" and status.state == "available"
        status = await manager.download()
        assert status.downloaded and status.state == "staged"
        await manager.request_apply()
        assert (state_dir / "apply.json").is_file()

        result = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert result.applied is True and result.version == "0.2.0"
        assert '0.2.0' in (root / "src" / "nightcamp" / "__init__.py").read_text(encoding="utf-8")
        assert (root / "src" / "nightcamp" / "new_feature.py").is_file()
        assert (state_dir / "applied.json").is_file() and not (state_dir / "apply.json").exists()
        assert list(backup_dir.glob("v0.2.0-*.zip"))

        first_boot = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert not first_boot.applied and not first_boot.rolled_back
        assert json.loads((state_dir / "applied.json").read_text())["boots_attempted"] == 1

        # The new app's lifespan calls confirm_healthy() (simulated with a manager for the new version).
        assert make_manager(tmp_path, base_url, "0.2.0").confirm_healthy() is True
        final = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert not final.applied and not final.rolled_back
        assert not (state_dir / "applied.json").exists()
        assert json.loads((state_dir / "last_result.json").read_text())["status"] == "success"
        assert (state_dir / "last_backup.json").is_file()

        # A second update that never confirms health must roll back to 0.2.0, removing new files.
        make_release_zip(releases, "release-0.3.0.zip", "0.3.0", {"src/nightcamp/only_030.py": "BROKEN = True\n"})
        write_manifest(releases, "release-0.3.0.zip", "0.3.0")
        manager2 = make_manager(tmp_path, base_url, "0.2.0")
        await manager2.check(force=True)
        await manager2.download()
        await manager2.request_apply()
        applied = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert applied.applied is True and applied.version == "0.3.0"
        assert (root / "src" / "nightcamp" / "only_030.py").is_file()
        boot = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert not boot.rolled_back  # first boot of new code is allowed to start
        rolled = bootstrap_before_start(root, state_dir, backup_dir, max_uncompressed_bytes=10 * 1024 * 1024)
        assert rolled.rolled_back is True and rolled.version == "0.3.0"
        assert '0.2.0' in (root / "src" / "nightcamp" / "__init__.py").read_text(encoding="utf-8")
        assert not (root / "src" / "nightcamp" / "only_030.py").exists()
        assert not (state_dir / "applied.json").exists()
        assert json.loads((state_dir / "last_result.json").read_text())["status"] == "rolled_back"
        # Protected user config is preserved even though it existed before the backup.
        assert (root / "config" / "settings.yaml").read_text(encoding="utf-8") == "server:\n  port: 8765\n"


async def test_sha_mismatch_rejects_download(tmp_path: Path) -> None:
    releases = tmp_path / "releases"
    make_release_zip(releases, "release.zip", "0.2.0")
    write_manifest(releases, "release.zip", "0.2.0", sha="0" * 64)
    with serve_directory(releases) as base_url:
        manager = make_manager(tmp_path, base_url, "0.1.0")
        status = await manager.check(force=True)
        assert status.available
        with pytest.raises(UpdateError, match="SHA-256"):
            await manager.download()
        assert manager.status().downloaded is False
        assert not (pathlib_staging(tmp_path) / "0.2.0" / "package.zip").exists()


async def test_download_rejects_unsafe_archives(tmp_path: Path) -> None:
    releases = tmp_path / "releases"
    releases.mkdir()
    unsafe = releases / "unsafe.zip"
    with zipfile.ZipFile(unsafe, "w") as archive:
        archive.writestr("launcher.py", "# launcher\n")
        archive.writestr("src/nightcamp/__init__.py", '__version__ = "0.2.0"\n')
        archive.writestr("../escape.txt", "nope")
    write_manifest(releases, "unsafe.zip", "0.2.0")
    with serve_directory(releases) as base_url:
        manager = make_manager(tmp_path, base_url, "0.1.0")
        await manager.check(force=True)
        with pytest.raises(UpdateError, match="ไม่ผ่านการตรวจสอบ"):
            await manager.download()
        assert not (tmp_path / "escape.txt").exists()

    protected = releases / "protected.zip"
    with zipfile.ZipFile(protected, "w") as archive:
        archive.writestr("launcher.py", "# launcher\n")
        archive.writestr("src/nightcamp/__init__.py", '__version__ = "0.2.0"\n')
        archive.writestr("config/accounts.yaml", "accounts: []\n")
    write_manifest(releases, "protected.zip", "0.2.0")
    with serve_directory(releases) as base_url:
        manager = make_manager(tmp_path, base_url, "0.1.0")
        await manager.check(force=True)
        with pytest.raises(UpdateError, match="ไม่ผ่านการตรวจสอบ"):
            await manager.download()
        assert not (tmp_path / "install" / "config" / "accounts.yaml").exists()


def pathlib_staging(tmp_path: Path) -> Path:
    return tmp_path / "data" / "updates" / "staging"


async def test_github_release_source_resolves_manifest_and_asset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release_dir = tmp_path / "github-release"
    zip_name = "NightcampViewer-0.2.0.zip"
    make_release_zip(release_dir, zip_name, "0.2.0", {"src/nightcamp/new_feature.py": "VALUE = 20\n"})
    manifest = {
        "schema": 1,
        "version": "0.2.0",
        "channel": "stable",
        "published_at": "2026-12-21T10:00:00+00:00",
        "notes": "GitHub release test",
        "url": zip_name,
        "sha256": hashlib.sha256((release_dir / zip_name).read_bytes()).hexdigest(),
        "size": (release_dir / zip_name).stat().st_size,
    }
    manifest_bytes = json.dumps(manifest).encode("utf-8")
    zip_bytes = (release_dir / zip_name).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def _send(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - http.server API
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            if self.path == "/repos/owner/repo/releases?per_page=20":
                releases = [
                    {
                        "tag_name": "v0.2.0",
                        "draft": False,
                        "prerelease": False,
                        "assets": [
                            {
                                "name": "manifest.json",
                                "browser_download_url": f"{base}/download/manifest.json",
                            },
                            {
                                "name": zip_name,
                                "browser_download_url": f"{base}/download/{zip_name}",
                            },
                        ],
                    }
                ]
                self._send(json.dumps(releases).encode("utf-8"), "application/json")
            elif self.path == "/download/manifest.json":
                self._send(manifest_bytes, "application/json")
            elif self.path == "/download/" + zip_name:
                self._send(zip_bytes, "application/zip")
            else:
                self.send_error(404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("NIGHTCAMP_GITHUB_API_BASE", f"http://127.0.0.1:{server.server_address[1]}")
        state = tmp_path / "data" / "updates"
        manager = UpdateManager(
            settings=UpdaterSettings(github_repo="owner/repo", check_on_startup=True),
            current_version="0.1.0",
            state_dir=state,
            staging_dir=state / "staging",
            backup_dir=state / "backups",
            install_root=tmp_path / "install",
        )
        assert manager.configured
        status = await manager.check(force=True)
        assert status.available and status.latest_version == "0.2.0"
        assert status.notes == "GitHub release test"
        status = await manager.download()
        assert status.downloaded and status.state == "staged"
        assert (state / "staging" / "0.2.0" / "package.zip").is_file()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
