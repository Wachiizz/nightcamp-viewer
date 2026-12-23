# Nightcamp Viewer

โปรแกรมเดสก์ท็อปสำหรับเปิด **Nightcamp** หลายบัญชีในหน้าต่างเดียว — ฝังหน้า `https://play.nightcamp.app/` จริง ไม่ได้สร้างเกม และไม่มีบอท/OCR/auto-farm ในตัว

![Nightcamp Viewer](docs/desktop-preview.png)

## ติดตั้งสำหรับแจกให้คนอื่น (ไม่ต้องมี Python)

> **นโยบายตั้งแต่ v0.3.5:** release ใหม่จะเป็น **source เท่านั้น** — ตัวติดตั้ง `NightcampViewer-Setup-0.3.5.exe` เป็นรุ่นสุดท้ายและไม่ถูกอัปเดตอีก

1. เปิด https://github.com/Wachiizz/nightcamp-viewer/releases/latest
2. ดาวน์โหลด **`NightcampViewer-Setup-0.3.4.exe`**
3. ดับเบิลคลิก → Next → Install → เปิดจาก shortcut **Nightcamp Viewer**
4. เพิ่มบัญชี Nightcamp ของตัวเองผ่าน **เมนู → เพิ่มบัญชีใหม่** หรือ **＋ เพิ่มจอ**

ตัวติดตั้งฝัง Python + QtWebEngine + config ตัวอย่างไว้ครบ; ไม่มีข้อมูลบัญชี/รหัสผ่านของใครติดไป  
เป็นไฟล์ unsigned — Windows อาจขึ้น SmartScreen ให้กด **More info → Run anyway** ครั้งแรก

## รันจาก source (สำหรับพัฒนา)

1. ครั้งแรก: ดับเบิลคลิก **`Setup.bat`**
2. เปิดโปรแกรม: ดับเบิลคลิก **`Start.bat`**
3. ใส่บัญชีจริง: แถบซ้าย **บัญชี** → แก้ไข `acc01` (หรือกด **🔑 บันทึกรหัส** ที่แถบหน้าจอ) → ใส่ password → บันทึก
4. หลังล็อกอินครั้งแรก โปรแกรมจะจำ session และกรอก/กดเข้าสู่ระบบให้เองเมื่อเจอหน้า login

## ฟีเจอร์

- **Sidebar 2 ชั้น** — แถบไอคอนซ้าย (หลายจอ / จอเดียว, แถบ, ตั้งค่า, เมนู) + แผง “จอ” พับได้; กดปุ่ม “แถบ” หรือ `Ctrl+B` เพื่อย่อ/ขยาย
- ในแผง “จอ” แสดงจอที่เปิดพร้อมสถานะ; คลิกเพื่อสลับจอ, ปุ่ม `⋯` เพื่อปิดจอหรือแก้ไขบัญชี; `＋ เพิ่มจอ` เลือกเปิดบัญชี/เพิ่มบัญชีใหม่
- `Alt+1…9` สลับจอ, `F5` โหลดใหม่; ยุบแผงแล้วเหลือเฉพาะแถบไอคอนซ้าย
- คีย์ลัดเพิ่มเติม: `Ctrl+R` รีเฟรชจอ, `Ctrl+Shift+R` รีเฟรชทุกจอ, `Ctrl+D` สลับหลายจอ/จอเดียว, `Ctrl+N` เพิ่มจอ, `Ctrl+Shift+A` เพิ่มบัญชี, `Ctrl+,` ตั้งค่า, `Ctrl+Shift+U` ตรวจอัปเดต, `F1` ดูคีย์ลัดทั้งหมด
- ในหัวจอแต่ละจอ: ปิดเสียงเฉพาะจอ, ปุ่มขวดทดลอง **🧪 ส่งบิลด์ไป Lab (Jamesmer)**, ซูม/เปลี่ยน URL/เปิดเบราว์เซอร์นอก/ย้ายจอ/ล้างแคชอย่างปลอดภัย ในเมนู `⋯`
- **ล้างแคชจอนี้** ล้างเฉพาะ HTTP cache — ไม่ลบคุกกี้ รหัสผ่าน vault หรือการตั้งค่าเกม; **ส่งบิลด์ไป Lab** อ่านข้อมูลตัวละครจากหน้าเกมแล้วเปิด lab ของ Jamesmer ในเบราว์เซอร์ภายนอก
- สถานะ: จุดบนแท็บ (เทา/ฟ้า/เขียว/แดง), สถานะในแถบแต่ละจอ, แถบสถานะรวมด้านล่าง
- **Auto-login จาก vault** — รหัสผ่านเก็บเข้ารหัสใน `data/vault.db`; ไม่เก็บ plaintext ใน YAML/CSV/log; ปิด auto-login รายบัญชีได้ที่หน้าต่างแก้ไขบัญชี
- **ไม่บังหน้าเว็บด้วย loading overlay** — แสดงหน้าเว็บทันทีระหว่างโหลด เหมือน Meow View (เหลือสถานะเล็ก ๆ บนหัวจอ)
- **อัปเดตผ่าน GitHub Releases** — ตรวจ/ดาวน์โหลด/ติดตั้งได้จาก **ตั้งค่า → ตรวจสอบอัปเดตตอนนี้**; ถ้ามีเวอร์ชันใหม่จะขึ้น glass notification ที่มุมขวาบน / ถ้าเวอร์ชันใหม่เปิดไม่ได้จะ rollback ให้เอง; ไม่มีปุ่มลัดมุมขวาบนแล้ว
- ธีมดำ–น้ำเงินกรม–อินดิโก้, หน้าต่างโปรแกรมจริงไม่มี console ค้าง

## ข้อมูลส่วนตัว

- `config/accounts.yaml` (ชื่อ/username), `data/vault.db` (รหัสผ่านเข้ารหัส), `data/desktop/profiles/` (cookies/session) ถูก ignore และไม่ถูกใส่ในไฟล์อัปเดต
- **ห้าม commit ไฟล์ใน `data/` หรือ config ตัวจริง**; ภาพ preview ใน repo ใช้ชื่อบัญชีสมมติ
- ถ้าใช้ Google login/2FA/captcha ต้องยืนยันในหน้าเกมเอง

## GitHub / อัปเดต

- Repo: https://github.com/Wachiizz/nightcamp-viewer
- การตั้งค่าครั้งแรกอยู่ใน [docs/GITHUB_SETUP_TH.md](docs/GITHUB_SETUP_TH.md)
- ออกเวอร์ชันใหม่: แก้ `__version__` (`src/nightcamp/__init__.py`) + `version` (`pyproject.toml`) → commit → `git tag vX.Y.Z` → `git push origin main --tags`
- workflow `.github/workflows/release.yml` จะสร้าง Release (`manifest.json` + `NightcampViewer-X.Y.Z.zip`) ให้เอง

## แก้ปัญหา

| อาการ | แก้ |
|---|---|
| เปิดไม่ขึ้น | ดู `logs/desktop-startup.log`; รัน `Setup.bat` อีกครั้ง |
| login ไม่ผ่าน | ตรวจอีเมล/รหัสในหน้าจอบัญชี; ถ้าใช้ Google/2FA ต้องทำเอง |
| ไม่มีปุ่มอัปเดต | ต้องมี release ใหม่กว่าเวอร์ชันปัจจุบัน; ตรวจ repo ใน **ตั้งค่า** |

## ทดสอบ (สำหรับผู้พัฒนา)

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tools tests launcher_desktop.py launcher.py
```


## WebView2 engine (v0.4.0)

รุ่นใหม่ย้ายเอนจินเป็น Microsoft Edge WebView2 อยู่ที่โฟลเดอร์ `webview2/` — เปิด `webview2/NightcampViewerWV2.exe` (build ใหม่ได้ด้วย `webview2/build.bat`) โทนสีและไอคอน Nightcamp เดิม ข้อมูลอยู่ที่ `%LOCALAPPDATA%\NightcampViewerWV2`
