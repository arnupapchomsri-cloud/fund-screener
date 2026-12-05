# Fund Screener

เว็บคัดกรองกองทุนรวมไทย ดึงข้อมูลจาก SEC Open Data ผ่าน GitHub Actions และเผยแพร่ด้วย GitHub Pages
เว็บเป็นสาธารณะ ใครมีลิงก์ก็เปิดได้ ห้ามใส่ชื่อลูกค้าหรือข้อมูลภายในลงใน repo

## ติดตั้งครั้งแรก

1. สมัครและขอ API key ที่ https://secopendata.sec.or.th/
2. สร้าง repository ใหม่บน GitHub แบบ **Public** (branch หลักชื่อ `main`)
3. Settings → Secrets and variables → Actions → **New repository secret**
   ชื่อ `SEC_API_KEY` ค่าคือ key ของคุณ (ใส่ที่นี่เท่านั้น อย่าใส่ในไฟล์ หรือส่งในแชต)
4. Settings → Pages → Source เลือก **GitHub Actions**
5. แตก zip แล้วอัปโหลดไฟล์ทั้งหมดขึ้น repo รวมโฟลเดอร์ `.github`
   (เป็นโฟลเดอร์ซ่อน บน Mac กด Cmd+Shift+. ใน Finder เพื่อให้เห็น)
   ใช้ GitHub Desktop จะง่ายกว่าลากไฟล์บนเว็บ
6. แท็บ Actions → **Update data and website** → Run workflow → ช่อง years ใส่ `10`
7. ถ้า log ขึ้นว่า `time budget used up` ให้รันซ้ำด้วย `10` จนไม่ขึ้น ระบบทำต่อจากเดิม
8. ลิงก์เว็บอยู่ที่ Settings → Pages

การรันที่เกิดจากการอัปโหลดไฟล์ในข้อ 5 อาจล้มเหลวถ้ายังตั้งค่าไม่ครบ ให้ข้ามไปได้

## การอัปเดต

- ตั้งเวลาไว้วันละ 2 รอบ (ประมาณ 10:17 และ 20:17 เวลาไทย) GitHub อาจเริ่มช้ากว่าเวลา
- NAV และปันผลดึงทุกวัน ส่วน factsheet และพอร์ตเต็มดึงทุก 7 วัน
- NAV แสดงตามวันที่ ก.ล.ต. มีข้อมูล ซึ่งช้ากว่าวันจริง ดูคอลัมน์ "ณ วันที่"
- ถ้า repo ไม่มีความเคลื่อนไหว 60 วัน GitHub อาจปิดตารางเวลา เข้าแท็บ Actions แล้วกดเปิดใหม่

## ข้อมูลกองแม่ (ประเทศ / กลุ่มธุรกิจ)

ส่วนนี้ **ไม่ได้มาจาก ก.ล.ต. และไม่อัปเดตเอง** หลังรันครั้งแรก ดาวน์โหลด `data/masters_todo.csv`
จากเว็บ (เรียงตามขนาดกองไทยที่ลงทุน) แล้วเติมลง `config/masters.json` โดยใช้ `master_key` เป็นชื่อรายการ

```json
{
  "ชื่อ master_key จากไฟล์ csv": {
    "country": {"United States": 60.0, "Japan": 40.0},
    "sector": {"Information Technology": 55.0, "Financials": 45.0},
    "benchmark": "ชื่อดัชนี",
    "asof": "2026-10-31",
    "source": "https://ลิงก์ factsheet กองแม่"
  }
}
```

(ตัวเลขข้างบนเป็นตัวอย่างรูปแบบ ไม่ใช่ข้อมูลจริง)

## แก้ป้ายภูมิภาค/ธีม

ระบบเดาจากชื่อกอง ถ้าผิดให้แก้ใน `config/overrides.json`:
`{"รหัสกอง": {"region": ["India"], "theme": []}}`

## ข้อจำกัด

- ยังไม่เคยรันกับ API จริง ทดสอบกับข้อมูลจำลองเท่านั้น
- ผลตอบแทนของ class จ่ายปันผลขึ้นกับความครบของประวัติปันผลจาก ก.ล.ต.
- ป้ายป้องกันค่าเงินอ่านคร่าว ๆ จากข้อความนโยบาย ให้ตรวจข้อความเต็มในหน้ากองทุน
- ไม่ใช่คำแนะนำการลงทุน

ถ้า workflow ล้มเหลว คัดลอกข้อความ error จาก log (ขั้น Download from SEC หรือ Build website) มาให้ตรวจ **อย่าส่ง API key**

## ทดสอบในเครื่อง

`python3 tests/test_metrics.py` · API จำลอง: `python3 tests/mock_sec.py` แล้วรัน fetch โดยตั้ง
`SEC_API_BASE=http://127.0.0.1:8765 SEC_API_KEY=test SEC_GAP=0`
