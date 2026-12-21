# Nightcamp Viewer — โปรแกรมเล่นหลายบัญชีแบบเดสก์ท็อป

**Nightcamp Viewer** คือโปรแกรม Windows หน้าต่างเดสก์ท็อปจริง (ไม่ใช่เว็บ Dashboard) สำหรับเปิดหน้าเกม **Nightcamp** หลายบัญชีพร้อมกันในหน้าต่างเดียว แบบที่เห็นในภาพตัวอย่าง `Meow View`: แถวแท็บด้านบน แสดงหน้าเกมจริงแบบเคียงข้างกันหลายจอ แต่ละบัญชีมี Chromium profile / cookies / session แยกกัน

> เป้าหมายของโปรเจกต์ยังเป็นเครื่องมือช่วยผู้เล่น **สั่งเองทุกครั้ง** — ไม่มี computer vision, OCR, auto-farm loop, auto-play หรือ auto-reconnect หน้าเกม
>
> URL เกมเริ่มต้น: **https://play.nightcamp.app/**

![ตัวอย่างหน้าตาโปรแกรม Nightcamp Viewer](docs/desktop-preview.png)

*(ภาพตัวอย่างหน้าต่างโปรแกรมกับหน้า Nightcamp จริง — ธีมดำ/น้ำเงินกรม/อินดิโก้)*

---

## เริ่มใช้งานแบบดับเบิลคลิก

| ไฟล์ | ใช้เมื่อไหร่ |
|---|---|
| **`Setup.bat`** | **ครั้งแรกครั้งเดียว** — ติดตั้ง Python packages (รวม QtWebEngine สำหรับโปรแกรมเดสก์ท็อป) และ Chromium สำหรับโหมดเว็บเดิม แล้วเตรียม config |
| **`Start.bat`** | **ใช้ทุกครั้ง** — เปิดหน้าต่างโปรแกรม **Nightcamp Viewer** โดยตรง (ไม่มีหน้าต่าง console ค้าง) |
| `Legacy Web Dashboard.bat` + `Legacy Open Dashboard.bat` | โหมดเว็บ Dashboard เดิม (ดูหัวข้อ Legacy ด้านล่าง) |

1. ดับเบิลคลิก **`Setup.bat`** แล้วรอจนเห็น `[OK] ติดตั้งเสร็จแล้ว`
2. ดับเบิลคลิก **`Start.bat`** → หน้าต่างโปรแกรม **Nightcamp Viewer** จะเปิดขึ้น
3. ในโปรแกรม กด **บัญชี** ที่แถบด้านซ้าย → แก้ไขแต่ละบัญชี ใส่ **username / password ของ Nightcamp จริง** (และ URL ถ้าต้องการ)
4. ในแต่ละจอ เลือกเซิร์ฟเวอร์/กดเข้าสู่ระบบในหน้าเกมตามปกติ — ระบบจะจำ cookies/session ไว้ใน profile ของบัญชีนั้น
5. ปิดโปรแกรมด้วยปุ่ม `X` ที่หน้าต่างหลัก

> บัญชีเริ่มต้น 4 รายการ (`acc01`–`acc04`) เป็น **ข้อมูลตัวอย่าง** (username `demo01`–`demo04`) — ต้องเปลี่ยนเป็นบัญชีจริงผ่านหน้าจอ **บัญชี** ก่อนใช้กับ Nightcamp จริง
>
> ถ้าเปิดโปรแกรมไม่ขึ้น ดูไฟล์ `logs/desktop-startup.log` หรือ `logs/desktop.log` แล้วลองรัน `Setup.bat` อีกครั้ง

### Requirements

- Windows 10/11 64-bit
- Python 3.11 ขึ้นไป (ทดสอบบน Python 3.13)
- อินเทอร์เน็ตสำหรับติดตั้งครั้งแรก และสำหรับเล่นเกม
- แนะนำ GPU เครื่องนี้ GTX 1050 ขึ้นไป; โปรแกรมใช้ QtWebEngine (Chromium 140) แบบมี GPU
- packages: ดู `requirements.txt` (เพิ่ม `PySide6-Essentials`, `PySide6-Addons`, `PySide6-WebEngine`, `shiboken6` เวอร์ชัน 6.12.1)

ติดตั้งเองผ่าน command line (ถ้าไม่ใช้ `.bat`):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe launcher.py init
.\.venv\Scripts\python.exe launcher_desktop.py
```

---

## หน้าตาและการใช้งาน

- **แท็บด้านบน = หน้าจอที่เปิดอยู่** แต่ละแท็บมีหมายเลข (1, 2, 3…) และชื่อบัญชี คลิกแท็บเพื่อโฟกัสจอนั้น (`Alt+1…9` สลับได้)
- ปุ่ม **`+`** ด้านขวาของแท็บ → เลือกบัญชีที่ยังไม่แสดง เพื่อเพิ่มหน้าจอใหม่
- ปุ่ม **`×`** บนแท็บ → ปิดหน้าจอนั้น (ไม่ลบบัญชี; session ยังถูกเก็บไว้ เปิดใหม่ได้)
- แถบ **หลายจอ | จอเดียว** ด้านขวาบน:
  - **หลายจอ** = แสดงทุกแท็บที่เปิดอยู่เคียงข้างกัน (แบบภาพ `Meow View`)
  - **จอเดียว** = แสดงบัญชีที่เลือกเต็มพื้นที่; ใช้ dropdown ด้านบนหรือคลิกแท็บเพื่อสลับบัญชีได้ทุกบัญชี (บัญชีที่ยังไม่เปิดจะถูกเพิ่มเป็นแท็บให้อัตโนมัติ) — เหมาะกับจอเล็ก/โน้ตบุ๊ก
- ปุ่ม **⋯** ด้านขวาบน → เมนูย่อย: แบ่งเท่า ๆ กัน · โหลดทุกจอ · เพิ่มหน้าจอบัญชี · จัดการบัญชี · ตรวจสอบอัปเดต · ตั้งค่า (ทำให้แถบบนโล่งขึ้น)
- **F5** → โหลดจอที่โฟกัส; `Alt+1…9` → สลับจอ
- แถบเครื่องมือเหนือหน้าจอเกมแต่ละจอ:
  - **🔑** = ถ้ามีรหัสใน vault จะกรอกอีเมล/รหัสผ่านและกด “เข้าสู่ระบบ” (หรือ “เข้าเกม”) ให้ทันที; ถ้ายังไม่มีรหัส จะเปิดหน้าต่างให้ใส่ Password ครั้งเดียวแล้วบันทึก
  - **⌂** = กลับหน้าแรกของ URL เกมของบัญชีนั้น
  - **⟳** = โหลดหน้าใหม่
- **แถบด้านซ้าย**: จอเกม · บัญชี · เพิ่ม · โหลดใหม่ · อัปเดต · ตั้งค่า
  - **บัญชี** → หน้าต่างจัดการบัญชี: เพิ่ม / แก้ไข / ลบ / แสดงบนหน้าจอ; แก้ `username`, `password`, `ชื่อที่แสดง`, `URL`, `role`, `tags`, เปิด/ปิดใช้งาน
  - **ตั้งค่า** → เปลี่ยน URL เกมเริ่มต้น / เปิดโฟลเดอร์ข้อมูล
- **สถานะรวม**: จุดสถานะบนแท็บ (เทา = ยังไม่เปิด, ฟ้า = กำลังโหลด, เขียวมิ้นต์ = พร้อม, แดง = ผิดพลาด), แถบสถานะด้านล่างแสดงบัญชีที่โฟกัส · โฮสต์ · สถานะหน้า, โหมดจอ, จำนวนจอพร้อม/กำลังโหลด/ผิดพลาด
- **ปุ่มอัปเดต** ที่แถบซ้าย — ตรวจ GitHub Releases และแจ้งเตือนเมื่อมีเวอร์ชันใหม่ (ดูหัวข้อถัดไป)
- **การลบบัญชี** จะปิดหน้าจอของบัญชีนั้น ลบข้อมูล profile/login และ credential ใน vault (เมื่อไม่มีบัญชีอื่นใช้รหัสเดียวกัน)

### ล็อกอินอัตโนมัติ / จำเซสชัน

1. **ครั้งแรกเท่านั้น:** กด **🔑 บันทึกรหัส** ที่แถบเหนือหน้าจอเกมของบัญชี แล้วใส่ Password ในหน้าต่างที่เปิดขึ้น → บันทึก (หรือเข้าที่ **บัญชี → แก้ไข → Password** ก็ได้)
2. โปรแกรมเก็บอีเมล/รหัสผ่านแบบเข้ารหัสใน `data/vault.db` — **ไม่เก็บ plaintext ใน YAML/CSV** และไม่แสดงใน log
3. เปิดบัญชีทิ้งไว้: เมื่อหน้า **เข้าสู่ระบบ** ของ Nightcamp ปรากฏ (เช่น `.cs-user`, `.cs-pass`, ปุ่ม `.cs-ok`) โปรแกรมจะกรอกอีเมล/รหัสผ่านแล้วกด **เข้าสู่ระบบ** ให้เอง; ถ้าอยู่ที่หน้าเลือกเซิร์ฟเวอร์จะคลิก **เข้าเกม** ให้ก่อนหนึ่งครั้ง (ค่า `auto_login: true` เป็นค่าเริ่มต้นของแต่ละบัญชี)
4. หลังเข้าสู่ระบบสำเร็จ browser profile ของบัญชีนั้นจะจำ cookies/session/localStorage ไว้ใน `data/desktop/profiles/<id>` — เปิดโปรแกรมใหม่ไม่ต้องล็อกอินซ้ำจนกว่า session เกมจะหมดอายุ
5. ถ้า session หมดอายุและหน้า login กลับมา ระบบจะใช้รหัสใน vault ให้อัตโนมัติอีกครั้ง; ถ้ารหัสผิดจะไม่พยายามซ้ำถี่ ๆ (กันบัญชีถูกล็อก) — กด 🔑 หรือโหลดหน้าใหม่เพื่อลองใหม่
6. ปิด auto-login เฉพาะบัญชีได้ที่ **บัญชี → แก้ไข → checkbox “ล็อกอินอัตโนมัติ (ใช้รหัสใน vault)”**

**ข้อจำกัด:** ปุ่ม **ดำเนินการต่อโดยใช้ Google** / OAuth popup, captcha, 2FA และการยืนยันทางอีเมล ต้องทำด้วยมือในหน้าจอเกม (โปรแกรมไม่หลบเลี่ยงและไม่แก้ captcha) — แนะนำใช้การล็อกอินด้วยอีเมล+รหัสผ่านที่เก็บใน vault เพื่อให้ auto-login ทำงานได้เต็มที่

### URL เกม

- URL เริ่มต้นอยู่ใน `config/settings.yaml` → `runtime.game_url` (ตั้งเป็น `https://play.nightcamp.app/` แล้ว)
- บัญชีใดระบุ `game_url` ของตัวเองในหน้าจัดการบัญชี → ใช้ค่านั้นก่อน
- เปลี่ยน URL เริ่มต้นได้ในหน้าตั้งค่าของโปรแกรม (บันทึกใน `data/desktop/prefs.json`)

### Session / ข้อมูลที่เก็บ

| ข้อมูล | ตำแหน่ง |
|---|---|
| รายชื่อบัญชี | `config/accounts.yaml` (ไม่เก็บรหัสผ่าน) |
| รหัสผ่าน (Fernet + SQLite) | `data/vault.db` + `data/secrets/vault.key` หรือ env `NIGHTCAMP_VAULT_KEY` |
| Chromium profile / cookies / login session | `data/desktop/profiles/<account_id>/profile` |
| cache ของ QtWebEngine | `data/desktop/profiles/<account_id>/cache` |
| ค่าเริ่มต้นของโปรแกรม (URL, แท็บที่เปิด, ขนาดหน้าต่าง) | `data/desktop/prefs.json` |
| log | `logs/desktop.log`, `logs/desktop-startup.log` |

แต่ละบัญชีใช้ `QWebEngineProfile` แยกกัน (คนละ cookies/localStorage/session) และเป็นแบบ persistent — ล็อกอินครั้งเดียวแล้วเปิดใหม่ยังอยู่จนกว่า session จะหมดอายุ

---

## อัปเดตอัตโนมัติผ่าน GitHub Releases

โปรแกรมมีระบบอัปเดตในตัว: **ตรวจ GitHub Releases ตอนเปิดโปรแกรม → กดปุ่ม “มีอัปเดต” ที่แถบซ้าย → ดาวน์โหลดและตรวจ SHA-256 → รีสตาร์ตและติดตั้ง → ถ้าเวอร์ชันใหม่เปิดไม่สำเร็จจะ rollback อัตโนมัติ**  
เครื่องอื่นใช้ repo เดียวกัน จึงไม่ต้องส่งไฟล์/ลงเวอร์ชันใหม่ให้ทุกเครื่องเอง

### ตั้งค่าครั้งแรก (ทำครั้งเดียว)

1. สร้าง GitHub repository (แนะนำ public) แล้ว push โปรเจกต์นี้ขึ้นไป — ไฟล์ workflow อยู่ที่ `.github/workflows/release.yml` แล้ว
2. ในโปรแกรม เปิด **ตั้งค่า** → ช่อง **GitHub repository (owner/repository)** ใส่ เช่น `yourname/nightcamp-viewer` → บันทึก  
   (หรือแก้ `config/settings.yaml` → `updater.github_repo: "yourname/nightcamp-viewer"` — ค่าในหน้าตั้งค่าจะเก็บใน `data/desktop/prefs.json` ของเครื่องนั้น)
3. ทำแบบเดียวกันบนเครื่องอื่น (หรือคัดลอก `data/desktop/prefs.json` ไปวางโดยแก้ URL/แท็บตามต้องการ)

### ออกเวอร์ชันใหม่

1. แก้ `__version__` ใน `src/nightcamp/__init__.py` และ `version` ใน `pyproject.toml` (เช่น `0.3.1`)
2. commit + push แล้วสร้าง/push tag:

```powershell
git tag v0.3.1
git push origin v0.3.1
```

3. GitHub Actions (`Release Nightcamp Viewer`, triggers เมื่อมี tag `v*`) จะรัน `tools/build_release.py` แล้ว publish GitHub Release ที่มี asset:
   - `manifest.json` — version, notes, sha256, size, url (`NightcampViewer-0.3.1.zip`)
   - `NightcampViewer-0.3.1.zip` — source/launcher/docs (ไม่มี `data/`, `logs/`, working config, `.env`)
4. เครื่องอื่นเปิดโปรแกรม → ตรวจเจอ release ใหม่ → ปุ่ม **อัปเดต** ทางซ้ายขึ้นสีฟ้า/“มีอัปเดต” → กด → ดาวน์โหลดและติดตั้ง

### กลไกที่ใช้

- `updater.github_repo` → เรียก GitHub Releases API หา release ล่าสุดของ channel (`stable`; ถ้าเป็น `beta` จะรวม prerelease) → โหลด `manifest.json`
- `UpdateManager` (ใช้ร่วมกับ Legacy) ตรวจ SemVer, ดาวน์โหลด zip, ตรวจ SHA-256/ขนาด, ตรวจความปลอดภัยของ archive (path traversal/protected files)
- staging อยู่ที่ `data/updates/staging/<version>/`; `apply.json` ถูกเขียนเมื่อพร้อม
- `launcher_desktop.py` เรียก bootstrapper แบบ stdlib-only **ก่อน import แอป** เพื่อสำรองไฟล์เดิม → ทับไฟล์ใหม่ → เริ่มโปรแกรมใหม่; แอปใหม่ต้องผ่าน `confirm_healthy()` ไม่งั้นครั้งถัดไปจะ rollback อัตโนมัติ
- `Start.bat` ไม่ต้องเปลี่ยน; หลังติดตั้งแล้ว เครื่องอื่นเพียงเปิดโปรแกรมตามปกติ
- **dependency ใหม่**: ถ้าเวอร์ชันใหม่อัปเดต `requirements.txt` ควรอัปเดต dependency ใน `.venv` ด้วย (release zip ไม่ได้ฝัง `.venv`); ระบบนี้เหมาะกับการเปลี่ยนโค้ด/UI เป็นหลัก — ถ้าเพิ่ม dependency ให้แจ้งหรือรัน `Setup.bat` อีกครั้งบนเครื่องนั้น

**หมายเหตุ:** ตอนนี้ยังไม่ได้ตั้ง `github_repo` จริง เพราะยังไม่มี GitHub repository ของคุณในเครื่องนี้ — ไฟล์ workflow และ build script พร้อมใช้แล้ว  
**วิธีตั้ง GitHub แบบทีละขั้น (สำหรับมือใหม่) อยู่ใน [docs/GITHUB_SETUP_TH.md](docs/GITHUB_SETUP_TH.md)** — ใช้ `Publish to GitHub.bat` ช่วย push โค้ดและบันทึก `github_repo`

--- 

## สิ่งที่ทดสอบแล้ว

- เปิดโปรแกรมเดสก์ท็อปจริงผ่าน `Start.bat` → มีหน้าต่างชื่อ **Nightcamp Viewer**, แท็บ 2 จอ, process `QtWebEngineProcess` ทำงาน
- โหลดหน้า **https://play.nightcamp.app/** ด้วย QtWebEngine สำเร็จ — ถึงหน้าเลือกเซิร์ฟเวอร์ของ Nightcamp (`Night Camp v0.3…`, ปุ่ม `เข้าเกม`/`เลือกเซิร์ฟเวอร์`) 
- สร้างแท็บ/จอเพิ่ม, ปิดจอ, สลับโฟกัส, **สลับโหมดหลายจอ ↔ จอเดียว**, แถบสถานะรวม/จุดสถานะบนแท็บ, บันทึก/คืนค่าแท็บ โหมดจอ และขนาดหน้าต่าง
- หน้าจัดการบัญชีแสดงบัญชีทั้งหมด; เพิ่ม/แก้/ลบและ vault ทำงานจากระบบเดิม
- หน้าตรวจอัปเดตกับ GitHub API จำลอง: พบ v0.4.0, แสดง notes, ปุ่มดาวน์โหลดพร้อมใช้งาน; build release zip ผ่าน bootstrapper inspection
- unit tests: **19 tests** (vault, accounts/CSV, broadcaster, updater/GitHub Releases, desktop context) — ตรวจล่าสุดด้วย `pytest` (ดูหัวข้อทดสอบท้ายไฟล์)

**ยังไม่ได้ทดสอบ:** การล็อกอิน Nightcamp จริงด้วย username/password ของคุณ (ไม่มีรหัสจริงในระบบทดสอบ) — หน้าเกมจริงโหลดได้ถึงหน้าเลือกเซิร์ฟเวอร์แล้ว; การกรอกรหัส/login และ captcha ต้องทำด้วยมือในหน้าจอโปรแกรม

---

## ข้อจำกัด / ความต่างจากเว็บ Dashboard เดิม

เดสก์ท็อป **Nightcamp Viewer** แทนที่หน้าจอหลักแบบเว็บเดิม แต่ยังเก็บโค้ด/ตัวรันเว็บไว้เป็น **Legacy**:

- ฟีเจอร์ **input broadcast, Quick Macros, resource monitor ต่อบัญชี, LAN Hub/Worker, pairing token และ auto-updater ผ่าน `launcher.py`** ยังอยู่ใน **Legacy Web Dashboard** (`Legacy Web Dashboard.bat`) — **ยังไม่ได้ย้ายมาไว้ในหน้าต่างเดสก์ท็อป** 
- ในเดสก์ท็อป แต่ละจอเป็นหน้าเว็บจริงในตัว ควบคุมด้วย mouse/keyboard ของ Windows ตามปกติ (คลิกหน้าจอเพื่อโฟกัส; แป้นพิมพ์ไปยังจอที่โฟกัส) — ไม่มี auto-farm/bot ในเกม, ไม่มี OCR/vision; มีเฉพาะ **auto-login ที่คุณเปิดใช้และเก็บรหัสใน vault เอง** 
- auto-login ใช้ DOM ของหน้า login Nightcamp ปัจจุบัน (`.cs-user`, `.cs-pass`, `.cs-ok`) และปุ่มเข้าเกม `.ss-go`; ถ้าเกมเปลี่ยนหน้า/ใช้ Google/2FA ต้องกรอกเองในหน้าเกม
- Desktop app ปิด Chromium sandbox (`QTWEBENGINE_DISABLE_SANDBOX=1`) เพราะ Windows เครื่องนี้จำกัดการเขียน AppData/Temp ของ browser process — ใช้กับเว็บ Nightcamp ที่เชื่อถือได้เท่านั้น อย่าเปิดเว็บอื่นในหน้าต่างนี้
- Temp ของ browser ถูกชี้ไปที่ `data/tmp` เพราะ Temp ของ Windows เครื่องนี้เขียนไม่ได้ (EPERM) — โปรแกรมจัดการให้อัตโนมัติ
- หน้าตาโปรแกรมยังไม่เหมือน `Meow View` 100% (เช่น ไม่มีรายการเพื่อน/ตัวละคร/การตั้งค่าเกมในแถบซ้าย) — เป็นโครง multi-view/แท็บ/บัญชี ตามภาพตัวอย่าง

### Legacy Web Dashboard (ไม่ใช่ค่าเริ่มต้น)

ถ้าต้องการใช้ฟีเจอร์เว็บเดิม เช่น broadcast ปุ่มไปหลายบัญชี, Quick Macro, LAN Hub + Worker, resource monitor:

1. ดับเบิลคลิก `Legacy Web Dashboard.bat` (จะเปิด Worker + Dashboard บน `http://127.0.0.1:8765`)
2. ดับเบิลคลิก `Legacy Open Dashboard.bat` เพื่อเปิดหน้าเว็บ

รายละเอียดทั้งหมดของโหมดเว็บ (Hub/Worker, firewall, updater ฯลฯ) อยู่ใน [README_WEB_LEGACY.md](README_WEB_LEGACY.md) — โหมดเว็บใช้ Playwright Chromium และ `.browsers` แยกจากเดสก์ท็อป

---

## โครงสร้างที่เพิ่มใหม่

```text
launcher_desktop.py                 # entrypoint ของโปรแกรม (รันด้วย pythonw จาก Start.bat)
Start.bat                           # เปิด Nightcamp Viewer (เดสก์ท็อป)
Setup.bat                           # ติดตั้งครั้งแรก
Legacy Web Dashboard.bat            # โหมดเว็บเดิม
Legacy Open Dashboard.bat           # เปิด Dashboard เว็บเดิม
src/nightcamp/desktop/
├── __init__.py
├── main.py                         # QApplication, theme, lock, startup
├── context.py                      # accounts/vault/prefs + URL เริ่มต้น
├── window.py                       # MainWindow, Sidebar, PaneTab, GamePane (QtWebEngine)
├── dialogs.py                      # AccountEditDialog, AccountManagerDialog, SettingsDialog
├── updates.py                      # UpdateWorker / UpdateRunner / UpdateDialog (GitHub Releases)
├── theme.py                        # dark navy / indigo theme
└── assets/logo.svg                 # ไอคอนโปรแกรม (ภูเขา + ดวงจันทร์)
tests/test_desktop_context.py       # URL/prefs ของ desktop
docs/desktop-preview.png            # ภาพตัวอย่างหน้าตาโปรแกรม
tools/build_release.py              # สร้าง zip + manifest สำหรับ GitHub Release
.github/workflows/release.yml       # CI: build & publish release เมื่อ push tag v*
Publish to GitHub.bat               # ตัวช่วย push ครั้งแรก + ตั้ง github_repo
tools/publish_github.py             # โค้ดของตัวช่วย publish
docs/GITHUB_SETUP_TH.md             # คู่มือ GitHub แบบละเอียด
```

โค้ดเดิมของเว็บ (`src/nightcamp/network`, `browser`, `macros`, `updater`, `ui/static`, `launcher.py`, `cli.py`) ยังอยู่ทั้งหมดสำหรับ Legacy; การเรียก `launcher.py` / `python -m nightcamp.desktop` ใช้ได้ตามปกติ (desktop entry = `launcher_desktop.py` สำหรับ pythonw)

---

## แก้ปัญหาเบื้องต้น

| อาการ | ตรวจสอบ/แก้ไข |
|---|---|
| ดับเบิลคลิก `Start.bat` แล้วไม่มีอะไรขึ้น | ดู `logs/desktop-startup.log`; ตรวจว่า `.venv` มี PySide6 — รัน `Setup.bat` อีกครั้ง |
| หน้าต่างขึ้น `เปิด Nightcamp Viewer ไม่ได้` | config/accounts/vault โหลดไม่ได้ — รัน `Setup.bat` หรือตรวจข้อความใน log |
| โหลด Nightcamp ไม่ได้ | ตรวจอินเทอร์เน็ต; ลองกด `⟳` หรือ `⌂`; ดูว่า URL ในหน้าตั้งค่าถูกต้อง |
| หน้า login ไม่มีชื่อผู้ใช้/รหัสผ่านให้กรอก | หน้าเกมอาจให้เลือกเซิร์ฟเวอร์/ยืนยันตัวตนผ่านเว็บอื่นก่อน — ทำในหน้าจอเกมตามปกติ |
| อยากใช้ broadcast / Quick Macro / LAN Hub | ใช้ `Legacy Web Dashboard.bat` (คนละโหมดกับเดสก์ท็อป) |
| เปิดโปรแกรมซ้ำสองครั้ง | ระบบมี lock อยู่แล้ว — ครั้งที่สองจะแจ้งว่าเปิดอยู่ |

---

## ทดสอบ

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src launcher.py launcher_desktop.py launcher_messages.py tests
node --check src\nightcamp\ui\static\app.js
```

ใช้กับบัญชีที่คุณมีสิทธิ์ และปฏิบัติตามข้อกำหนดการใช้งานของ Nightcamp/ผู้ให้บริการ — โปรเจกต์นี้ไม่แก้ captcha, ไม่หลบเลี่ยง anti-cheat และไม่เล่นเกมแทนคุณ
