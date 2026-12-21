"""Thai console messages for the Windows .bat launchers.

Kept as a separate stdlib-only Python file so the .bat files stay ASCII-only
and work with any Windows console code page.
"""

from __future__ import annotations

import sys

_MESSAGES = {
    "setup_banner": """============================================================
  Nightcamp Assistant - ติดตั้งครั้งแรก (Setup)
============================================================

ระบบจะสร้าง .venv, ติดตั้ง packages (รวม QtWebEngine สำหรับโปรแกรมเดสก์ท็อป)
รวมทั้ง Chromium สำหรับโหมดเว็บเดิม และเตรียม config ให้อัตโนมัติ
ครั้งแรกต้องใช้อินเทอร์เน็ตและใช้เวลาสักครู่ - กรุณารอจนเสร็จ
""",
    "setup_done": """[OK] ติดตั้งเสร็จแล้ว

ต่อไป: ดับเบิลคลิก Start.bat เพื่อเปิดโปรแกรม Nightcamp Viewer
นี่คือโปรแกรมหน้าต่างจริงสำหรับเล่นหลายบัญชี ไม่ใช่หน้าเว็บ Dashboard
ในโปรแกรม กด "บัญชี" ที่แถบซ้ายเพื่อใส่ username/password และ URL ของ Nightcamp จริง
""",
    "start_banner": """============================================================
  Nightcamp Assistant - กำลังเริ่มระบบ
============================================================

หน้าต่างนี้คือตัวเซิร์ฟเวอร์ - ต้องเปิดค้างไว้ตลอดที่ใช้งาน
Dashboard จะเปิดใน browser อัตโนมัติเมื่อระบบพร้อม
ถ้าต้องการหยุด: กด Ctrl+C ในหน้าต่างนี้ หรือปิดหน้าต่างนี้
""",
    "start_stopped": "เซิร์ฟเวอร์หยุดทำงานแล้ว ปิดหน้าต่างนี้ได้",
    "start_failed": "เริ่มระบบไม่สำเร็จ - ดูข้อความด้านบน (ถ้าแก้ไม่ได้ ให้ปิดหน้าต่างแล้วดับเบิลคลิก Setup.bat อีกครั้ง)",
    "open_failed": "ยังเปิด Dashboard ไม่ได้ - ให้ดับเบิลคลิก Start.bat เพื่อเริ่มระบบก่อน",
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
