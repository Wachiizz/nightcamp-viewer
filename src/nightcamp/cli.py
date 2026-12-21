"""Command line interface for Nightcamp Assistant."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import __version__
from .core.accounts import AccountStore, AccountStoreError
from .core.config import (
    PROJECT_ROOT,
    ConfigError,
    load_accounts_file,
    load_macros,
    load_selectors,
    load_settings,
)
from .core.secrets import resolve_secret
from .core.vault import Credential, CredentialVault, VaultError

_CONFIG_FILES = {
    "settings": ("settings.example.yaml", "settings.yaml"),
    "accounts": ("accounts.example.yaml", "accounts.yaml"),
    "selectors": ("selectors.example.yaml", "selectors.yaml"),
    "macros": ("macros.example.yaml", "macros.yaml"),
}


def configure_stdio() -> None:
    """Use UTF-8 for captured/legacy Windows consoles so Thai output never crashes."""

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


def _add_config(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--config",
        default=None,
        metavar="PATH",
        help="path ของ settings.yaml (ค่าเริ่มต้น: config/settings.yaml หรือ env NIGHTCAMP_CONFIG)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="launcher.py",
        description="Nightcamp Assistant — manual multi-boxing convenience tools (ไม่ใช่ auto-bot)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "เริ่มระบบพร้อม auto-update/rollback:  python launcher.py serve --config config/settings.yaml\n"
            "เริ่มครั้งแรก:                      python launcher.py init\n"
            "ตั้ง credential:                   python launcher.py vault set acc01 --username demo01\n"
            "นำเข้าบัญชีจาก CSV:               python launcher.py accounts import-csv accounts.csv"
        ),
    )
    parser.add_argument("--version", action="version", version=f"Nightcamp Assistant {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = sub.add_parser("init", help="คัดลอก config ตัวอย่างเป็น config ใช้งานจริง")
    p.set_defaults(func=_cmd_init)

    p = sub.add_parser("serve", help="เริ่ม worker/standalone/hub ตาม network.mode (แนะนำให้รันผ่าน launcher.py)")
    _add_config(p)
    p.set_defaults(func=_cmd_serve)

    p = sub.add_parser("validate", help="ตรวจ settings/accounts/selectors/macros ทั้งหมด")
    _add_config(p)
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser("token", help="แสดง/สร้าง API token หรือ pairing token")
    _add_config(p)
    p.add_argument("--role", choices=["api", "pairing"], default="api")
    p.add_argument("--url", action="store_true", help="แสดง Dashboard URL (สำหรับ role=api)")
    p.set_defaults(func=_cmd_token)

    p = sub.add_parser("dashboard", help="เปิด Dashboard URL (รอให้เซิร์ฟเวอร์พร้อมแล้วเปิด browser ให้ได้)")
    _add_config(p)
    p.add_argument("--open", action="store_true", help="เปิด URL ใน browser เริ่มต้นของเครื่อง")
    p.add_argument("--wait", type=float, default=0.0, metavar="SECONDS", help="รอเซิร์ฟเวอร์พร้อมสูงสุดกี่วินาที")
    p.set_defaults(func=_cmd_dashboard)

    p = sub.add_parser("discover", help="ค้นหา Hub ใน LAN ด้วย UDP broadcast")
    _add_config(p)
    p.add_argument("--timeout", type=float, default=None, help="เวลารอ (วินาที)")
    p.set_defaults(func=_cmd_discover)

    p = sub.add_parser("check-update", help="ตรวจ manifest และเลือกดาวน์โหลดแพ็กเกจ")
    _add_config(p)
    p.add_argument("--download", action="store_true", help="ดาวน์โหลดและตรวจ SHA-256 หลังพบเวอร์ชันใหม่")
    p.set_defaults(func=_cmd_check_update)

    p = sub.add_parser("rollback", help="คืนไฟล์จาก backup ของ update ล่าสุด (ต้องหยุดระบบก่อน)")
    _add_config(p)
    p.add_argument("--yes", action="store_true", help="ไม่ต้องยืนยัน")
    p.set_defaults(func=_cmd_rollback)

    p = sub.add_parser("about", help="แสดงเวอร์ชันและตำแหน่งโปรเจกต์")
    p.set_defaults(func=_cmd_about)
    p = sub.add_parser("version", help="แสดงเวอร์ชัน")
    p.set_defaults(func=lambda _: _print_version())

    vault = sub.add_parser("vault", help="จัดการ credential vault (Fernet + SQLite)")
    vault_sub = vault.add_subparsers(dest="vault_command", required=True)
    vs = vault_sub.add_parser("set", help="เพิ่ม/แก้ไข credential (รหัสผ่านถามแบบซ่อนหรืออ่านจาก stdin)")
    _add_config(vs)
    vs.add_argument("name", help="credential_ref เช่น acc01")
    vs.add_argument("--username", default=None)
    vs.add_argument("--password-stdin", action="store_true", help="อ่านรหัสผ่าน 1 บรรทัดจาก stdin")
    vs.add_argument("--pin-note", default="", help="บันทึก PIN (ระวัง: อาจอยู่ใน shell history)")
    vs.add_argument("--twofa-note", default="", help="บันทึกโน้ต 2FA (ระวัง: อาจอยู่ใน shell history)")
    vs.set_defaults(func=_cmd_vault_set)
    vl = vault_sub.add_parser("list", help="แสดงชื่อ credential (ไม่แสดงรหัสผ่าน)")
    _add_config(vl)
    vl.set_defaults(func=_cmd_vault_list)
    vd = vault_sub.add_parser("delete", help="ลบ credential")
    _add_config(vd)
    vd.add_argument("name")
    vd.add_argument("--yes", action="store_true")
    vd.set_defaults(func=_cmd_vault_delete)

    accounts = sub.add_parser("accounts", help="จัดการรายการบัญชี (YAML/CSV)")
    accounts_sub = accounts.add_subparsers(dest="accounts_command", required=True)
    al = accounts_sub.add_parser("list", help="แสดงบัญชีทั้งหมดจาก YAML")
    _add_config(al)
    al.set_defaults(func=_cmd_accounts_list)
    ai = accounts_sub.add_parser("import-csv", help="นำเข้า/อัปเดตบัญชีจาก CSV (รหัสผ่านเก็บใน vault)")
    _add_config(ai)
    ai.add_argument("csv_file", help="ไฟล์ CSV (header: username จำเป็น; ดู README)")
    ai.set_defaults(func=_cmd_accounts_import_csv)
    ae = accounts_sub.add_parser("export-csv", help="ส่งออก metadata บัญชีเป็น CSV (ไม่รวมรหัสผ่าน)")
    _add_config(ae)
    ae.add_argument("csv_file")
    ae.set_defaults(func=_cmd_accounts_export_csv)
    return parser


def _cmd_init(args: argparse.Namespace) -> int:
    config_dir = PROJECT_ROOT / "config"
    copied: list[str] = []
    skipped: list[str] = []
    for _key, (source_name, target_name) in _CONFIG_FILES.items():
        source = config_dir / source_name
        target = config_dir / target_name
        if not source.is_file():
            print(f"ไม่พบไฟล์ตัวอย่าง {source}", file=sys.stderr)
            return 2
        if target.exists():
            skipped.append(target_name)
            continue
        shutil.copyfile(source, target)
        copied.append(target_name)
    print("[OK] config ที่พร้อมใช้งาน: " + str(config_dir))
    if copied:
        print("  คัดลอก: " + ", ".join(copied))
    if skipped:
        print("  มีอยู่แล้ว (ไม่เขียนทับ): " + ", ".join(skipped))
    loaded = load_settings(config_dir / "settings.yaml")
    accounts = load_accounts_file(loaded.paths.accounts_file)
    selectors = load_selectors(loaded.paths.selectors_file)
    macros = load_macros(loaded.paths.macros_file)
    print(
        f"  ตรวจ config ผ่าน: {len(accounts)} accounts, {len(macros.macros)} quick macros, "
        f"{sum(len(getattr(selectors, name)) for name in ('login_username', 'logged_in'))} login selectors"
    )
    print("\nขั้นตอนต่อไป:")
    print("  1) เพิ่ม/แก้บัญชีผ่าน Dashboard หรือตั้ง credential ด้วย:")
    print("       python launcher.py vault set acc01 --username demo01")
    print("  2) เริ่มระบบ:  python launcher.py serve --config config/settings.yaml")
    print("  3) เปิด Dashboard:  python launcher.py token --role api --url")
    print("  (โหมดทดลองใช้ simulator: เปิด URL ที่แสดงหลังจากเริ่มระบบ แล้วเพิ่มบัญชีหรือใช้ acc01 ที่ตั้งไว้)")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    accounts = load_accounts_file(loaded.paths.accounts_file)
    selectors = load_selectors(loaded.paths.selectors_file)
    macros = load_macros(loaded.paths.macros_file)
    print(f"[OK] settings: {loaded.paths.config_file}")
    print(f"     accounts: {len(accounts)} ({', '.join(a.id for a in accounts) or '-'})")
    print(f"     quick macros: {len(macros.macros)} ({', '.join(m.id for m in macros.macros) or '-'})")
    print(f"     selectors: login_form={len(selectors.login_form)}, logged_in={len(selectors.logged_in)}")
    print(f"     mode: {loaded.settings.network.mode} | data: {loaded.paths.data_dir}")
    print("     ไม่มี vision/OCR/auto-play ในชุดนี้ — ใช้ DOM selectors และผู้ใช้สั่ง input เอง")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    from .network.hub_server import serve_hub
    from .network.worker_server import serve_worker

    loaded = load_settings(args.config)
    if loaded.settings.network.mode == "hub":
        code = asyncio.run(serve_hub(loaded))
    else:
        code = asyncio.run(serve_worker(loaded))
    if code == 75:
        print(
            "ระบบขอรีสตาร์ตเพื่อติดตั้งอัปเดต — กรุณาใช้ `python launcher.py serve` "
            "เพื่อให้ bootstrap ติดตั้งและ rollback ได้อัตโนมัติ",
            file=sys.stderr,
        )
    return int(code)


def _dashboard_base(loaded: Any) -> str:
    server = loaded.settings.server
    if server.public_url:
        return server.public_url.rstrip("/") + "/"
    host = server.host
    if host in {"0.0.0.0", "::"}:
        host = "127.0.0.1"
    return f"http://{host}:{server.port}/"


def _dashboard_url(loaded: Any, token: str) -> str:
    return f"{_dashboard_base(loaded)}#token={quote(token, safe='')}"


def _wait_for_health(base_url: str, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    health_url = f"{base_url}api/health"
    while True:
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as response:
                if response.status == 200:
                    return True
        except (OSError, urllib.error.URLError, ValueError):
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.4)


def _cmd_dashboard(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    token = resolve_secret(loaded.settings.server.auth_token, loaded.paths.api_token_file)
    base = _dashboard_base(loaded)
    url = _dashboard_url(loaded, token)
    if args.wait and args.wait > 0:
        print("กำลังรอ Worker/Hub พร้อมให้บริการ...", flush=True)
        if not _wait_for_health(base, args.wait):
            print(
                f"[ERROR] เซิร์ฟเวอร์ยังไม่พร้อมที่ {base} ภายใน {args.wait:g} วินาที — "
                "เริ่ม Start.bat หรือ launcher.py serve ก่อน",
                file=sys.stderr,
            )
            return 1
    print(f"Dashboard: {url}")
    if args.open:
        if os.environ.get("NIGHTCAMP_NO_BROWSER", "").strip():
            print("NIGHTCAMP_NO_BROWSER ตั้งไว้ — ไม่เปิด browser อัตโนมัติ")
            return 0
        opened = webbrowser.open(url, new=2)
        if opened:
            print("เปิด Dashboard ใน browser เริ่มต้นแล้ว")
        else:
            print("เปิด browser อัตโนมัติไม่ได้ — คัดลอก URL ด้านบนไปเปิดเอง")
    return 0


def _cmd_token(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    if args.role == "api":
        token = resolve_secret(loaded.settings.server.auth_token, loaded.paths.api_token_file)
        print(token)
        print(f"Dashboard: {_dashboard_url(loaded, token)}")
        print("เก็บ token นี้เป็นความลับ — หน้าเว็บจะถามครั้งแรกและเก็บไว้ใน sessionStorage")
        return 0
    cfg = loaded.settings
    configured = cfg.network.pairing_token.strip()
    if cfg.network.mode == "hub":
        token = resolve_secret(configured, loaded.paths.pairing_token_file)
        print(token)
        print("คัดลอกค่านี้ไปที่ worker: network.pairing_token หรือ env NIGHTCAMP_PAIRING_TOKEN")
        return 0
    if configured or os.environ.get("NIGHTCAMP_PAIRING_TOKEN", "").strip():
        print(cfg.network.pairing_token.strip() or os.environ["NIGHTCAMP_PAIRING_TOKEN"].strip())
        return 0
    print(
        "worker ยังไม่มี pairing token — ให้รัน `python launcher.py token --role pairing` บน Hub "
        "แล้วนำค่ามาใส่ network.pairing_token (หรือ env NIGHTCAMP_PAIRING_TOKEN) ของ worker",
        file=sys.stderr,
    )
    return 2


def _cmd_discover(args: argparse.Namespace) -> int:
    from .network.discovery import DiscoveryError, discover_hubs

    loaded = load_settings(args.config)
    net = loaded.settings.network
    timeout = args.timeout if args.timeout is not None else net.discovery_timeout_seconds
    try:
        hubs = asyncio.run(
            discover_hubs(
                port=net.discovery_port,
                broadcast_address=net.discovery_broadcast,
                timeout=timeout,
            )
        )
    except DiscoveryError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    if not hubs:
        print(
            f"ไม่พบ Hub ใน LAN (UDP {net.discovery_port}) — ตรวจ firewall UDP, Wi-Fi/LAN เดียวกัน "
            "หรือตั้ง network.hub_url ใน worker"
        )
        return 1
    for hub in hubs:
        print(f"Hub: {hub.name} | http://{hub.host}:{hub.port} | version {hub.version or '?'}")
    return 0


def _cmd_check_update(args: argparse.Namespace) -> int:
    from .updater.update_manager import UpdateManager

    loaded = load_settings(args.config)
    paths = loaded.paths
    manager = UpdateManager(
        settings=loaded.settings.updater,
        current_version=__version__,
        state_dir=paths.update_state_dir,
        staging_dir=paths.update_staging_dir,
        backup_dir=paths.update_backup_dir,
        install_root=paths.install_root,
    )
    if not manager.configured:
        print("updater ปิดอยู่ (ตั้ง updater.manifest_url ใน settings.yaml ก่อน)")
        return 0
    status = asyncio.run(manager.check(force=True))
    print(f"state={status.state} current={status.current_version} latest={status.latest_version or '-'}")
    if status.available:
        print(f"มีเวอร์ชันใหม่ {status.latest_version}: {status.notes or '(ไม่มี release notes)'}")
    if args.download and status.available and not status.downloaded:
        status = asyncio.run(manager.download())
        print(f"ดาวน์โหลด/ตรวจสอบแล้ว: state={status.state} downloaded={status.downloaded}")
    return 0


def _cmd_rollback(args: argparse.Namespace) -> int:
    from .updater.bootstrapper import BootstrapError, rollback_last_backup

    loaded = load_settings(args.config)
    if not args.yes:
        answer = input("คืนไฟล์จาก backup ของ update ล่าสุด? พิมพ์ ROLLBACK เพื่อยืนยัน: ").strip()
        if answer != "ROLLBACK":
            print("ยกเลิก")
            return 1
    try:
        message = rollback_last_backup(
            loaded.paths.install_root,
            loaded.paths.update_state_dir,
            loaded.paths.update_backup_dir,
            max_uncompressed_bytes=loaded.settings.updater.max_uncompressed_mb * 1024 * 1024,
        )
    except BootstrapError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(message)
    print("กรุณารีสตาร์ตโปรแกรม — แนะนำ `python launcher.py rollback` เพื่อคืนค่าและเริ่มเซิร์ฟเวอร์ต่อ")
    return 0


def _open_vault(loaded: Any) -> CredentialVault:
    return CredentialVault(loaded.paths.vault_db, loaded.paths.vault_key, key_env=loaded.settings.vault.key_env)


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
        if not password:
            raise VaultError("รหัสผ่านจาก stdin ว่างเปล่า")
        return password
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Password (อีกครั้ง): ")
    if first != second:
        raise VaultError("รหัสผ่านทั้งสองครั้งไม่ตรงกัน")
    if not first:
        raise VaultError("รหัสผ่านว่างเปล่าไม่ได้")
    return first


def _cmd_vault_set(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    with _open_vault(loaded) as vault:
        username = args.username
        if username is None:
            username = input("Username: ").strip()
        if not username:
            raise VaultError("ต้องระบุ username")
        password = _read_password(args.password_stdin)
        vault.set(
            args.name,
            Credential(
                username=username,
                password=password,
                pin_note=args.pin_note,
                twofa_note=args.twofa_note,
            ),
        )
    print(f"บันทึก credential {args.name!r} ใน vault แล้ว (เข้ารหัส Fernet; ไม่แสดงรหัสผ่าน)")
    return 0


def _cmd_vault_list(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    with _open_vault(loaded) as vault:
        names = vault.list_names()
    if not names:
        print("vault ยังไม่มีรายการ")
        return 0
    refs = {account.credential_name for account in load_accounts_file(loaded.paths.accounts_file)}
    for name in names:
        print(f"{name}  {'(ใช้โดย account)' if name in refs else ''}")
    return 0


def _cmd_vault_delete(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    if not args.yes:
        answer = input(f"ลบ credential {args.name!r}? พิมพ์ DELETE เพื่อยืนยัน: ").strip()
        if answer != "DELETE":
            print("ยกเลิก")
            return 1
    with _open_vault(loaded) as vault:
        existed = vault.delete(args.name)
    print("ลบแล้ว" if existed else "ไม่พบ credential นี้")
    return 0 if existed else 1


def _cmd_accounts_list(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    accounts = load_accounts_file(loaded.paths.accounts_file)
    if not accounts:
        print("ยังไม่มีบัญชี")
        return 0
    print(f"ทั้งหมด {len(accounts)} บัญชี")
    for account in accounts:
        marker = "*" if account.role == "main" else " "
        flags = "enabled" if account.enabled else "disabled"
        tags = ",".join(account.tags) or "-"
        print(f" {marker} {account.id:<16} {account.username:<20} {flags:<8} tags={tags}")
    return 0


def _cmd_accounts_import_csv(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    path = Path(args.csv_file).expanduser()
    if not path.is_file():
        print(f"[ERROR] ไม่พบไฟล์ CSV: {path}", file=sys.stderr)
        return 2
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        print(f"[ERROR] อ่าน CSV ไม่ได้: {exc}", file=sys.stderr)
        return 2
    with _open_vault(loaded) as vault:
        store = AccountStore(loaded.paths.accounts_file, vault)
        summary = store.import_csv(text, default_game_url=loaded.settings.runtime.game_url)
    print(
        f"imported={summary.imported} updated={summary.updated} skipped={summary.skipped} "
        f"credentials_saved={summary.credentials_saved}"
    )
    for warning in summary.warnings:
        print(f"  warning: {warning}")
    for error in summary.errors:
        print(f"  error: {error}", file=sys.stderr)
    return 0 if summary.errors == [] else 1


def _cmd_accounts_export_csv(args: argparse.Namespace) -> int:
    loaded = load_settings(args.config)
    with _open_vault(loaded) as vault:
        store = AccountStore(loaded.paths.accounts_file, vault)
        text = store.export_csv()
    target = Path(args.csv_file).expanduser()
    target.write_text(text, encoding="utf-8-sig", newline="")
    print(f"ส่งออก {len(store.list_accounts())} บัญชี (ไม่รวมรหัสผ่าน) → {target}")
    return 0


def _cmd_about(args: argparse.Namespace) -> int:
    print(f"Nightcamp Assistant {__version__}")
    print(f"project root: {PROJECT_ROOT}")
    print(f"Python: {sys.version.split()[0]} | {sys.platform}")
    print("เครื่องมือช่วย multi-boxing แบบผู้เล่นสั่งเอง — ไม่มี vision/OCR/auto-farm/auto-reconnect")
    print("ใช้กับบัญชีที่คุณมีสิทธิ์ และปฏิบัติตามข้อกำหนดของเกม/ผู้ให้บริการ")
    return 0


def _print_version() -> int:
    print(__version__)
    return 0


def main(argv: list[str] | None = None) -> int:
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (ConfigError, VaultError, AccountStoreError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nยกเลิกโดยผู้ใช้", file=sys.stderr)
        return 130


__all__ = ["build_parser", "configure_stdio", "main"]
