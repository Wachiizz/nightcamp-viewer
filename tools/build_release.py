"""Build a Nightcamp Viewer GitHub Release asset (zip + manifest.json).

The updater reads the manifest asset from the newest GitHub Release and then
downloads the zip resolved relative to that manifest URL.  Only application
files are packaged; config working files, data, logs and .env are never included.

Usage:
    python tools/build_release.py --version 0.3.1 --notes "Fix ..."
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE_ROOT_FILES = (
    "launcher.py",
    "launcher_desktop.py",
    "launcher_messages.py",
    "Setup.bat",
    "Start.bat",
    "Legacy Web Dashboard.bat",
    "Legacy Open Dashboard.bat",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "README.md",
    "README_WEB_LEGACY.md",
)
INCLUDE_TREES = ("src/nightcamp", "docs")
INCLUDE_CONFIG_EXAMPLES = (
    "config/settings.example.yaml",
    "config/accounts.example.yaml",
    "config/selectors.example.yaml",
    "config/macros.example.yaml",
)


def _collect_files() -> list[Path]:
    files: list[Path] = []
    for name in INCLUDE_ROOT_FILES:
        path = ROOT / name
        if path.is_file():
            files.append(path)
    for tree in INCLUDE_TREES:
        base = ROOT / tree
        if base.is_dir():
            files.extend(
                path
                for path in sorted(base.rglob("*"))
                if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
            )
    files.extend(ROOT / name for name in INCLUDE_CONFIG_EXAMPLES if (ROOT / name).is_file())
    return files


def build(version: str, notes: str, output_dir: Path, channel: str = "stable") -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f"NightcampViewer-{version}.zip"
    zip_path = output_dir / zip_name
    files = _collect_files()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            arcname = path.relative_to(ROOT).as_posix()
            archive.write(path, arcname)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    manifest = {
        "schema": 1,
        "version": version,
        "channel": channel,
        "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "notes": notes[:8000],
        "url": zip_name,
        "sha256": digest,
        "size": zip_path.stat().st_size,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return zip_path, manifest_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Nightcamp Viewer GitHub Release assets")
    parser.add_argument("--version", required=True, help="SemVer ของ release เช่น 0.3.1")
    parser.add_argument("--notes", default="", help="release notes (ไม่เกิน 8000 ตัวอักษร)")
    parser.add_argument("--channel", choices=["stable", "beta"], default="stable")
    parser.add_argument("--output-dir", default="dist", help="โฟลเดอร์ปลายทาง (default: dist)")
    args = parser.parse_args(argv)
    try:
        zip_path, manifest_path = build(
            args.version.strip().lstrip("v"),
            args.notes,
            (ROOT / args.output_dir).resolve(),
            args.channel,
        )
    except Exception as exc:
        print(f"[ERROR] build release ไม่สำเร็จ: {exc}")
        return 1
    print(f"[OK] {zip_path}")
    print(f"[OK] {manifest_path}")
    print(f"     size={zip_path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

