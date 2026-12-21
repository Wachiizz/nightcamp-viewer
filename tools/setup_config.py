"""Prepare the small working config for Nightcamp Viewer (used by Setup.bat)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PAIRS = (
    ("settings.example.yaml", "settings.yaml"),
    ("accounts.example.yaml", "accounts.yaml"),
)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass
    config_dir = ROOT / "config"
    for source_name, target_name in PAIRS:
        source = config_dir / source_name
        target = config_dir / target_name
        if not source.is_file():
            print(f"[ERROR] ไม่พบไฟล์ตัวอย่าง {source}")
            return 2
        if target.exists():
            print(f"[OK] มีอยู่แล้ว: config/{target_name}")
        else:
            shutil.copyfile(source, target)
            print(f"[OK] สร้าง: config/{target_name}")
    try:
        from nightcamp.core.accounts import AccountStoreError
        from nightcamp.core.config import ConfigError, load_accounts_file, load_settings
        from nightcamp.core.vault import VaultError
        from nightcamp.desktop.context import DesktopContext

        loaded = load_settings(config_dir / "settings.yaml", root=ROOT)
        accounts = load_accounts_file(loaded.paths.accounts_file)
        print(f"[OK] ตรวจ config ผ่าน: {len(accounts)} บัญชี")
        context = DesktopContext(ROOT)
        context.close()
    except (ConfigError, AccountStoreError, VaultError, OSError, ValueError) as exc:
        print(f"[ERROR] ตรวจ config ไม่ผ่าน: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

