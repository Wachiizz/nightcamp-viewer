# ตั้งค่า GitHub ให้ Nightcamp Viewer อัปเดตเอง (ทำครั้งเดียว)

> **สมัคร GitHub ไว้เฉย ๆ ยังไม่พอครับ** ต้องมี **Repository** (โฟลเดอร์โปรเจกต์บน GitHub) และมีโค้ดกับ tag อยู่ในนั้นด้วย GitHub Actions ของ repo จึงจะสร้าง Release ให้โปรแกรมอัปเดตได้

## ขั้นที่ 1 — สร้าง Repository เปล่า

1. เปิด https://github.com แล้ว login
2. เปิด https://github.com/new
3. ตั้งชื่อ เช่น `nightcamp-viewer`
4. เลือก **Public** (จำเป็นเพื่อให้โปรแกรมอื่นดาวน์โหลดอัปเดตได้โดยไม่ต้องใช้ token)
5. **อย่าติ๊ก** `Add a README file`, `.gitignore`, หรือ license — ให้เป็น repo เปล่า
6. กด **Create repository**
7. คัดลอก URL ที่เห็น เช่น `https://github.com/ชื่อคุณ/nightcamp-viewer`

## ขั้นที่ 2 — ส่งโค้ดขึ้น GitHub (ครั้งเดียว)

1. เปิดโฟลเดอร์ `D:\NightCampWebview\nightcamp-assistant`
2. ดับเบิลคลิก **`Publish to GitHub.bat`**
3. วาง URL จากขั้นที่ 1 แล้วกด Enter
4. พิมพ์ `y` เพื่อยืนยัน
5. ถ้ามีหน้าต่างให้ login GitHub ให้ login/อนุญาต (Git Credential Manager อาจเปิด browser)
6. รอจนเห็น `[OK] push สำเร็จ!`

ไฟล์นี้จะ:
- เพิ่ม remote `origin`
- push branch และ tags (รวม `v0.3.0`) ขึ้น GitHub
- บันทึก `github_repo` ลงโปรแกรมบนเครื่องนี้อัตโนมัติ

## ขั้นที่ 3 — รอ GitHub Actions สร้าง Release

1. เปิด `https://github.com/<ชื่อคุณ>/nightcamp-viewer/actions`
2. รอ workflow **Release Nightcamp Viewer** ทำงานเสร็จ (สีเขียว)
3. เปิด https://github.com/<ชื่อคุณ>/nightcamp-viewer/releases จะเห็น release `v0.3.0` มีไฟล์:
   - `NightcampViewer-0.3.0.zip`
   - `manifest.json`

## ขั้นที่ 4 — เครื่องอื่น ๆ (ครั้งเดียว)

เครื่องที่ติดตั้งโปรแกรมไว้แล้ว:
1. เปิดโปรแกรม → ตั้งค่า → **GitHub repository** ใส่ `ชื่อคุณ/nightcamp-viewer` → บันทึก
2. ต่อไปเปิดโปรแกรม ระบบจะตรวจ GitHub Releases เอง; ถ้ามีเวอร์ชันใหม่จะเห็นปุ่ม **มีอัปเดต** ที่แถบซ้าย
3. กดอัปเดต → ดาวน์โหลดและตรวจ SHA-256 → รีสตาร์ทเพื่อติดตั้ง (ถ้าเวอร์ชันใหม่เปิดไม่ได้จะ rollback คืนเอง)

เครื่องใหม่ที่ยังไม่เคยติดตั้ง: ดาวน์โหลด `NightcampViewer-0.3.0.zip` จาก Releases → แตกไฟล์ → ดับเบิลคลิก `Setup.bat` → `Start.bat` (ครั้งเดียวเหมือนกัน)

## ออกเวอร์ชันใหม่ครั้งต่อไป

1. แก้ `src/nightcamp/__init__.py` (`__version__ = "0.3.1"`) และ `pyproject.toml` (`version = "0.3.1"`)
2. รัน:

```powershell
git add -A
git commit -m "Nightcamp Viewer 0.3.1"
git tag v0.3.1
git push origin master --tags
```

(ถ้า branch ชื่อ `main` ให้ใช้ `git push origin main --tags`)

3. GitHub Actions จะสร้าง Release `v0.3.1` ใหม่เองโดยอัตโนมัติ; เครื่องอื่นจะเห็นปุ่มอัปเดต

> **ข้อควรระวัง:** อย่าส่งรหัสผ่าน GitHub หรือ token ในแชท  
> ถ้า `Publish to GitHub.bat` แจ้ง error ให้ screenshot หน้าต่างนั้นส่งมาได้เลยครับ  
> repo ต้องเป็น Public; private repo ต้องใช้ token และยังไม่รองรับในรอบนี้
