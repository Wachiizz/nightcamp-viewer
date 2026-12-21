"""One-time helper: connect this local repository to GitHub and push code + tags.

It does not create a GitHub account or repository for you. Create an *empty*
public repository on github.com first, then run this helper (or Publish to
GitHub.bat) and paste its https URL. Git will ask you to sign in if needed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass


def parse_repo_url(value: str) -> tuple[str, str, str]:
    """Return (https_git_url, owner, repo) from a GitHub URL or owner/repo."""

    text = value.strip()
    ssh = re.fullmatch(r"git@github\.com:([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?", text)
    if ssh:
        owner, repo = ssh.groups()
    else:
        if text.startswith("github.com/"):
            text = "https://" + text
        if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
            owner, repo = text.split("/", 1)
        else:
            match = re.fullmatch(
                r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?",
                text,
            )
            if not match:
                raise ValueError("URL ต้องเป็น https://github.com/<username>/<repository>")
            owner, repo = match.groups()
    repo = repo.removesuffix(".git")
    if not owner or not repo:
        raise ValueError("ไม่พบ owner/repository ใน URL")
    return f"https://github.com/{owner}/{repo}.git", owner, repo


def _git_env() -> dict[str, str]:
    """Git/GCM must not use this machine's broken Windows TEMP directory."""

    temp_dir = ROOT / "data" / "tmp" / "git"
    temp_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = str(temp_dir)
    env["TMP"] = str(temp_dir)
    # Never fall back to asking for a GitHub password in the black console:
    # Git Credential Manager handles GitHub sign-in through the browser.
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.setdefault("GCM_INTERACTIVE", "auto")
    return env


def run_git(args: list[str], *, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=capture,
        encoding="utf-8",
        errors="replace",
        env=_git_env(),
    )


def main() -> int:
    configure_stdio()
    print("============================================================")
    print("  Publish Nightcamp Viewer to GitHub")
    print("============================================================")
    print(
        "ก่อนเริ่ม: สร้าง repository เปล่า (Public) ที่ https://github.com/new\n"
        "ห้ามติ๊ก Add a README / .gitignore / license เพื่อให้ push ครั้งแรกไม่ชนกัน\n"
    )
    if not (ROOT / ".git").exists():
        print("ไม่พบ .git ในโฟลเดอร์นี้")
        return 1
    check = run_git(["rev-parse", "--is-inside-work-tree"], capture=True)
    if check.returncode != 0:
        print("ตรวจพบปัญหา git:", (check.stderr or check.stdout).strip())
        return 1
    if not run_git(["rev-parse", "--verify", "HEAD"], capture=True).returncode == 0:
        print("ยังไม่มี commit ใน repo — กรุณาติดต่อผู้พัฒนา")
        return 1
    existing = run_git(["remote", "get-url", "origin"], capture=True)
    existing_url = existing.stdout.strip() if existing.returncode == 0 else ""
    prompt = "วาง URL repository GitHub (เช่น https://github.com/name/nightcamp-viewer): "
    if existing_url:
        prompt = f"วาง URL repository GitHub [กด Enter เพื่อใช้ origin เดิม: {existing_url}]: "
    raw = input(prompt).strip() or existing_url
    if not raw:
        print("ยกเลิก")
        return 1
    try:
        git_url, owner, repo = parse_repo_url(raw)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return 1
    repo_slug = f"{owner}/{repo}"
    print(f"\nจะ push ไปที่: {repo_slug}\nURL: {git_url}")
    answer = input("ยืนยัน? พิมพ์ y แล้วกด Enter: ").strip().lower()
    if answer != "y":
        print("ยกเลิก")
        return 1

    if existing.returncode == 0:
        current = existing.stdout.strip()
        if current != git_url:
            result = run_git(["remote", "set-url", "origin", git_url])
            if result.returncode != 0:
                print("[ERROR] เปลี่ยน remote origin ไม่สำเร็จ")
                return 1
    else:
        result = run_git(["remote", "add", "origin", git_url])
        if result.returncode != 0:
            print("[ERROR] เพิ่ม remote ไม่สำเร็จ")
            return 1
    branch = run_git(["rev-parse", "--abbrev-ref", "HEAD"], capture=True).stdout.strip() or "master"
    print(f"\nกำลัง push branch {branch} + tag ไป GitHub ...")
    print("ถ้ามีหน้าต่าง browser ให้ login GitHub ขึ้น ให้เข้าสู่ระบบและอนุญาตตามขั้นตอน\n")
    result = run_git(["push", "-u", "origin", branch, "--tags"])
    if result.returncode != 0:
        print(
            "\n[ERROR] push ไม่สำเร็จ — ตรวจว่า repository เปล่าและคุณมีสิทธิ์เขียน\n"
            "ถ้า repo มี README อยู่แล้ว ให้สร้าง repo ใหม่แบบเปล่าแล้วรันใหม่อีกครั้ง"
        )
        return 1
    prefs_file = ROOT / "data" / "desktop" / "prefs.json"
    try:
        prefs = json.loads(prefs_file.read_text(encoding="utf-8")) if prefs_file.is_file() else {}
        if not isinstance(prefs, dict):
            prefs = {}
        prefs["github_repo"] = repo_slug
        prefs_file.parent.mkdir(parents=True, exist_ok=True)
        prefs_file.write_text(json.dumps(prefs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\nบันทึก github_repo={repo_slug} ในโปรแกรมแล้ว (เปิดโปรแกรมใหม่/กดอัปเดตเพื่อใช้งาน)")
    except OSError as exc:
        print(f"\npush สำเร็จ แต่บันทึกค่า GitHub repo ไม่ได้: {type(exc).__name__}")
        print(f"ไปตั้งค่าในโปรแกรม → ตั้งค่า → GitHub repository = {repo_slug}")
    print("\n[OK] push สำเร็จ! GitHub Actions จะเริ่มสร้าง Release จาก tag v…")
    print("เปิดหน้า https://github.com/" + repo_slug + "/actions เพื่อดูสถานะ (ใช้เวลาสักครู่)")
    print("เมื่อ Actions เสร็จ Refresh หน้า Releases แล้วเปิดโปรแกรม → กด 'อัปเดต'")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
