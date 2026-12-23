Nightcamp Viewer (WebView2)  v0.4.0
===================================

เปิดใช้: ดับเบิลคลิก NightcampViewerWV2.exe
ต้องมี Microsoft Edge WebView2 Runtime (Windows 10/11 มีมาให้แล้ว)
สร้างใหม่: ดับเบิลคลิก build.bat (ใช้ csc.exe ของ .NET Framework 4.x)

หน้าตา/สี/ไอคอน: Nightcamp Viewer เดิม (โทนกรมท่า-น้ำเงิน-คริสตัล)
ข้อมูลและล็อกอิน: %LOCALAPPDATA%\NightcampViewerWV2
แต่ละจอมี profile/lock-in แยกกัน; ข้อมูลเดโมเริ่มต้น 2 จอ (Main, Alt)

ฟีเจอร์หลัก:
- เอนจิน Microsoft Edge WebView2 (Chromium รุ่นใหม่กว่า QtWebEngine เดิม)
- หลายจอ/จอเดียว/โหมดห้องแล็บ, เพิ่ม-ลบ-ย้ายจอ, ซูม/ปิดเสียง/ล้างแคชต่อจอ
- ส่งบิลด์ไป Lab (Jamesmer), เปิดในเบราว์เซอร์ภายนอก, คีย์ลัด, สำรอง/นำเข้าค่า
- URL เริ่มต้น: https://play.nightcamp.app/

หมายเหตุ: รุ่นนี้เป็น source-only release (ไม่ทำ installer ใหม่)
