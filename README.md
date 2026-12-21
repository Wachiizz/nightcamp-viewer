# Nightcamp Viewer

โปรแกรมเดสก์ท็อปสำหรับเปิด **Nightcamp** หลายบัญชีในหน้าต่างเดียว — ฝังหน้า `https://play.nightcamp.app/` จริง ไม่ได้สร้างเกม และไม่มีบอท/OCR/auto-farm ในตัว

![Nightcamp Viewer](docs/desktop-preview.png)

## ใช้งาน

1. ครั้งแรก: ดับเบิลคลิก **`Setup.bat`**
2. เปิดโปรแกรม: ดับเบิลคลิก **`Start.bat`**
3. ใส่บัญชีจริง: แถบซ้าย **บัญชี** → แก้ไข `acc01` (หรือกด **🔑 บันทึกรหัส** ที่แถบหน้าจอ) → ใส่ password → บันทึก
4. หลังล็อกอินครั้งแรก โปรแกรมจะจำ session และกรอก/กดเข้าสู่ระบบให้เองเมื่อเจอหน้า login

## ฟีเจอร์

- **หลายจอ / จอเดียว** — กดสลับได้มุมขวาบน; โหมดจอเดียวเลือกบัญชีจาก dropdown ได้ทุกบัญชี
- แท็บ = หน้าจอที่เปิด, ปุ่ม `+` เพิ่มจอ, คลิกแท็บเพื่อโฟกัส, `Alt+1…9` สลับจอ, `F5` โหลดใหม่
- สถานะ: จุดบนแท็บ (เทา/ฟ้า/เขียว/แดง), สถานะในแถบแต่ละจอ, แถบสถานะรวมด้านล่าง
- **Auto-login จาก vault** — รหัสผ่านเก็บเข้ารหัสใน `data/vault.db`; ไม่เก็บ plaintext ใน YAML/CSV/log; ปิด auto-login รายบัญชีได้ที่หน้าต่างแก้ไขบัญชี
- **อัปเดตผ่าน GitHub Releases** — ปุ่ม **อัปเดต** แถบซ้าย; ตรวจ/ดาวน์โหลด/ตรวจ SHA-256/ติดตั้งเมื่อรีสตาร์ท; ถ้าเวอร์ชันใหม่เปิดไม่ได้จะ rollback ให้เอง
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
