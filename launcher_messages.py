"""Thai console messages for Setup.bat (the .bat files stay ASCII-only)."""

from __future__ import annotations

import sys

_MESSAGES = {
    "setup_banner": """============================================================
  Nightcamp Viewer - ติดตั้งครั้งแรก (Setup)
============================================================

ระบบจะสร้าง .venv และติดตั้ง QtWebEngine สำหรับโปรแกรมเดสก์ท็อป
ครั้งแรกต้องใช้อินเทอร์เน็ตและใช้เวลาสักครู่ - กรุณารอจนเสร็จ
""",
    "setup_done": """[OK] ติดตั้งเสร็จแล้ว

ต่อไป: ดับเบิลคลิก Start.bat เพื่อเปิดโปรแกรม Nightcamp Viewer
ครั้งแรกในโปรแกรม กดปุ่ม 🔑 ที่แถบหน้าจอเพื่อบันทึกรหัสผ่าน (เก็บใน vault)
""",
}


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError, OSError):
            pass
    args = sys.argv[1:] if argv is None else argv
    key = args[0] if args else ""
    text = _MESSAGES.get(key)
    if text is None:
        print(f"Unknown message key: {key!r}", file=sys.stderr)
        return 2
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
