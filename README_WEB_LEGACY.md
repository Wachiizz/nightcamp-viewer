> **Legacy Web Dashboard คู่มือเดิม** — ปัจจุบันค่าเริ่มต้นของโปรเจกต์คือโปรแกรมเดสก์ท็อป **Nightcamp Viewer** (ดู [README.md](README.md))
> โหมดเว็บนี้ยังใช้ได้ผ่าน `Legacy Web Dashboard.bat` / `Legacy Open Dashboard.bat` หรือ `python launcher.py serve`
> เมื่อคู่มือนี้เขียนว่า `Start.bat` / `Open Dashboard.bat` ให้ใช้ไฟล์ Legacy ที่ตรงกันแทน

# Nightcamp Assistant

**Multi-Boxing Convenience Assistant สำหรับ Nightcamp** — เครื่องมือช่วยเปิดหลายบัญชี เลือกดูหน้าจอ ส่งคีย์/คลิก และใช้ Quick Macro แบบที่ **ผู้เล่นเป็นคนกดเองทุกครั้ง**

> โปรเจกต์นี้ไม่ใช่ auto-bot: ไม่มี computer vision, OCR, auto-farm loop, autonomous state machine, auto-reconnect เกม หรือระบบเล็ง/หลบหลีกใด ๆ  
> ใช้กับบัญชีที่คุณมีสิทธิ์ และตรวจสอบข้อกำหนดการใช้งานของ Nightcamp/ผู้ให้บริการก่อนใช้งานอัตโนมัติทุกครั้ง

---

## 1. สิ่งที่ได้ในชุดนี้

| ด้าน | ความสามารถ |
|---|---|
| บัญชี | เพิ่ม/แก้/ลบผ่าน Dashboard, แก้ `accounts.yaml`, นำเข้า/ส่งออก CSV, **ไม่จำกัดจำนวนบัญชีในโค้ด** (เท่าที่เครื่องไหว) |
| Credential | Fernet + SQLite vault, กรอกรหัสผ่านอัตโนมัติผ่าน DOM selectors, ใช้ browser profile/session เดิม |
| หน้าจอ | Grid / Flexible layout, คลิกเพื่อโฟกัส, ดับเบิลคลิกเพื่อขยาย, สลับโฟกัสด้วยคีย์บอร์ด |
| Live View | CDP screencast แบบ on-demand (JPEG/WebP, 2–10 FPS), หยุดสตรีมเมื่อซ่อนแท็บ/ไม่มองเห็นการ์ด |
| Input | Target ได้หลายแบบ: โฟกัส, บัญชีเดียว, กลุ่ม/tag, ทุกบัญชีออนไลน์, ทุกการ์ดที่มองเห็น; คิวเดียว + rate limit |
| Quick Macros | ปุ่มที่ผู้ใช้กดเอง เช่น Toggle AUTO, กลับค่าย (คีย์ X), คอมโบ → กำหนดใน `config/macros.yaml` |
| Monitor | สถานะออนไลน์/ออฟไลน์, lifecycle (ทำงาน/ประหยัด CPU/พักหน้าจอ), CPU/RAM ต่อ Chromium process, ปุ่มเริ่ม/ปิด/รีสตาร์ต |
| LAN | Worker บนเครื่องเกม + Hub บน Main PC ผ่าน FastAPI REST + WebSocket + pairing token + UDP discovery |
| Updater | ตรวจ `manifest.json`, ตรวจ semantic version + SHA-256, staging, backup, apply ตอนรีสตาร์ตผ่าน `launcher.py`, rollback อัตโนมัติ |

**สิ่งที่ถูกยกเลิกจากแนวทางเดิมแล้ว:** โมดูล `vision/`, `OCR`, `automation/state_machine.py`, `perception.py`, `worker.py` แบบ auto-play และ dependency อย่าง OpenCV/NumPy/Tesseract ถูกถอดออกจากโปรเจกต์และ `pyproject.toml` แล้ว

### สถานะการทดสอบ

- ทดสอบกับ **simulator ที่มากับโปรเจกต์** ด้วย Chromium จริงผ่าน Playwright: login + จำ session, CDP screencast, freeze hidden, broadcast, Quick Macro, ปุ่มลัด, ขยายหน้าจอ, เพิ่ม/ลบ/แก้บัญชีผ่าน UI
- ทดสอบ LAN แบบ Hub + Worker จริง: pairing, snapshot, เริ่ม 4 บัญชีผ่าน Hub ตามคิว, broadcast ตาม tag, live view ส่งเฟรมผ่าน Hub
- Unit tests: vault, config/accounts/CSV, input broadcaster/quick macro, updater/bootstrapper (รวม SHA mismatch, zip traversal, protected files, rollback)
- **ยังไม่ได้ทดสอบกับ Nightcamp ตัวจริง**: ค่า DOM selectors เริ่มต้นถูกทำมาให้ตรงกับ simulator ต้อง calibrate กับหน้าเกมจริงก่อนใช้งาน (ดูหัวข้อ 8)

---

## 1.1 เริ่มแบบดับเบิลคลิก (Windows `.bat`)

ไม่ต้องพิมพ์คำสั่งเอง — ใช้ไฟล์สามตัวนี้ที่โฟลเดอร์โปรเจกต์:

| ไฟล์ | ใช้เมื่อไหร่ |
|---|---|
| `Setup.bat` | **ครั้งแรกครั้งเดียว** (หรือหลังย้ายโฟลเดอร์/อัปเดต dependency) — สร้าง `.venv`, ติดตั้ง packages, ติดตั้ง Chromium, และ `launcher.py init` |
| `Start.bat` | **ใช้ทุกครั้งที่เล่น** — เริ่ม Worker/Hub และเปิด Dashboard ใน browser ให้อัตโนมัติ |
| `Open Dashboard.bat` | เปิดหน้าจอซ้ำเมื่อเซิร์ฟเวอร์ทำงานอยู่แล้ว (เช่น เผลอปิดแท็บ) |

ขั้นตอนสำหรับผู้เริ่ม:

1. ดับเบิลคลิก **`Setup.bat`** รอจนเห็น `[OK] ติดตั้งเสร็จแล้ว` (ต้องใช้อินเทอร์เน็ตครั้งแรก)
2. ดับเบิลคลิก **`Start.bat`** แล้ว **เปิดหน้าต่างนี้ค้างไว้ตลอดที่เล่น** — อย่าปิดหน้าต่างสีดำ
3. browser จะเปิด Dashboard ให้เอง (ถ้าไม่เปิด ให้ดับเบิลคลิก `Open Dashboard.bat`)
4. ใน Dashboard กดไอคอน **ดินสอบนการ์ดบัญชี** เพื่อใส่ username/password ของจริง (รหัสผ่านเก็บใน vault) หรือกด **เพิ่มบัญชี**
5. เล่นเสร็จ: กด `Ctrl+C` ในหน้าต่าง `Start.bat` หรือปิดหน้าต่างนั้น

`Setup.bat` / `Start.bat` ตั้ง `PLAYWRIGHT_BROWSERS_PATH` ไปที่ `.browsers` ของโปรเจกต์ให้เอง และถ้ายังไม่มี `.venv` หรือ Chromium จะเรียก Setup ให้อัตโนมัติ  
ครั้งแรกอาจต้องใช้อินเทอร์เน็ตเพื่อติดตั้ง dependency; หลังจากนั้นเปิดได้แบบออฟไลน์ (ยกเว้นฟีเจอร์ updater)

---

## 2. โครงสร้างโปรเจกต์

```text
nightcamp-assistant/
├── launcher.py                       # entrypoint + bootstrap/update/rollback
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── config/
│   ├── settings.example.yaml         # ค่าหลัก (ถ้า init แล้วจะเป็น settings.yaml)
│   ├── accounts.example.yaml
│   ├── selectors.example.yaml        # DOM selectors สำหรับ login/logged_in
│   └── macros.example.yaml           # Quick Macros ที่ผู้ใช้กดเอง
├── src/nightcamp/
│   ├── cli.py
│   ├── core/
│   │   ├── config.py                 # Pydantic settings + paths
│   │   ├── models.py                 # API/snapshot models
│   │   ├── vault.py                  # Fernet + SQLite credential vault
│   │   ├── accounts.py               # AccountStore: YAML, CSV, vault
│   │   ├── logger.py
│   │   └── secrets.py
│   ├── browser/
│   │   ├── profile_manager.py        # persistent profiles, resource policy, DOM login, view
│   │   ├── input_controller.py       # CDP Input / Playwright / optional OS input
│   │   ├── input_broadcaster.py      # target resolution, queue, rate limit
│   │   └── screencast.py             # CDP JPEG/WebP screencast
│   ├── macros/
│   │   └── quick_macros.py           # user-triggered macro runner
│   ├── network/
│   │   ├── worker_server.py          # WorkerRuntime + local API/UI
│   │   ├── hub_server.py             # HubRuntime + routing + relay
│   │   ├── agent_client.py           # outbound WS agent
│   │   ├── discovery.py              # UDP discovery
│   │   ├── protocol.py               # binary frame format + action names
│   │   └── http_common.py            # token auth, security headers, static UI, WS helpers
│   ├── ui/static/
│   │   ├── dashboard.html / app.js / styles.css
│   │   ├── simulator.html / simulator.css / simulator.js
│   │   └── favicon.svg
│   └── updater/
│       ├── update_manager.py         # check/download/stage/request apply
│       └── bootstrapper.py           # stdlib-only apply/rollback/health
├── tests/
│   ├── test_vault.py
│   ├── test_config_accounts.py
│   ├── test_broadcaster.py
│   └── test_updater.py
└── data/                             # runtime (ไม่ commit): profiles, vault, secrets, updates
```

โฟลเดอร์ runtime (`data/`, `logs/`) และ config ที่ใช้งานจริง (`config/settings.yaml`, `accounts.yaml`, `selectors.yaml`, `macros.yaml`) อยู่ใน `.gitignore`

---

## 3. ความต้องการระบบ

- Windows 10/11 64-bit (พัฒนา/ทดสอบบน Python 3.13; รองรับ 3.11+)
- Python packages: `playwright`, `fastapi`, `uvicorn`, `websockets`, `pydantic`, `cryptography`, `psutil`, `PyYAML`
- Chromium จาก Playwright (ติดตั้งครั้งเดียว ใช้ binary เดียวร่วมทุกบัญชี)
- **ไม่ต้องใช้** Tesseract, OpenCV, NumPy, Pillow หรือ OCR language data
- RAM/CPU: แนะนำเริ่มที่ 1 บัญชีก่อน แล้วค่อยเพิ่ม; เครื่อง Ryzen 3 1200 / 24 GB สามารถเปิดหลายหน้าจอได้ แต่ควรเฝ้าดู CPU/RAM ใน Dashboard

---

## 4. ติดตั้งและเริ่มใช้งานเร็ว (Standalone / Simulator)

เปิด PowerShell ที่โฟลเดอร์โปรเจกต์:

```powershell
cd D:\NightCampWebview\nightcamp-assistant

py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium

.\.venv\Scripts\python.exe launcher.py init
.\.venv\Scripts\python.exe launcher.py validate
```

ตั้งรหัสผ่านตัวอย่าง (จะถามแบบซ่อน ไม่เก็บใน shell history):

```powershell
.\.venv\Scripts\python.exe launcher.py vault set acc01 --username demo01
# ทำซ้ำ acc02…acc04 ถ้าต้องการทดลองหลายบัญชี; simulator รับรหัสผ่านอะไรก็ได้ที่ไม่ว่าง
```

เริ่ม Worker + Dashboard:

```powershell
.\.venv\Scripts\python.exe launcher.py serve --config config/settings.yaml
```

เปิด terminal ที่สองเพื่อขอ token และ URL:

```powershell
.\.venv\Scripts\python.exe launcher.py token --role api --url
```

เปิด URL ที่ได้ (มี `#token=...` ต่อท้าย) ใน browser บนเครื่องเดียวกัน หรือเปิด `http://127.0.0.1:8765/` แล้วกรอก token

1. กด **เริ่ม** ที่การ์ด `acc01`
2. Worker จะเปิด Chromium แยก profile ที่ `data/profiles/acc01`, โหลด `/simulator`, กรอก username/password จาก vault และ login ให้
3. เมื่อสถานะเป็น **ออนไลน์** ภาพจะขึ้นผ่าน screencast เฉพาะการ์ดที่มองเห็น
4. ลองกด Quick key `Q`, `1`, `F8` / ปุ่ม **สลับ AUTO** หรือ **กลับค่าย**; ดูผลใน Activity Log

> ถ้าใช้ browser cache ของ Playwright ต่างจากค่าเริ่มต้น ให้ตั้ง `PLAYWRIGHT_BROWSERS_PATH` ให้ชี้ไปที่ cache นั้นก่อนรัน  
> ตัวอย่างนี้ทดสอบกับ simulator; การใช้กับ Nightcamp จริงต้องแก้ `game_url` และ calibrate selectors (หัวข้อ 8)

หยุดระบบด้วย `Ctrl+C` — Worker จะยกเลิกคิว, ปิด browser contexts และ process ที่เกี่ยวข้องอย่างเรียบร้อย

### คำสั่ง CLI ที่มี

```text
launcher.py init                          คัดลอก config ตัวอย่างเป็น config ใช้งานจริง
launcher.py validate                      ตรวจ settings/accounts/selectors/macros
launcher.py serve --config PATH           เริ่ม Worker/Standalone/Hub ตาม network.mode + auto-update bootstrap
launcher.py token --role api --url        แสดง API token + Dashboard URL
launcher.py token --role pairing          แสดง/สร้าง pairing token (สำหรับ Hub)
launcher.py dashboard [--open] [--wait SECONDS]  เปิด Dashboard URL (รอเซิร์ฟเวอร์พร้อมได้)
launcher.py discover                      ค้นหา Hub ใน LAN ด้วย UDP
launcher.py accounts list|import-csv|export-csv
launcher.py vault set|list|delete
launcher.py check-update [--download]
launcher.py rollback [--yes]              คืน backup ของ update ล่าสุด (ต้องหยุดระบบก่อน)
launcher.py about | version
```

---

## 5. โหมด LAN: Main PC (Hub) + เครื่องเกม Ryzen 3 (Worker)

```text
Main PC ── browser ──► Hub (FastAPI + WebSocket + Hub UI)
                              ▲
                              │ outbound WebSocket (pairing token)
                              │
Ryzen 3 ──► Worker ──► Chromium profiles (แยก user-data-dir ต่อบัญชี)
```

- **Worker** เป็นคนเปิด Chromium ทั้งหมด; ไม่มีหน้าจอ Chromium เด้งหลายบาน (headless + CDP screencast)
- **Hub** ไม่เปิด browser เกม ทำหน้าที่รวม snapshot/activity, route คำสั่ง, relay ภาพหน้าจอ
- Agent เชื่อมออกจาก Worker ไป Hub; ไม่ต้อง forward port เข้า Worker สำหรับการควบคุม
- ถ้า Wi-Fi หลุดเฉพาะ control channel: agent จะ reconnect เอง — **ไม่เกี่ยวกับการ reconnect เกม**; ถ้า Chromium/หน้าเกมหลุด บัญชีจะเป็น `ERROR` และรอผู้ใช้กดเริ่ม/รีสตาร์ตเอง

### 5.1 ตั้งค่า Hub (Main PC)

แก้ `config/settings.yaml`:

```yaml
server:
  host: 0.0.0.0              # ให้ LAN เข้าถึง Dashboard และ agent WS
  port: 8765
network:
  mode: hub
  name: Main-PC
  pairing_token: ""           # เว้นว่าง = Hub สร้าง random token ใน data/secrets/pairing_token.txt
  discovery_enabled: true
  discovery_port: 53531
updater:
  manifest_url: ""            # หรือ URL ของคุณ
```

ต้องมี `config/macros.yaml` และ `selectors.yaml` ในเครื่อง Hub ด้วย (ใช้แสดงชื่อ Quick Macro และตรวจ config); `accounts.yaml` บน Hub ไม่ได้ใช้เปิด browser แต่ควรมีไฟล์ให้ผ่าน validation

### 5.2 ตั้งค่า Worker (Ryzen 3)

```yaml
server:
  host: 127.0.0.1
  port: 8765
browser:
  headless: true
  profiles_dir: data/profiles
  max_concurrent_starts: 1     # คิวเปิด/login ทีละบัญชี
  launch_stagger_seconds: 1.5
  hidden_mode: freeze         # หรือ throttle ถ้าเกมหลุดเมื่อ freeze
  hidden_delay_seconds: 8.0
network:
  mode: worker
  name: Ryzen3-GamePC
  hub_url: http://192.168.1.10:8765   # หรือ null เพื่อใช้ UDP discovery
  pairing_token: "copy-from-hub"        # หรือใช้ env NIGHTCAMP_PAIRING_TOKEN
  discovery_enabled: true
```

ที่ Hub:

```powershell
.\.venv\Scripts\python.exe launcher.py token --role pairing
```

คัดลอก token นั้นไปใส่ `network.pairing_token` ของ Worker (หรือ `setx NIGHTCAMP_PAIRING_TOKEN "..."` / ใช้ `$env:NIGHTCAMP_PAIRING_TOKEN` เฉพาะ session)  
ถ้าเว้น `hub_url: null` Worker จะ broadcast UDP ไปพอร์ต `53531` เพื่อขอที่อยู่ Hub; ถ้าเครือข่าย/router บล็อก broadcast ให้ตั้ง `hub_url` ตรง ๆ

### 5.3 Firewall และเครือข่าย

รัน PowerShell **as Administrator** บน Hub (ปรับชื่อ interface ตามเครื่องจริง):

```powershell
# ตรวจ/ตั้ง network profile เป็น Private
Get-NetConnectionProfile
# ถ้าเป็น Public และเป็นเครือข่ายที่เชื่อถือได้:
# Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private

New-NetFirewallRule -DisplayName "Nightcamp Assistant Hub TCP" `
  -Direction Inbound -Protocol TCP -LocalPort 8765 `
  -RemoteAddress LocalSubnet -Profile Private -Action Allow

New-NetFirewallRule -DisplayName "Nightcamp Assistant Discovery UDP" `
  -Direction Inbound -Protocol UDP -LocalPort 53531 `
  -RemoteAddress LocalSubnet -Profile Private -Action Allow
```

- ผูกกฎเฉพาะ `LocalSubnet` + `Private`; **อย่า** port-forward พอร์ตเหล่านี้ออกจากอินเทอร์เน็ต
- traffic LAN เป็น HTTP/WS ธรรมดา (ไม่ใช่ TLS) — ใช้เฉพาะเครือข่ายที่เชื่อถือได้ หรือ VPN ส่วนตัว
- API token (สำหรับ Dashboard/agent REST) และ pairing token (สำหรับ agent ↔ Hub) เป็นคนละค่า เก็บเป็นความลับ

### 5.4 รัน

บน Hub:

```powershell
.\.venv\Scripts\python.exe launcher.py serve --config config/settings.yaml
```

บน Worker:

```powershell
.\.venv\Scripts\python.exe launcher.py serve --config config/settings.yaml
```

เปิด Dashboard บน Main PC หรือเครื่องอื่นใน LAN:

```powershell
.\.venv\Scripts\python.exe launcher.py token --role api --url
# เปิด http://<hub-ip>:8765/#token=<api-token>
```

ในแท็บ **Workers** ควรเห็น Worker ออนไลน์; บัญชีจะถูกรวมในหน้าเดียว  
การเพิ่มบัญชีผ่าน UI ในโหมด Hub จะให้เลือก Worker ปลายทาง; การ import CSV จะถามยืนยันแล้วส่งเข้า Worker ออนไลน์ตัวแรก; **โหลด YAML** จะสั่ง Worker ออนไลน์ทุกตัวอ่าน `accounts.yaml` ของตนเองใหม่

> account `id` ต้องไม่ซ้ำกันทั่วทั้ง Hub (ไม่สนตัวพิมพ์เล็ก/ใหญ่) เพราะใช้เป็น key ของ profile directory และการ route  
> ทุก Worker ควรใช้ `macros.yaml`/`selectors.yaml` ชุดเดียวกัน; ปุ่ม Quick Macro แสดงตาม config ของ Hub แต่ทำงานที่ Worker

---

## 6. บัญชี, CSV และ Credential Vault

### 6.1 `accounts.yaml`

```yaml
accounts:
  - id: acc01                 # A-Z a-z 0-9 _ - ยาว 1-32 และห้ามซ้ำ
    display_name: "Main • Nightcamp"
    enabled: true
    role: main                # main | alt
    username: demo01
    credential_ref: acc01     # เว้นว่าง = ใช้ id
    game_url: null            # null = runtime.game_url
    tags: [Main, TeamA]       # ใช้เลือก target ของ broadcast
  - id: acc02
    display_name: "Alt 02"
    role: alt
    username: demo02
    tags: [Alt1, TeamA]
```

เพิ่มกี่บัญชีก็ได้ — ไม่มี `max_accounts` ในโค้ด; ข้อจำกัดจริงคือ RAM/CPU/GPU ของเครื่อง  
`role: main` ใช้เป็นค่าเริ่มต้นของจอหลักใน Flexible layout; `tags` ใช้เป็นกลุ่มสำหรับ broadcast (สูงสุด 12 tags ต่อบัญชี, tag ละ 1–24 ตัวอักษร)

การเพิ่ม/แก้ผ่าน UI หรือ `accounts import-csv` จะเขียน `accounts.yaml` ใหม่ทั้งไฟล์ (comment ในไฟล์จะหาย) — ถ้าต้องการเก็บ comment ให้แก้ YAML ด้วยมือแล้วกด **โหลด YAML**

### 6.2 CSV

Header ที่รองรับ:

```csv
id,display_name,username,password,tags,role,enabled,game_url,credential_ref
acc05,Alt 05,user05,my-password,Alt3|TeamA,alt,true,,
,Alt 06,user06,,Solo,alt,yes,,
```

- `username` จำเป็น; `id` เว้นว่างได้ ระบบจะสร้างจาก username และเติมเลขให้ไม่ซ้ำ
- `password` ถ้ามีจะถูกเก็บใน vault ทันที; **ไม่ถูกเขียนลง YAML/CSV**
- `tags` คั่นด้วย `|` (หรือ `;`) — ใน UI ใช้ comma ได้
- `enabled` รับ `true/false`, `1/0`, `yes/no`, `on/off`
- `role`: `main` หรือ `alt`
- `id` ที่มีอยู่แล้ว = update บัญชีนั้น; แถวที่ผิดรูปแบบจะถูกข้ามและรายงานในผลลัพธ์

CLI:

```powershell
.\.venv\Scripts\python.exe launcher.py accounts import-csv accounts.csv
.\.venv\Scripts\python.exe launcher.py accounts export-csv accounts-no-passwords.csv
.\.venv\Scripts\python.exe launcher.py accounts list
```

ใน Dashboard: ปุ่ม **นำเข้า CSV** (อ่านไฟล์ใน browser แล้วส่งเข้า Worker), **เพิ่มบัญชี** (ฟอร์ม), ไอคอนดินสอบนการ์ด (แก้/ลบ)

### 6.3 Credential vault

- ไฟล์: `data/vault.db` (SQLite) + key: `data/secrets/vault.key` หรือ env `NIGHTCAMP_VAULT_KEY`
- ทุก record ถูก serialize เป็น JSON แล้วเข้ารหัสด้วย Fernet; username/password/PIN note/2FA note ไม่ถูกเก็บ plaintext
- CLI: `launcher.py vault set <ref> --username <user>` (ถามรหัสผ่านแบบซ่อน), `vault list`, `vault delete <ref>`
- ถ้าตั้ง `NIGHTCAMP_VAULT_KEY` (ค่า Fernet key) ระบบจะใช้ค่านั้นและไม่สร้าง key file — เหมาะกับการเก็บ key ใน OS secret manager
- ระบบพยายามจำกัดสิทธิ์ไฟล์ secret (`icacls` บน Windows / chmod 600 บน POSIX) แต่บาง environment อาจไม่ให้เปลี่ยนสิทธิ์ (ดูรายละเอียดที่ log level DEBUG) — ควรตรวจสิทธิ์โฟลเดอร์ `data/secrets` ด้วยตนเอง
- การลบบัญชีจะลบ credential ให้ถ้าไม่มีบัญชีอื่นใช้ `credential_ref` เดียวกัน

### 6.4 Auto-fill login (DOM only)

- เปิดบัญชี → โหลด `game_url` → ถ้า `logged_in` selector มองเห็นอยู่แล้ว = ใช้ session เดิมใน `data/profiles/<id>` และเป็น `ONLINE` โดยไม่กรอกอะไร
- ถ้าเห็น `login_form`/`login_username` → อ่าน Credential จาก vault → กรอกและ submit หนึ่งครั้ง → รอ `logged_in`
- ถ้ามี `captcha` selector → ไม่พยายามแก้หรือข้าม ระบบหยุดรอให้ผู้ใช้แก้ผ่าน Live View/manual input จน captcha หายแล้วจึงกรอก/login ต่อ (หมดเวลาได้ตั้ง `browser.manual_login_timeout_seconds`)
- ถ้า login ไม่สำเร็จ/ไม่พบ selector ที่ถูกต้อง → สถานะ `ERROR`; browser ยังเปิดไว้ดู Live View ได้; แก้ selectors/credential แล้วกด **เริ่มใหม่** (ไม่มี auto-retry loop)

---

## 7. Dashboard และการควบคุม

### Views

- **Grid**: การ์ดทุกบัญชีวางแบบ grid ปรับจำนวนคอลัมน์ตามความกว้าง
- **Flexible**: บัญชีที่ทำเครื่องหมาย ★ เป็นจอหลัก (ติด sticky ด้านซ้ายเมื่อเลื่อน) บัญชีอื่นอยู่ใน rail ด้านขวา
- **คลิกการ์ด** = โฟกัสบัญชีนั้น
- **ดับเบิลคลิกที่ภาพ** หรือปุ่ม ⤢ = ขยายเฉพาะจอนั้นเต็มพื้นที่; ดับเบิลคลิกซ้ำ / กด `Esc` / ปุ่ม **ย่อหน้าจอกลับ** เพื่อออก
- **★** = ตั้งเป็นจอหลักของ Flexible
- ปุ่ม `⟳` = ขอ snapshot ใหม่; `⏻` = ล้าง token ของแท็บนี้

### Live View และทรัพยากร

- Screencast เริ่มเมื่อมีผู้ชมจริงเท่านั้น; การ์ดที่ไม่อยู่ในหน้าจอ/แท็บถูกซ่อนจะไม่ขอภาพ (FPS = 0)
- เลือก FPS ได้ 2, 3, 4, 5, 6, 8, 10 (ไม่เกิน `screencast.max_fps`); ปิดสวิตช์ **Live View** เพื่อหยุดทุกสตรีมชั่วคราว
- การ์ดแสดง CPU/RAM ของ Chromium process group ที่มี `--user-data-dir` ตรงกับ profile นั้น (psutil) และ lifecycle badge:
  - `ทำงาน` = active
  - `ประหยัด CPU` = ถูก CPU throttle
  - `พักหน้าจอ` = ถูก `Page.setWebLifecycleState("frozen")`
  - `ปิดอยู่` = ไม่มี browser profile
- ปุ่ม **เริ่ม / ปิด / รีสตาร์ต** ต่อบัญชี; ปุ่มเริ่มเป็น “เริ่มใหม่” เมื่อสถานะ ERROR

### Target และการส่ง input

แถบ **Quick Controls** มี selector เป้าหมาย:

| ตัวเลือก | ความหมาย |
|---|---|
| เฉพาะโฟกัส | บัญชีที่ถูกโฟกัสอยู่ (คลิกการ์ด / Alt+ตัวเลข) |
| ทุกบัญชีที่ออนไลน์ (All) | บัญชีที่ state = ONLINE และ browser ยังเปิด |
| ทุกการ์ดที่มองเห็น | บัญชีที่มีผู้ชม Live View (viewer > 0) |
| กลุ่ม: `<tag>` | บัญชีที่เปิด browser อยู่และมี tag นั้น |
| บัญชี: `<ชื่อ>` | บัญชีเดียว |

ทุกอย่างเข้าคิว **คิวเดียว** (`InputBroadcaster`) แล้วส่งทีละบัญชี โดยเว้นระยะ `input.broadcast_min_interval_ms` (ค่าเริ่มต้น 25 ms) เพื่อไม่ให้ CPU พุ่ง; ผลลัพธ์จะขึ้นใน Activity Log และแถบสถานะ Broadcast (`สำเร็จ x/y`)

### Quick Keys / ปุ่มลัด

- ปุ่ม: `Q W E R 1 2 3 4 A S D SPACE SHIFT TAB X`
- เปิด **รับคีย์บอร์ด** แล้วกดคีย์เหล่านั้นบนหน้า Dashboard (เมื่อไม่ได้โฟกัสช่อง input/select/textarea/textarea หรือ dialog) เพื่อส่งไปยัง target ทันที
- `Alt+1…9` = โฟกัสบัญชีตามลำดับ, `Alt+Q` / `Alt+E` = ก่อนหน้า/ถัดไป, `Esc` = ย่อหน้าจอกลับ
- `Alt + คลิก` บนพื้นที่ภาพของการ์ด = ส่ง mouse click ที่พิกัด normalized (0..1) ไปยัง target ปัจจุบัน; คลิกธรรมดาเพียงโฟกัสการ์ด
- `Alt+1…9`, `Alt+Q`, `Alt+E` ถูกสงวนไว้สำหรับสลับบัญชี; อย่าตั้งเป็น hotkey ของ Quick Macro
- Hotkey ของ Quick Macro (เช่น `F8`) ทำงานเมื่อ modifier ตรงกันและไม่ได้พิมพ์อยู่ในช่องกรอก
- การส่งคีย์ไม่มี auto-repeat/auto-loop — กดหนึ่งครั้งส่งหนึ่งครั้ง

### Quick Macros (`config/macros.yaml`)

ทุก macro ถูกเรียกจากปุ่ม/hotkey ของผู้ใช้เท่านั้น ไม่มี timer/scheduler:

```yaml
macros:
  - id: toggle_auto
    label: "สลับ AUTO"
    description: "คลิกปุ่ม AUTO; ถ้าไม่พบ selector จะกด F8"
    hotkey: "F8"
    steps:
      - type: click_selector
        selectors: ["#auto-btn", "button.auto-toggle", "[data-auto-toggle]"]
        fallback_key: F8
        hold_ms: 60

  - id: return_camp
    label: "กลับค่าย"
    steps:
      - type: key
        key: X
        hold_ms: 80

  - id: combo_qe
    label: "คอมโบ Q → E"
    steps:
      - type: key
        key: Q
      - type: wait
        duration_ms: 120
      - type: key
        key: E
```

Step types: `key` (key/modifiers/hold_ms), `click_selector` (DOM selectors + optional fallback_key — **ไม่มี vision**), `click` (x,y normalized), `move`, `wait` (duration_ms), `text` (พิมพ์ผ่าน `Input.insertText`)

Quick Macro เริ่มต้นใน `macros.example.yaml` ถูกออกแบบให้ทำงานกับ simulator: `toggle_auto` คลิก `#auto-btn`/fallback F8; `return_camp` ส่ง X (simulator ตีความ X เป็นกลับค่าย) — สำหรับ Nightcamp จริงให้แก้ selectors/keys ตามเกม

---

## 8. Calibrate DOM selectors (ไม่ใช้ vision/OCR)

สร้าง `config/selectors.yaml` จากตัวอย่าง (`launcher.py init` ทำให้แล้ว) แล้วแก้:

```yaml
login_username: ["#username", "input[name='username']", "input[type='email']"]
login_password: ["#password", "input[name='password']", "input[type='password']"]
login_submit: ["#login-submit", "button[type='submit']", ".login-submit"]
login_form: ["#login-form", "form.login-form", "form[action*='login']"]
captcha: ["iframe[src*='captcha']", ".captcha", "[data-captcha]"]
logged_in: ["#hud", ".game-hud", "#game-container canvas"]
```

วิธี calibrate:

1. เปิด Nightcamp ใน Chromium/Chrome แล้วใช้ DevTools (F12) → Elements
2. หา selector ที่เสถียร (id/class/attribute) ของช่อง username, password, ปุ่ม submit, ฟอร์ม login, ตัวบ่งชี้ว่าอยู่ในเกมแล้ว (`logged_in`) และ captcha/2FA ถ้ามี
3. ใส่ selector หลายตัวในรายการได้ ระบบจะลองตามลำดับจนกว่าจะเจอตัวที่มองเห็น
4. ต้องมี selector ที่มองเห็นได้ตอนอยู่ในเกมจริง (เช่น HUD container หรือ canvas ของเกม) มิฉะนั้นระบบจะรายงาน `ERROR: ไม่พบสถานะ logged_in` หลังส่งฟอร์ม
5. ถ้าเป็น SPA ที่หน้า login เปลี่ยนเป็นเกมโดยไม่มี DOM marker ที่เหมาะ ให้เลือก container ที่แสดงเฉพาะเมื่อเข้าเกมแล้ว

ข้อควรรู้:

- ระบบไม่ถอดรหัสภาพ ไม่วิเคราะห์ภาพเกม และไม่เดาสถานะจากพิกเซล; ถ้า selector ผิดจะไม่ log in ให้
- `click_selector` ของ Quick Macro ก็ใช้ DOM selector แบบเดียวกัน; ถ้าไม่เจอ selector และมี `fallback_key` จะกดคีย์แทน
- **Simulator** ที่ `/simulator` ใช้ตรวจ flow ทั้งหมดก่อน: `#username`, `#password`, `#login-submit`, `#game-root[data-state='playing']`, `#auto-btn`

---

## 9. Resource Policy สำหรับ Ryzen 3 1200 / 24 GB / GTX 1050

ค่าเริ่มต้นใน `settings.example.yaml` ถูกเลือกมาเพื่อ multi-boxing บนเครื่อง 4C/4T:

- **single Chromium binary**: `playwright install chromium` ครั้งเดียว; ทุกบัญชีใช้ executable เดียวกัน แต่แยก `user-data-dir` ที่ `data/profiles/<account id>`
- **headless: true** — ไม่มีหน้าต่าง Chromium หลายบาน; ภาพส่งผ่าน CDP screencast
- **startup/login queue**: `browser.max_concurrent_starts: 1`, `launch_stagger_seconds: 1.5`, และ semaphore เดียวกันสำหรับ launch+login → บัญชีจะเริ่มทีละตัว
- **on-demand screencast**: ไม่มี viewer = ไม่มี screencast; `max_fps` 6, คุณภาพ JPEG 60, ขนาดสูงสุด 960×540
- **hidden-tile policy**:
  - `hidden_mode: freeze` (ค่าเริ่มต้น): เมื่อบัญชีไม่ถูกดู/ไม่ใช่ target ครบ `hidden_delay_seconds` (8 วิ) → CPU throttle 4× แล้วตามด้วย `Page.setWebLifecycleState("frozen")`
  - เมื่อมีการขอ Live View หรือส่ง input ไปบัญชีนั้น ระบบจะ **wake** (active + CPU throttle 1×) ก่อนเสมอ แล้วจึงจัดตาราง freeze ใหม่เมื่อไม่มีคนดู
  - ถ้าเกมจริงหลุดการเชื่อมต่อเมื่อ frozen ให้เปลี่ยน `hidden_mode: throttle` (ใช้ CPU throttling เท่านั้น) หรือเพิ่ม `hidden_delay_seconds`
  - `background_cpu_throttle: 4.0`, `viewed_cpu_throttle: 1.0` (ปรับได้)
- **cache / heap**: `--disk-cache-size` 80 MB, `--media-cache-size` 16 MB, `--js-flags=--max-old-space-size=512`, `--mute-audio`, ปิด extension/background networking/components ที่ไม่จำเป็น
- **shutdown**: ยกเลิก task, หยุด screencast, ปิด context ทีละตัวด้วย timeout; ถ้า context ไม่ยอมปิด จะ force-kill เฉพาะ Chromium process ที่ cmdline `--user-data-dir=` ตรงกับ profile นั้น

> จำนวนบัญชีที่เหมาะกับเครื่องขึ้นกับ CPU/RAM และเกม: เริ่มจาก 2–4 แล้วดู CPU/RAM ต่อ process ใน Dashboard; ไม่มีสูตรตายตัวและไม่มี hard cap ในโค้ด
> Memory ที่เห็นในการรัน simulator จริง ~90 MB RSS ต่อ Chromium profile (ตัวเลขนี้เป็นตัวอย่าง ไม่ใช่การรับประกันสำหรับ Nightcamp)

---

## 10. Auto-Updater

ตั้ง `updater.manifest_url` เป็น HTTPS URL ของ `manifest.json` (ยกเว้น localhost/dev ที่ใช้ HTTP ได้ หรือตั้ง `updater.allow_insecure_http: true` เฉพาะ dev)

รูปแบบ manifest:

```json
{
  "schema": 1,
  "version": "0.3.0",
  "channel": "stable",
  "published_at": "2026-12-21T10:00:00+00:00",
  "notes": "สรุปการเปลี่ยนแปลง",
  "url": "https://downloads.example.com/nightcamp-assistant-0.3.0.zip",
  "sha256": "64-hex-lowercase-sha256-of-zip",
  "size": 12345678
}
```

- `version` ต้องเป็น SemVer `MAJOR.MINOR.PATCH[-prerelease][+build]`; ระบบไม่ดาวน์เกรด
- `channel`: `stable` หรือ `beta`; client `updater.channel` ตั้งเป็น `stable` (รับเฉพาะ stable) หรือ `beta` (รับ stable/beta)
- `url` เป็น absolute HTTPS หรือ relative กับ manifest URL ก็ได้; `sha256` จำเป็น; `size` optional แต่ถ้ามีจะต้องตรง
- package เป็น ZIP ของ release ที่มี `launcher.py` และ `src/nightcamp/__init__.py` อยู่ที่ root ของ ZIP
- **ห้าม** ZIP มีไฟล์เหล่านี้: `data/`, `logs/`, `backups/`, `.venv/`, `.git/`, `config/settings.yaml`, `config/accounts.yaml`, `config/selectors.yaml`, `config/macros.yaml`, `.env` (bootstrapper ปฏิเสธ package ที่พยายามเขียนทับไฟล์ผู้ใช้/runtime)

ลำดับการทำงาน:

1. Worker/Hub ตรวจ manifest ตอน startup และตาม `check_interval_minutes`; UI แถบแจ้งเตือนเมื่อมีเวอร์ชันใหม่ (และ Worker tab สำหรับ Worker)
2. `ดาวน์โหลด` → บันทึก staging, ตรวจ SHA-256, ตรวจ ZIP (path traversal, symlink, encrypted entry, protected paths, marker files) แล้วแตกไฟล์อย่างปลอดภัย
3. `ติดตั้ง & รีสตาร์ต` → `apply.json`; Worker/Hub ปิดตัวเองแล้ว `launcher.py serve` จึง:
   - backup ไฟล์แอปเดิมเป็น ZIP ใต้ `data/updates/backups` (ไม่รวม data/logs/profiles/secrets)
   - ทับไฟล์แบบ atomic ต่อไฟล์
   - เขียน `applied.json` แล้ว `os.execv` เริ่มโปรเซสใหม่
   - เมื่อ app ใหม่ผ่าน lifespan startup จะเขียน `health.json`; ครั้งถัดไปที่ launch จะถือว่าสำเร็จและเก็บ `last_backup.json` ไว้ให้ rollback ด้วยมือ
   - ถ้า app ใหม่ไม่ผ่าน health ภายในหนึ่ง boot → launch ถัดไป restore backup ทั้งหมด + ลบไฟล์ที่เพิ่มใหม่ แล้วเริ่มเวอร์ชันเดิมต่อ

คำสั่งที่เกี่ยวข้อง:

```powershell
.\.venv\Scripts\python.exe launcher.py check-update --download
.\.venv\Scripts\python.exe launcher.py rollback          # ถามยืนยัน; หยุดระบบก่อน
.\.venv\Scripts\python.exe launcher.py rollback --yes
```

**ต้องเริ่มระบบด้วย `launcher.py serve`** เพื่อให้ apply/rollback ทำงานอัตโนมัติ; ถ้ารัน `launcher.py serve` ไม่ได้ ให้ใช้ `serve` ปกติแต่ปุ่ม apply จะแจ้งเตือน (ไม่เขียนทับไฟล์ขณะรัน)

---

## 11. ทดสอบและตรวจสอบ

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src launcher.py tests
node --check src\nightcamp\ui\static\app.js
node --check src\nightcamp\ui\static\simulator.js
.\.venv\Scripts\python.exe launcher.py validate
```

ชุดทดสอบปัจจุบัน (17 tests) ครอบคลุม:

- `test_vault.py` — เข้ารหัส/ถอดรหัส, ไม่อยู่ plaintext ใน DB, env key, wrong key/tamper, validation
- `test_config_accounts.py` — N accounts (9 ตัวอย่าง), selectors/macros, duplicate ids, CSV import/update/skip, vault integration, export ไม่มีรหัสผ่าน
- `test_broadcaster.py` — target scopes (tag/online/visible/account), sequential queue/rate limit, quick macro click selector + fallback, per-account failure result
- `test_browser_temp.py` — Playwright ใช้ `data/tmp/playwright` แทน Windows TEMP ที่สร้างโฟลเดอร์ไม่ได้
- `test_updater.py` — SemVer, check/download/SHA-256/apply/health/finalize/auto-rollback, SHA mismatch, unsafe ZIP paths/protected files

การทดสอบด้วย Chromium จริงทำกับ simulator และ LAN Hub+Worker (ดูสถานะในหัวข้อ 1) — ไม่ต้องใช้บัญชี Nightcamp จริง

---

## 12. ความปลอดภัยและข้อจำกัดที่ควรทราบ

- Dashboard/API และ WebSocket UI ต้องใช้ API token; WebSocket agent ต้องใช้ pairing token; หน้าเว็บเก็บ token ใน `sessionStorage` ไม่ได้ฝังใน HTML
- CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, ไม่เปิด Swagger docs; UI สร้าง DOM จากข้อมูลเซิร์ฟเวอร์ด้วย `textContent` เป็นหลัก
- LAN ใช้ HTTP/WS ไม่เข้ารหัส payload — ใช้เฉพาะ trusted LAN/VPN; ไม่ควรเปิด Hub สู่สาธารณะ
- ระบบ **ไม่** พยายามแก้ captcha/2FA/anti-cheat หรือหลบเลี่ยงข้อกำหนดเกม; มันเป็นเพียงเครื่องมือป้อน input และจัดการหน้าจอให้ผู้เล่น
- ไม่มี auto-play, auto-farm, scheduled input, vision/OCR หรือ auto-reconnect หน้าเกม; ปุ่มทั้งหมดต้องมีผู้ใช้กด
- Hotkeys ทำงานเฉพาะเมื่อแท็บ Dashboard active และไม่ใช่ช่องกรอก; ไม่ใช่ global OS hotkey
- `Alt+1…9`, `Alt+Q`, `Alt+E` ถูกจองสำหรับสลับโฟกัส
- การแก้บัญชีที่ browser เปิดอยู่: metadata (ชื่อ/tag/role) ใช้ทันที; การเปลี่ยน `game_url`/username/credential มักต้องกด **รีสตาร์ต** ก่อน
- ถ้า `Playwright driver` เปิดไม่ได้ใน sandbox/CI ที่ปิด pipe หรือ process creation ให้รันในเครื่องผู้ใช้ปกติ (ไม่ใช่ข้อผิดพลาดของแอป)

---

## 13. แก้ปัญหาเบื้องต้น

| อาการ | ตรวจสอบ/แก้ไข |
|---|---|
| `Executable doesn't exist` ตอนเปิดบัญชี | `.\.venv\Scripts\python.exe -m playwright install chromium` |
| เปิด Playwright ไม่ได้ `WinError 5`/pipe denied | หลีกเลี่ยง sandbox/CI ที่ห้ามสร้าง process/pipe; รันบน Windows ปกติ |
| `เปิด Chromium ... ไม่สำเร็จ` / `EPERM ... mkdtemp` (Temp ของ Windows ใช้งานไม่ได้) | ระบบใช้ `data\tmp\playwright` ให้อัตโนมัติแล้ว — ปิดหน้าต่าง Start.bat เดิม แล้วเปิด Start.bat ใหม่; ตรวจว่าโฟลเดอร์ `data` เขียนได้ |
| การ์ดขึ้น `ยังไม่มีรหัสผ่านใน vault` | กดไอคอนดินสอ ✎ ที่การ์ด ใส่ username/password แล้วบันทึก (simulator ใช้รหัสอะไรก็ได้ที่ไม่ว่าง) แล้วกดเริ่ม/เริ่มใหม่ |
| login ไม่ผ่าน / `ไม่พบสถานะ logged_in` | ตรวจ `config/selectors.yaml` กับ DOM จริง; ตรวจ `vault list`; เปิด Live View ดูหน้าเกม; กดเริ่มใหม่ |
| ปุ่ม AUTO Quick Macro ไม่ทำงาน | ตรวจ selector `#auto-btn`/`button.auto-toggle`/`[data-auto-toggle]` และ `fallback_key` (`F8`) กับเกมจริง |
| Worker ไม่อยู่ในแท็บ Workers | `mode: worker`, `hub_url` ถูกต้องหรือ UDP 53531 ผ่าน, `pairing_token` ตรงกัน, firewall TCP 8765 บน Hub, Wi-Fi/LAN เดียวกัน |
| Dashboard ขึ้น worker ออฟไลน์ | ตรวจ log Worker/Hub; agent reconnect control channel เองแต่ browser ที่ crash ต้องกดเริ่มเอง |
| เกมหลุดเมื่อสลับไปดูบัญชีอื่น | ตั้ง `browser.hidden_mode: throttle` (เลิก freeze) หรือเพิ่ม `hidden_delay_seconds`; ตรวจว่าเกมรองรับการ freeze |
| CPU/RAM สูง | ลด `screencast.max_fps`, เพิ่ม `hidden_delay_seconds`, ใช้ `hidden_mode: freeze`, ลดจำนวนบัญชีที่เปิดพร้อมกัน, เพิ่ม `launch_stagger_seconds` |
| CSV import error `id ต้องเป็น...` | ตั้ง id เป็น A-Z a-z 0-9 _ - ยาว 1–32 หรือเว้นว่างให้สร้างอัตโนมัติ |
| Update error | ใช้ HTTPS, `sha256` ตรง, ZIP มี `launcher.py` + `src/nightcamp/__init__.py`, ไม่มีไฟล์ protected; เริ่มด้วย `launcher.py serve` |

---

## 14. สรุปสถาปัตยกรรม

- **Core**: Pydantic config + YAML, paths, models, encrypted vault, AccountStore
- **WorkerRuntime** (standalone/worker): `AccountSession[]` → `ProfileManager` → persistent Chromium contexts + `InputController`; `InputBroadcaster` คิว input; FastAPI local dashboard/API
- **HubRuntime** (hub): `AgentConnection[]` → WebSocket ไป Worker; รวม snapshot/activity, route คำสั่งตาม account owner/worker, relay frames ไปยัง UI viewer
- **BrowserProfile policy**: on-demand `CdpScreencast`; CPU throttle/freeze ตามการมองเห็น; wake ก่อน input; cleanup ชัดเจน
- **launcher.py**: bootstrap updater (stdlib-only) ก่อน import แอป; serve/reexec/rollback

ทุกอย่างในชุดนี้ตั้งใจให้เป็น **เครื่องมือช่วยเหลือผู้เล่น** ไม่ใช่ระบบเล่นเกมอัตโนมัติ — ถ้าจะเพิ่มความสามารถใด ๆ ให้คงหลักการ “ผู้ใช้สั่งเอง” และไม่เพิ่ม vision/OCR/auto loop กลับเข้ามา
