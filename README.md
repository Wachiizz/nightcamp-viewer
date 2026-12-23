# Nightcamp Viewer (WebView2)

โปรแกรมเดสก์ท็อปสำหรับเปิด **Nightcamp** หลายบัญชีในหน้าต่างเดียว — ใช้เอนจิน **Microsoft Edge WebView2** (C# WinForms) แทน QtWebEngine เดิม

## เปิดใช้งาน
- ดับเบิลคลิก **`webview2\NightcampViewerWV2.exe`**
- ต้องมี Microsoft Edge WebView2 Runtime (Windows 10/11 มีมาให้อยู่แล้ว)
- เปิดครั้งแรกจะมี 2 จอชื่อ `Main` และ `Alt` — กด `+` เพื่อเพิ่มจอ/URL ได้

## ฟีเจอร์
- หลายจอ / จอเดียว / ห้องแล็บ, เพิ่ม-ลบ-ย้ายจอ, ซูมและปิดเสียงต่อจอ
- **ส่งบิลด์ไป Lab (Jamesmer)**, เปิดในเบราว์เซอร์ภายนอก, ตรวจสอบอัปเดตจากเมนู
- จำเลขซูม/ปิดเสียง/สถานะจอ; สำรอง/นำเข้าค่า; คีย์ลัด
- โทนสี Nightcamp เดิม (กรมท่า–น้ำเงิน–คริสตัล) และไอคอนเดิม
- URL เริ่มต้น `https://play.nightcamp.app/`

## ข้อมูล
- เก็บใน **`webview2\data`** ข้างโปรแกรม: `state.json`, `profiles\` และ `updates\`
- แต่ละจอมี WebView2 profile แยกกัน (ล็อกอินแยกกัน)
- อย่าลบ `webview2\data` ถ้าต้องการเก็บ login/การตั้งค่า

## Auto-update
- เปิดโปรแกรมแล้วเช็ก GitHub Releases อัตโนมัติ; ถ้ามีเวอร์ชันใหม่จะให้ยืนยัน ดาวน์โหลด zip, ตรวจ SHA-256, ปิดเพื่อสลับไฟล์ แล้วเปิดใหม่ให้
- สำรองไฟล์เดิมไว้ที่ `webview2\data\updates\backup-<version>`; ถ้าเวอร์ชันใหม่เปิดไม่ขึ้นจะ rollback
- ตรวจเองได้ที่ **เมนู → ตรวจสอบอัปเดต...**

## Build / Release
- build ในเครื่อง: ดับเบิลคลิก `webview2\build.bat` (ใช้ `csc.exe` ของ .NET Framework 4.x)
- อัปเดตเวอร์ชัน: แก้ `MainForm.Version` ใน `webview2\src\MainForm.cs` → commit → tag `vX.Y.Z` → push
- GitHub Actions จะ build `NightcampViewerWV2-X.Y.Z.zip` + `webview2-manifest.json` และแนบใน Release ให้อัตโนมัติ
- ไม่มี installer (Setup.exe); แจกเป็น zip หรือ build เอง

## Code signing (optional)

ถ้ามี code-signing certificate (`PFX`) สามารถเซ็น exe ได้ก่อนแพ็ก/ปล่อย:

**Build ในเครื่อง (PowerShell):**
```powershell
$env:NIGHTCAMP_SIGN_PFX = 'C:\path\to\certificate.pfx'
$env:NIGHTCAMP_SIGN_PASSWORD = 'password'
.\webview2\build.bat
```
`build.bat` จะเรียกร้อง `webview2\sign.ps1` ใช้ `signtool` (ต้องมี Windows SDK) sign + timestamp + verify ให้; ถ้าไม่ได้ตั้ง env จะ build เป็น unsigned ตามเดิม

**GitHub Actions:** ตั้ง repository secrets
- `CODE_SIGN_PFX_BASE64` = ไฟล์ PFX เข้ารหัสแบบ base64
- `CODE_SIGN_PFX_PASSWORD` = รหัสผ่าน PFX

workflow จะ sign `webview2\NightcampViewerWV2.exe` ก่อนบีบ zip และสร้าง manifest; ถ้าไม่มี secret จะข้ามขั้นตอนนี้
