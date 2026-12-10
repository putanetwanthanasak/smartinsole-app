**STATUS: FILLED IN AND RECONCILED — MERGED TO v1.4, EXTENDED IN THIS REPO TO
v1.5, v1.6 AND v1.7 (see the v1.6 and v1.7 paragraphs below).** This file merges the
contract owner's authoritative `DATA-CONTRACT-v1.4-new.md` (adds §8.0
clinical background; drops `GAIT_ABNORMAL` and replaces it with the §8.3.1
gait-pattern advisory layer; carries the 1.2→1.3→1.4 revision history) with
the same one local correction this repo has carried since the v1.2 merge:
the §5.1 FSR formula's `offset_adc` subtraction and Pa→kPa `/1000` step,
fixed in this repo during earlier sessions (see `docs/reports/006-*.md` and
`docs/reports/008-*.md`, hardware-verified against real ADC/kPa pairs) and
confirmed **still missing** from the incoming v1.4 draft — the incoming
file's §5.1 is the same uncorrected formula the v1.2 draft had. That
correction still has not been sent back upstream to the contract owner as
of this merge; §5.1 in this file is the corrected version, the owner's
canonical copy is not. If the owner's document is ever re-pulled, re-check
§5.1 against those two reports before overwriting it again.

Also corrected in this merge: the incoming file's own H1 read "Data
Contract v1.0" while its metadata table and revision history both said
1.4 — an internal inconsistency in the file as received, not a repo-side
edit. Fixed to read v1.4 to match the rest of the document.

Reconciliation findings otherwise live in `docs/BACKLOG.md`, not here — this
file stays a straight copy of the contract text, not an annotated one,
except where explicitly marked (§8.3 carried one such flag through the v1.2
merge, now resolved by this version's own §8.3/§8.3.1 rewrite).

**v1.6 (2026-10-29, S8D) is defined in this repo, not by the contract
owner.** The real insole had 8 FSR and 8 NTC per foot, NTC i next to FSR i
(user decision 2026-10-29; reduced to 6 + 6 by v1.7). Sections changed for v1.6 are written in English
(repo rule); the rest is the owner's text as before. Appendix C was the
one-page summary for the hardware team (rewritten for v1.7). Not yet confirmed by the hardware
team (Appendix B) or the contract owner.

**v1.7 (2026-11-25, S11) is defined in this repo, not by the contract
owner.** Each foot has 6 sites, the v1.6 indexes 0–5 with their v1.6
meaning: a round thin-film pressure sensor (a generic FSR 402-style
part, user 2026-12-02; "FSR" in this document) and an NTC
next to it at each site (user decision 2026-11-25). The insoles keep 8
pressure sensors physically; the firmware reads only sites 0–5. The v1.6
medial arch (6) and lateral heel (7) are no longer read. Sensor packets are
200 bytes (N = 6), the temperature v2 packet is `8 + 3 × count` bytes with
count 6 (26 bytes), the calibration JSON lists exactly 6 channels and
Model A takes `[1, 100, 24]`. Appendix C is rewritten for the hardware
team. Not yet confirmed by the hardware team or the contract owner.

---

# SmartInsole — Data Contract v1.7

**เอกสารสัญญาข้อมูลกลาง** สำหรับทีมฮาร์ดแวร์ (ESP32), ทีมแอปพลิเคชัน (React Native) และทีมปัญญาประดิษฐ์

| | |
|---|---|
| เวอร์ชัน | 1.7 |
| สถานะ | ร่างเพื่อพิจารณา — ต้องได้รับการยืนยันจากทั้ง 3 ทีมก่อนเริ่มพัฒนา |
| ขอบเขต | นิยาม BLE protocol, หน่วยวัด, โครงสร้างข้อมูล, และ interface ของโมเดล |

> **หลักการ:** เอกสารนี้คือจุดเดียวที่กำหนดว่าข้อมูลหน้าตาเป็นอย่างไร ทุกทีมพัฒนาแยกกันได้โดยยึดเอกสารนี้เป็นข้อตกลง หากต้องการเปลี่ยนแปลง ต้องแก้ที่เอกสารนี้ก่อนและแจ้งทุกทีม พร้อมเพิ่มเลขเวอร์ชัน

---

## 1. ภาพรวมสถาปัตยกรรมข้อมูล

```
┌─────────────────┐         ┌─────────────────┐
│  Insole ซ้าย     │         │  Insole ขวา      │
│  ESP32-C3       │         │  ESP32-C3       │
│  FSR×6, IMU×1   │         │  FSR×6, IMU×1   │
│  NTC×6          │         │  NTC×6          │
└────────┬────────┘         └────────┬────────┘
         │                           │
         └────────── BLE ────────────┘
                      │
              ┌───────▼────────┐
              │  Mobile App    │
              │  (React Native)│
              │  ┌──────────┐  │
              │  │ SQLite   │  │  ← ข้อมูลดิบ + ประวัติ
              │  └──────────┘  │
              │  ┌──────────┐  │
              │  │ TFLite   │  │  ← จำแนกท่าเดิน
              │  └──────────┘  │
              └───────┬────────┘
                      │ HTTPS (สรุป + alert เท่านั้น)
              ┌───────▼────────┐
              │   Firebase     │
              └────────────────┘
```

**กฎสำคัญ:** ข้อมูลไหลทางเดียวเสมอ `Insole → App → Cloud` — แผ่นรองเท้าไม่ติดต่อ Firebase โดยตรงในเฟสแรก

---

## 2. BLE Specification

### 2.1 การประกาศตัว (Advertising)

| รายการ | ค่า |
|---|---|
| Device Name (ซ้าย) | `SMARTINSOLE-L` |
| Device Name (ขวา) | `SMARTINSOLE-R` |
| Advertising Interval | 100 ms (ขณะยังไม่เชื่อมต่อ) |
| TX Power | 0 dBm |

แอปใช้ **Service UUID** ในการ filter การสแกน ไม่ใช้ชื่ออุปกรณ์ (ชื่ออาจถูกระบบปฏิบัติการ cache ไว้ผิดพลาดได้)

### 2.2 GATT Service & Characteristics

**Service UUID:** `f0a5c000-9b4d-4e8a-a3c1-72d6e1b45900`

| Characteristic | UUID (ต่อท้าย) | Properties | ความถี่ | ขนาด |
|---|---|---|---|---|
| Sensor Stream | `...b45901` | Notify | 6.25 Hz | 200 bytes (v1.7: N = 6, 8 samples) |
| Temperature | `...b45902` | Notify | 1/30 Hz | 26 bytes (v1.7: temperature v2, 6 sites) |
| Device Status | `...b45903` | Read, Notify | เมื่อเปลี่ยนแปลง | 8 bytes |
| Control | `...b45904` | Write | ตามคำสั่ง | 1–16 bytes |
| Calibration | `...b45905` | Read | ครั้งเดียวตอน connect | สูงสุด 512 bytes |

### 2.3 การตั้งค่าการเชื่อมต่อ

| พารามิเตอร์ | ค่าที่ต้องการ | ค่าสำรอง |
|---|---|---|
| MTU | 247 bytes | หากเจรจาไม่สำเร็จ → ลดเหลือ 4 samples/packet |
| Connection Interval | 15–30 ms | — |
| Slave Latency | 0 | — |
| Supervision Timeout | 4000 ms | — |

> **v1.7:** a full packet at N = 6 is 200 bytes, which fits MTU 247 (200 +
> 3 ATT header bytes). The 4-sample fallback needs 8 + 4 × 24 = 104 bytes,
> i.e. MTU ≥ 107; below that the app shows a visible "MTU too small" problem
> instead of a silent link. (v1.6, N = 8: 232 bytes, fallback 120.)

> **หมายเหตุสำหรับทีมแอป:** Android ต้องเรียก `requestMTU(247)` หลัง connect สำเร็จ **ก่อน** เปิด notification ส่วน iOS จัดการเองอัตโนมัติ

---

## 3. รูปแบบแพ็กเก็ต (Packet Format)

ทุกค่าเป็น **little-endian**

### 3.1 Sensor Stream Packet (200 bytes at N = 6, v1.7)

รวม 8 samples ต่อ 1 packet → ส่ง 6.25 ครั้ง/วินาที (ได้อัตราสุ่มจริง 50 Hz)

**v1.7:** a packet is `8 + count × (2N + 12)` bytes, where N is the number
of FSR channels in the calibration JSON (§5.1). N must be 6: a sample is 24
bytes and a full packet 200 bytes. (v1.6 had N = 8: 28 and 232 bytes.)

**Header (8 bytes)**

| Offset | ขนาด | ชนิด | ฟิลด์ | คำอธิบาย |
|---|---|---|---|---|
| 0 | 2 | uint16 | `seq` | ลำดับ packet วนกลับที่ 0 เมื่อครบ 65535 ใช้ตรวจจับ packet หาย |
| 2 | 4 | uint32 | `t0_ms` | เวลาของ sample แรกในหน่วย ms นับจาก boot |
| 6 | 1 | uint8 | `count` | จำนวน sample ในแพ็กเก็ตนี้ (ปกติ = 8) |
| 7 | 1 | uint8 | `flags` | bit0 = ข้อมูลอิ่มตัว (saturated), bit1 = อยู่ระหว่าง calibration |

**Sample Block (24 bytes × 8, v1.7)**

| Offset | Size | Type | Field | Unit |
|---|---|---|---|---|
| +0 | 12 | uint16 × 6 | `fsr[0..5]` | divider voltage, 12-bit counts of 3.3 V (0–4095; §5.1) |
| +12 | 6 | int16 × 3 | `accel[x,y,z]` | 4096 LSB/g |
| +18 | 6 | int16 × 3 | `gyro[x,y,z]` | 32.8 LSB/(°/s) |

ระยะห่างระหว่าง sample = 20 ms คงที่ → เวลาของ sample ที่ `i` คือ `t0_ms + (i × 20)`

**Sensor sites (v1.7; the same index on both feet).** FSR i and NTC i sit
together: index i is FSR channel i in the sensor stream and temperature
site i in the temperature packet (§3.2). Positions are approximate, in mm,
on the left foot seen from above: x from the insole's lateral edge toward
the medial side, y from the back edge of the heel toward the toes. The
right foot is the mirror image (the same index has the same x and y from
its own lateral edge and heel). The machine-readable copy is
`shared/sensor_layout.json`; the Thai names are the app's draft copy.

| Index | Site | App id | Thai name (draft) | x, y (mm) | Note |
|---|---|---|---|---|---|
| 0 | Hallux | `hallux` | "นิ้วหัวแม่เท้า" | 70, 247 | |
| 1 | 1st metatarsal head (MTH1) | `meta1` | "โคนนิ้วหัวแม่เท้า" | 75, 197 | |
| 2 | 2nd–3rd metatarsal heads (MTH2–3) | `meta3` | "กลางหน้าเท้า" | 48, 205 | v1.5: 3rd metatarsal head |
| 3 | 5th metatarsal head (MTH5) | `meta5` | "โคนนิ้วก้อย" | 22, 197 | |
| 4 | Lateral midfoot | `midfoot` | "ขอบเท้าด้านนอก" | 18, 140 | |
| 5 | Heel centre | `heel` | "กลางส้นเท้า" | 43, 38 | |

Indexes 0–5 have meant the same since v1.5, so every file and stored alert
keeps its channel numbers and ids. **Retired in v1.7:** v1.6 also had
6 = medial arch (`medialArch`, "อุ้งเท้า", 59, 126) and 7 = lateral heel
(`lateralHeel`, "ส้นเท้าด้านนอก", 22, 82). Their pressure sensors are still in
the insole but are not read and have no NTC. The ids stay reserved: data
recorded in v1.6 may name them, and the app shows those old records with
these names (no new data uses them).

### 3.2 Temperature Packet v2 (26 bytes at 6 sites, v1.7)

One reading of all 6 sites every 30 s; site i is the NTC next to FSR i
(§3.1). **v1.7 generalizes v2:** the packet is `8 + 3 × count` bytes and the
quality bytes start at `8 + 2 × count`; `count` must be 6, so the packet is
26 bytes. (v1.6 had count 8: 32 bytes, quality at 24.)

| Offset | Size | Type | Field | Unit |
|---|---|---|---|---|
| 0 | 2 | uint16 | `seq` | — |
| 2 | 4 | uint32 | `t_ms` | ms since boot |
| 6 | 1 | uint8 | `count` | number of sites; must be 6 |
| 7 | 1 | uint8 | `reserved` | 0 (ignored by the app) |
| 8 | 12 | int16 × 6 | `temp[0..5]` | 0.01 °C (3180 = 31.80 °C) |
| 20 | 6 | uint8 × 6 | `quality[0..5]` | per site: 0 = normal, 1 = poor contact, 2 = sensor error |

- `-32768` in `temp[i]` means site i could not be read. The app shows "no
  data" for that site, never a number. A board with no NTC fitted sends
  `-32768` with quality 2 at every site.
- The app rejects, and counts per foot on Diagnostics, checked in this
  order: anything shorter than the 8-byte header, the v1.5 12-byte packet,
  or a length other than `8 + 3 × count` for the packet's own `count`
  (`tempLength`); a packet whose length matches its count but whose
  `count` is not 6 (`tempCount`, so a v1.6 32-byte packet with count 8
  shows as "count 8"); a quality byte above 2 (`invalidQuality`).
- The v1.5 packet (12 bytes: `temp_forefoot`, `temp_heel`, one `quality`)
  and the v1.6 8-site packet are not accepted.

### 3.3 Device Status Packet (8 bytes)

| Offset | ขนาด | ชนิด | ฟิลด์ | คำอธิบาย |
|---|---|---|---|---|
| 0 | 1 | uint8 | `battery_pct` | 0–100; 255 = no battery (external power, see below) |
| 1 | 2 | uint16 | `battery_mv` | แรงดันจริง (mV) |
| 3 | 1 | uint8 | `foot_side` | 0 = ซ้าย, 1 = ขวา |
| 4 | 1 | uint8 | `fw_major` | เวอร์ชัน firmware |
| 5 | 1 | uint8 | `fw_minor` | — |
| 6 | 1 | uint8 | `state` | 0 = idle, 1 = streaming, 2 = error |
| 7 | 1 | uint8 | `error_code` | 0 = ไม่มี, ดูภาคผนวก A |

**v1.6 addendum (2026-11-09, FW-1):** a board with no battery (powered over
USB on the bench) sends `battery_pct` 255 and `battery_mv` 0, never a made-up
charge level.

### 3.4 Control Commands (App → Insole)

| Opcode | ชื่อ | Payload | คำอธิบาย |
|---|---|---|---|
| `0x01` | START_STREAM | — | เริ่มส่งข้อมูล |
| `0x02` | STOP_STREAM | — | หยุดส่ง (เข้าโหมดประหยัดไฟ) |
| `0x03` | SYNC_TIME | uint64 (unix ms) | ตั้งเวลาอ้างอิงจากมือถือ |
| `0x04` | SET_RATE | uint8 (Hz) | เปลี่ยนอัตราสุ่ม (สำหรับทดสอบ) |
| `0x05` | TARE | — | ปรับ zero-point ของ FSR |
| `0x06` | REBOOT | — | รีสตาร์ต |

---

## 4. การซิงโครไนซ์เวลาระหว่างเท้าสองข้าง

**ปัญหา:** ESP32 สองตัวมีนาฬิกาแยกกัน ค่า `t_ms` ของแต่ละข้างเริ่มนับคนละจุด หากนำมาเทียบตรงๆ การคำนวณ symmetry และ CoP จะผิด

**วิธีแก้:**

1. เมื่อแอปเชื่อมต่อสำเร็จ ให้ส่ง `SYNC_TIME` พร้อม unix timestamp ปัจจุบันไปทั้งสองข้าง
2. แอปบันทึก `offset = unix_time_ณ_ขณะส่ง − t_ms_ล่าสุดที่ได้รับ` แยกของแต่ละข้าง
3. ทุก sample แปลงเป็น unix time ด้วย `t_unix = t_ms + offset`
4. ทำซ้ำทุก 5 นาที เพื่อชดเชย clock drift

**เกณฑ์ยอมรับ:** ความคลาดเคลื่อนระหว่างสองข้างต้องไม่เกิน **±10 ms** (ครึ่งหนึ่งของช่วง sample)

---

## 5. การแปลงหน่วย (Calibration)

### 5.1 FSR: ADC → kPa

**ข้อตกลง: ESP32 ส่ง raw ADC — แอปเป็นผู้คำนวณ — แต่ตาราง calibration เก็บไว้ในตัวแผ่นรองเท้า**

| องค์ประกอบ | อยู่ที่ไหน | เหตุผล |
|---|---|---|
| ข้อมูล ADC ดิบ | ส่งผ่าน BLE | เป็น source of truth เก็บไว้ re-calibrate ย้อนหลังได้ |
| ตาราง calibration | NVS ของ ESP32 | แผ่นรองเท้าพก identity ของตัวเองไปด้วย ใช้กับมือถือเครื่องใดก็ได้ |
| สูตรคำนวณ | โค้ดแอป | แก้ไขสูตรได้โดยไม่ต้อง flash firmware ใหม่ |

การออกแบบนี้แก้ปัญหาสำคัญ — หากผู้ป่วยมีแผ่นรองเท้าหลายคู่ หรือเปลี่ยนคู่ใหม่ แอปจะอ่านค่า calibration ที่ถูกต้องได้เองอัตโนมัติจาก characteristic `...b45905` ตอนเชื่อมต่อ ไม่ต้องให้ผู้ใช้ตั้งค่าเอง

> **หมายเหตุการ merge v1.4:** สูตรด้านล่างเป็นเวอร์ชันที่แก้ไขแล้วในรีโปนี้ (offset_adc
> subtraction + หาร 1000 แปลง Pa→kPa — ดู `docs/reports/006-*.md` และ
> `docs/reports/008-*.md`) ไม่ใช่ต้นฉบับจากเจ้าของสัญญา ซึ่งยังไม่มีการแก้ไขนี้ใน
> `DATA-CONTRACT-v1.4-new.md` ที่ได้รับมา (เหมือนกับสถานะตอน merge v1.2)

```
adc_corrected = max(0, adc − offset_adc)   // offset_adc = ค่า ADC ที่จุดศูนย์ (ไม่มีแรงกด) — ผลลัพธ์ของ TARE (opcode 0x05)
V_out = (adc_corrected / 4095) × 3.3
R_fsr = R_pulldown × (3.3 − V_out) / V_out
F_newton = a × R_fsr^b        // a, b จาก curve fitting รายชิ้น
P_kPa = F_newton / A_sensor / 1000   // A_sensor = พื้นที่รับแรงจริง (m²); F_newton / A_sensor คือหน่วย Pa — ต้องหาร 1000 เพื่อแปลงเป็น kPa
```

**v1.6 addendum (2026-11-09, FW-1):** `adc` (each `fsr[i]`, and `offset_adc`)
is the divider's output voltage in 12-bit counts of the 3.3 V supply,
`count = round(mV × 4095 / 3300)` from the chip's calibrated millivolts, not
the raw ADC code. An ESP32-C3 reads only up to 2.5 V (about 3100 counts) and
sets flags bit0 at that ceiling. Both firmware tracks send this unit, and the
per-sensor `a`/`b` fits use it.

ค่าที่ต่ำกว่าจุดศูนย์ (adc < offset_adc) หมายถึง drift หรือ noise ของเซนเซอร์ ไม่ใช่แรงกดติดลบ — จึง clamp ที่ 0 เสมอ

ทีมฮาร์ดแวร์ต้องส่งมอบ **ตาราง calibration** ในรูปแบบ JSON:

```json
{
  "device_id": "INSOLE-L-001",
  "r_pulldown_ohm": 10000,
  "sensor_area_m2": 0.000113,
  "channels": [
    { "index": 0, "a": 1.23e5, "b": -1.05, "offset_adc": 12 }
  ]
}
```

> **v1.7:** `channels` must list exactly 6 FSR channels, indexes 0–5 (§3.1).
> The app takes N from this list and refuses an insole whose list has any
> other count: the connection shows "calibration rejected", nothing streams,
> and Diagnostics shows `N 8 (needs 6)` (for example) and the reject
> `calibrationFsrCount`. (v1.6 needed 8.)

### 5.2 IMU

```
accel_g   = raw / 4096.0
gyro_dps  = raw / 32.8
```

**v1.6 addendum (2026-11-09, FW-1): axes.** Both insoles use the same
right-handed frame: x toward the toes, y toward the wearer's left, z up out
of the insole into the foot. Lying flat at rest, accel z reads +1 g (+4096);
toes pointing down, x reads −1 g; left edge down, y reads −1 g. Rotation is
positive counter-clockwise about each axis (seen from its positive end). The
firmware maps the IMU chip's axes to this frame with a per-foot table,
because the chip sits differently in each foot's box.

### 5.3 อุณหภูมิ

```
temp_c = raw / 100.0
```

v1.7: the same for each of the 6 sites; `-32768` is no value (§3.2).

ESP32 แปลงจาก Steinhart-Hart ให้เรียบร้อยแล้ว เนื่องจากค่าคงที่ของ NTC ไม่ต้องปรับรายชิ้น

---

## 6. โครงสร้างข้อมูลภายในแอป (TypeScript)

```typescript
type FootSide = 'L' | 'R';

interface SensorSample {
  tUnixMs: number;
  side: FootSide;
  fsrKpa: number[];      // 6 values (v1.7), kPa, index = §3.1
  accelG: [number, number, number];
  gyroDps: [number, number, number];
}

interface TempReading {     // v1.7
  tUnixMs: number;
  side: FootSide;
  celsius: (number | null)[];  // 6 sites, index = §3.1; null = could not read
  quality: (0 | 1 | 2)[];      // per site
}

interface DeviceStatus {
  side: FootSide;
  batteryPct: number;
  connected: boolean;
  firmware: string;
  errorCode: number;
}

// ผลลัพธ์การประเมิน (มาจาก RuleBasedEngine หรือ TFLiteEngine)
interface RiskAssessment {
  tUnixMs: number;
  statusLevel: 1 | 2 | 3 | 4 | 5;
  gaitClass: GaitClass;
  confidence: number;          // 0.0–1.0
  deltaTC: (number | null)[];  // v1.7: per site, left − right; null unless
                               // both feet read that site with quality 0
  peakKpa: { L: number; R: number };
  ptiKpaS: { L: number; R: number };
  peakAsymmetryPct: number;    // PAI — ดูข้อ 8.2
  ptiAsymmetryPct: number;
  loadConcentrationPct: { L: number; R: number };
  symmetryScore: number;       // 0–100
  highRiskZones: RiskZone[];
  source: 'rule' | 'model';    // สำคัญ: ใช้เทียบ baseline กับ AI
}

interface RiskZone {
  side: FootSide;
  sensorIndex: number;
  labelTh: string;
  valueKpa: number;
}

type GaitClass =
  | 'normal'          // เดินปกติ
  | 'antalgic'        // เดินกะเผลก
  | 'toe_walking'     // เดินเขย่งปลายเท้า
  | 'heel_walking'    // เดินลงส้น
  | 'rotated_foot';   // เดินบิดเท้าเข้า/ออก
```

**หลักการออกแบบสำคัญ** — UI ต้องอ่านค่าจาก interface เหล่านี้เท่านั้น ห้ามอ่านจาก BLE โดยตรง เพื่อให้สลับระหว่าง Mock / Simulator / Real ได้โดยไม่แก้ UI

```typescript
interface IDataSource {
  connect(): Promise<void>;
  disconnect(): Promise<void>;
  onSample(cb: (s: SensorSample) => void): void;
  onTemp(cb: (t: TempReading) => void): void;
  onStatus(cb: (d: DeviceStatus) => void): void;
}
// implements: MockDataSource | SimulatorDataSource | BleDataSource
```

---

## 7. Interface ของโมเดลปัญญาประดิษฐ์

ระบบใช้โมเดล **2 ตัวทำงานต่อเนื่องกัน** ที่คนละระดับเวลา (Multi-Timescale) เพื่อแก้ปัญหาที่อัตราสุ่มของข้อมูลกลไก (50 Hz) กับอุณหภูมิ (1/30 Hz) ต่างกันประมาณ 1,500 เท่า จนไม่สามารถรวมไว้ในหน้าต่างเวลาเดียวกันได้

| | **Model A** — Gait Classifier | **Model B** — Risk Fusion |
|---|---|---|
| หน้าที่ | จำแนกรูปแบบการเดิน | ประเมินระดับความเสี่ยงรวม |
| สถาปัตยกรรม | CNN-LSTM (Single-Branch) | Dual-Branch Intermediate Fusion |
| Input | 24 channels จาก FSR + IMU (v1.7) | Embedding จาก A + อุณหภูมิ + ตัวชี้วัดสมมาตร |
| Window | 2 วินาที | 5 นาที |
| ความถี่ทำนาย | 1 Hz | ทุก 5 นาที |
| Output | Gait class (5 คลาส) | Status Level 1–5 |

> Model B คือส่วนที่ทำให้โครงงานนี้มี **Sensor Fusion แบบกิ่งคู่** ตามที่ระบุไว้ในตารางเปรียบเทียบกับงานวิจัยอื่น กิ่งหนึ่งรับข้อมูลกลไกความถี่สูง อีกกิ่งรับข้อมูลอุณหภูมิความถี่ต่ำ แล้วรวมกันที่ชั้นกลางก่อนตัดสินใจ

---

### 7.1 Model A — Input

| รายการ | ค่า |
|---|---|
| Shape | `[1, 100, 24]` (v1.7) |
| Window | 100 timesteps = 2 วินาที @ 50 Hz |
| Stride | 50 timesteps (overlap 50%) → ทำนายทุก 1 วินาที |
| Channels | 24 = (6 FSR + 3 accel + 3 gyro) × 2 feet (v1.7) |
| Preprocessing | S9 ("ทางเอ", decided 2026-10-25): (1) personal baseline — per foot and channel, the median of that foot's samples over a 30 s quiet-standing recording, subtracted from all 24 channels; (2) Min-Max — `((x − baseline) − min) / (max − min)` with min/max per channel from the training subjects only (per LOSO fold), no clipping. Was: z-score with the training mean/std |
| dtype | float32 |

**ลำดับ channel (ห้ามสลับ)**

```
 0– 5 : FSR left    index 0–5
 6– 8 : Accel left  x,y,z
 9–11 : Gyro left   x,y,z
12–17 : FSR right   index 0–5
18–20 : Accel right x,y,z
21–23 : Gyro right  x,y,z
```

v1.7: `shared/model_input.json` version 3 lists the 24 channel names in
this order. The names are the same as version 1's (the 6-FSR insole before
v1.6); the new number keeps a `normalization.json` made for version 1 or 2
refused. Temperature is still not a Model A input. (v1.6, version 2: 28
channels, 8 FSR per foot.)

> ทีม AI ต้องส่งมอบไฟล์ `normalization.json` ที่มี min/max ของทั้ง 24 channels (v1.7) มาพร้อมกับโมเดล มิฉะนั้นแอปจะ normalize ไม่ตรงกับตอนเทรน และผลจะเพี้ยนทั้งหมด

**Preprocessing, S9 (2026-11-01).** The two steps are fixed in `shared/model_preprocess.json` (version 1: `baselineSeconds` 30, `baselineStatistic` `"median"`, `baselineChannels` `"all"`, `scale` `"minmax"`, `clip` false, `normalizationMethod` `"baseline-minmax"`); the app and the Python reference refuse any other method value. `baselineSeconds` is read like a threshold (the app's recording length; training uses capture trial 00, 30 s by the protocol). Python reference: `tools/model/preprocess.py` (the training scripts use it); app: `mobile/lib/gait/preprocess.dart`. Both compute `((x − baseline) − min) / (max − min)` in float64 in that order, then round to float32; the median of an even count is `(a + b) × 0.5` of the two middle values. `shared/test_vectors/model_preprocess/vectors.json` (made by the Python script) is checked by the app's tests bit for bit.

- **Baseline in training:** each subject's capture trial 00 (the 30 s standing calibration, `docs/STUDY-CAPTURE.md`), per foot: the newest valid attempt whose two feet pass the baseline function below; without one the subject has no baseline (the error names each attempt's failure). The capture Saved screen shows this result right after trial 00, and `load_capture.py check` reports it.
- **Baseline in the app:** Researcher › "บันทึกค่ายืนนิ่ง 30 วินาที", from the 50 Hz path. Stored per foot and insole (calibration `device_id`, §5.1), the latest only. **Without a baseline for both connected insoles the app does not use Model A** (the rules classify, §7.5, and the Gait tab says why).
- **One baseline function (S9-2, BACKLOG 74, user decisions 2026-11-02):** both baselines come from the same per-foot function, `FootBaselineWindow` (`mobile/lib/gait/baseline_window.dart`) and its port `foot_baseline_window` (`tools/model/preprocess.py`), fed one sample at a time in order. **Window:** the first `baselineSeconds` × 50 samples that pass (1500 at 30 s; a sample count is that much sample time by rule 1, and a capture trial window `[start, start + 30 s)` holds about 1500 samples per foot when nothing is lost, 1499–1501 by the board clock against the phone's); later samples are ignored. **Refused**, in this order, with a named failure: a new streaming session after the first sample (`reconnected`), packets lost after the first sample (`lostPackets`), a TARE running (`calibrating`), a sample inside a segment the researcher marked invalid (`markedInvalid`, trial 00 only), not 6 FSR (`wrongInsole`; v1.6: 8), the walking gate (§8.3.2) on (`moved`), the foot's summed kPa at or below `steps.contactKpa` (`notLoaded`); samples ending before the window is full with every rule passed still give a baseline from the samples kept when they are at most `baselineToleranceSamples` (`model_preprocess.json`, 5 = 0.1 s; user decision 2026-11-02, found by the S9-2 spec review: a board clock a little slow against the phone puts 1499 samples in a clean 30 s trial 00), otherwise `tooShort` (e.g. a rehearsal's 10 s calibration). The live recording always fills the window. `shared/test_vectors/baseline/` (trial-00 CSVs made by `preprocess.py --make-vectors`) is matched exactly by the app through its trial-00 path and its live recorder.
- **`normalization.json` (version = `model_input.json`'s, 3):** `{"version": 3, "method": "baseline-minmax", "channels": [24 names], "min": [24], "max": [24]}`; min/max over the training subjects' gait trials 01–05 after each subject's baseline is subtracted. A z-score file (`mean` / `std`), another method, a different channel order or a max not above its min is refused. `tools/model/preprocess.py fit <session dirs> --out DIR` writes one per LOSO fold.

**S13 addendum (app 1.0.1+11, 2026-12-10): model input version 4.**
`shared/model_input_v4.json` keeps the 24 channels above in the same
order and adds 12 FSR validity masks (`L_fsr0_valid` … `R_fsr5_valid`,
1 = valid): tensor `[1, 100, 36]`. The deployed model is the frozen ML-2
v2 core re-exported with a mask-aware wrapper
(`tools/model/export_ml2_masked.py`, report 051): a masked channel's
input may be any finite value (the app writes 0) and is replaced by its
training neutral value; IMU inputs are not read. The app computes the
masks live with the rules and parameters in the file's `validity` block
(`mobile/lib/gait/fsr_validity.dart`, mirrored by
`tools/model/app_s13.py`); a window with more than
`maxMaskedFsrPerFoot` (3) masked FSR on a foot gets no model result.
The baseline rule is `shared/model_preprocess_v2.json` (`baselineRule`
`"training-fallback"`, `baselineMinRows` 500), which replaces the S9-2
window rule above in the app; trial 00 uses it too, for display. The
`normalization.json` for this model has `"version": 4` and the same 24
channels. `shared/model_input.json` (v3) and
`shared/model_preprocess.json` (v1) are unchanged: the frozen ML-2
config hashes them. Thesis results come from the tag `ml2-v2-frozen`.

### 7.2 Model A — Output

| รายการ | ค่า |
|---|---|
| Shape | `[1, 5]` (softmax) — ชื่อ output: `gait_probs` |
| Shape | `[1, 32]` (embedding) — ชื่อ output: `gait_embedding` |
| การตีความ | `argmax` = คลาส, `max` = confidence |

| Index | คลาส | คำอธิบาย |
|---|---|---|
| 0 | `normal` | เดินตามธรรมชาติ |
| 1 | `antalgic` | เดินกะเผลก ลงน้ำหนักข้างหนึ่งสั้นลง |
| 2 | `toe_walking` | เดินเขย่งปลายเท้า ส้นเท้าแตะพื้นน้อยหรือไม่แตะ |
| 3 | `heel_walking` | เดินลงส้นหนัก ปลายเท้าแตะพื้นน้อย |
| 4 | `rotated_foot` | เดินบิดปลายเท้าเข้าใน (in-toeing) หรือออกนอก (out-toeing) |

> **เปลี่ยนจากเวอร์ชัน 1.1:** คลาสเดิม (`minor_asymmetry`, `high_pressure`, `abnormal_gait`, `critical`) เป็นระดับความเสี่ยง ซึ่งไม่สามารถใช้เป็นป้ายกำกับ (label) ในการเก็บข้อมูลกับอาสาสมัครสุขภาพดีได้ เพราะไม่มีทางสั่งให้คนเดิน "แบบ critical" — ระดับความเสี่ยงเป็น**ผลลัพธ์ของการประเมิน** ไม่ใช่ท่าทางที่จำลองได้ คลาสใหม่จึงเปลี่ยนเป็น**รูปแบบการเดิน**ที่อาสาสมัครทำตามคำสั่งได้จริงตามโปรโตคอลการทดสอบ (ดู `SmartInsole_TestProtocol_v1.md`)
>
> **Output shape ไม่เปลี่ยน** — ยังเป็น 5 คลาสเท่าเดิม เปลี่ยนเฉพาะความหมายของแต่ละ index
>
> **โมเดลไม่ได้ตัดสินความเสี่ยงโดยตรง** — `gaitClass` กับ `statusLevel` ใน `RiskAssessment` (ข้อ 6) เป็นคนละค่ากัน `statusLevel` มาจากกฎเกณฑ์ทางคลินิกที่คำนวณจากตัวชี้วัด (PTI, peak, PAI, load concentration — ข้อ 8) ไม่ใช่จาก `argmax` ของโมเดลนี้ ความสัมพันธ์ระหว่างรูปแบบการเดินกับความเสี่ยงเป็นสิ่งที่ต้องพิสูจน์ด้วยข้อมูลจากการทดลอง ไม่ใช่ข้อสมมติที่ฝังไว้ในโมเดล

> โมเดลต้องส่งออก **สอง output** — ทั้ง probability และ embedding ขนาด 32 มิติจากชั้นก่อน softmax เพราะ Model B ใช้ embedding เป็น input ไม่ใช่ใช้ผลคลาสสุดท้าย (embedding เก็บข้อมูลได้ละเอียดกว่ามาก)

### 7.3 Model B — Input

**Branch 1: กลไก (จาก Model A)** — ขนาด `[1, 300, 32]`

รวม embedding 300 ครั้ง (5 นาที × 60 วินาที) จาก Model A

**Branch 2: อุณหภูมิและตัวชี้วัดรวม** — ขนาด `[1, 10, 8]`

10 timesteps (5 นาที ÷ 30 วินาที) × 8 features:

| Index | Feature | หน่วย |
|---|---|---|
| 0 | อุณหภูมิเนินปลายเท้าซ้าย | °C |
| 1 | อุณหภูมิเนินปลายเท้าขวา | °C |
| 2 | อุณหภูมิส้นเท้าซ้าย | °C |
| 3 | อุณหภูมิส้นเท้าขวา | °C |
| 4 | ΔT เนินปลายเท้า (L−R) | °C |
| 5 | ΔT ส้นเท้า (L−R) | °C |
| 6 | Peak Asymmetry Index | % |
| 7 | PTI Asymmetry Index | % |

> **v1.7, to be redefined:** features 0–5 name the v1.5 forefoot and heel
> sites. With 6 sites per foot they have to be redefined (for example per
> site, or the largest |ΔT| and its site) before Model B is trained. Out of
> scope for S8D and S11 (`docs/BACKLOG.md` item 66).

### 7.4 Model B — Output

| รายการ | ค่า |
|---|---|
| Shape | `[1, 5]` (softmax) |
| การตีความ | `argmax + 1` = Status Level 1–5 |

### 7.5 เกณฑ์ยอมรับ

| รายการ | Model A | Model B |
|---|---|---|
| ขนาดไฟล์ `.tflite` | ≤ 10 MB | ≤ 2 MB |
| Inference time (มือถือระดับกลาง) | ≤ 100 ms | ≤ 200 ms |
| Confidence ขั้นต่ำที่ยอมรับผล | 0.60 | 0.60 |

หาก confidence ต่ำกว่าเกณฑ์ หรือโมเดลยังไม่พร้อมใช้งาน แอปจะใช้ผลจาก `RuleBasedEngine` แทนโดยอัตโนมัติ

### 7.6 ลำดับการพัฒนา

Model A ต้องเสร็จก่อน Model B เสมอ เนื่องจาก Model B ใช้ embedding จาก Model A เป็น input — ระหว่างที่ Model B ยังไม่พร้อม ให้ใช้ `RuleBasedEngine` ทำหน้าที่ประเมิน Status Level แทน ซึ่งยังใช้เป็น baseline เปรียบเทียบในรายงานผลการทดลองได้ด้วย

---

## 8. เกณฑ์การแจ้งเตือน (Alert Rules)

### 8.0 พื้นหลังทางคลินิก: กลไกการเกิดแผลกดทับในผู้ป่วยเบาหวาน

หัวข้อนี้อธิบาย**เหตุผลทางคลินิก**ว่าทำไมระบบต้องเฝ้าระวังแรงกดและอุณหภูมิ ไม่ใช่แค่ข้อกำหนดทางเทคนิค — ใช้เป็นพื้นฐานอ้างอิงสำหรับเกณฑ์ทุกข้อในหัวข้อ 8

**กลไกเกิดแผลมี 3 ขั้นตอนที่ต่อเนื่องกัน (International Working Group on the Diabetic Foot, 2023):**

1. **เส้นประสาทรับความรู้สึกเสื่อม (sensory neuropathy) → สูญเสียการรับความรู้สึกป้องกันตัว (Loss of Protective Sensation, LOPS)**
   ผู้ป่วยรับรู้แรงกด ความเจ็บ และอุณหภูมิได้น้อยลงหรือไม่รู้สึกเลย ทำให้บาดเจ็บเล็กน้อยจากแรงกดซ้ำๆ ไม่ถูกตรวจพบและลุกลามกลายเป็นแผล — นี่คือจุดเชื่อมโยงหลักระหว่างเส้นประสาทเสื่อมกับการเกิดแผล

2. **เส้นประสาทสั่งกล้ามเนื้อเสื่อม (motor neuropathy) → โครงสร้างเท้าเปลี่ยนรูป**
   กล้ามเนื้อเล็กภายในเท้าฝ่อลง เกิดความไม่สมดุลระหว่างกล้ามเนื้องอ-เหยียด นำไปสู่นิ้วเท้าโก่งงอ (claw/hammer toe) และหัวกระดูกฝ่าเท้ายื่นเด่นขึ้น ทำให้ตำแหน่งจุดรับน้ำหนักเปลี่ยนไปจากเดิม

3. **แรงกดสะสมที่จุดใหม่ + ไม่รู้สึกเจ็บ → หนังด้าน → แผล**
   ร่างกายตอบสนองต่อแรงกดสูงด้วยการสร้างหนังด้าน (callus) ซึ่งกลับเพิ่มแรงกดที่จุดนั้นมากขึ้นไปอีกเป็นวงจรลูป จนเนื้อเยื่อใต้ผิวสลายตัวกลายเป็นแผล ตำแหน่งที่พบบ่อยที่สุดคือ**ส้นเท้าและหัวกระดูกฝ่าเท้า** (Neuropathic Ulcer, StatPearls)

**ประเด็นสำคัญที่ทำให้ระบบนี้มีความหมาย:** ผู้ป่วยไม่ได้ตั้งใจลงน้ำหนักผิดตำแหน่ง แต่**เพราะรับรู้ไม่ได้ จึงไม่ปรับท่าเดินเพื่อเลี่ยงจุดที่รับแรงเกิน** ต่างจากคนสุขภาพดีที่ร่างกายจะปรับท่าเดินอัตโนมัติทันทีที่รู้สึกเจ็บหรือไม่สบาย ระบบเฝ้าระวังที่ตรวจจับแรงกดสะสมได้จึงทำหน้าที่แทนความรู้สึกที่ผู้ป่วยสูญเสียไป

> **ข้อจำกัดที่ต้องระบุในเล่ม:** อาสาสมัครในโปรโตคอลการทดสอบ (`SmartInsole_TestProtocol_v1.md`) เป็นคนสุขภาพดีที่จำลองท่าเดิน ซึ่งยังคงรับรู้ความรู้สึกและปรับตัวได้ตามปกติตลอดการทดสอบ ข้อมูลที่เก็บได้จึงแสดง**แรงกดที่เกิดจากท่าทางการเดินเพียงอย่างเดียว** ไม่ได้จำลอง**พฤติกรรมของผู้ป่วยที่ไม่รู้สึกตัวและไม่ปรับท่าเดิน** ซึ่งเป็นกลไกที่แท้จริงของการเกิดแผลกดทับในทางคลินิก การนำระบบไปใช้กับผู้ป่วยจริงจึงยังต้องมีการศึกษาต่อเนื่องเพื่อยืนยันประสิทธิภาพ

### 8.1 หลักการ: ใช้ความสมมาตรแทนค่าฐานส่วนบุคคล

ระบบ **ไม่เก็บ baseline ส่วนบุคคล** เนื่องจากข้อจำกัดด้านการเก็บข้อมูลผู้ใช้และเพราะกลุ่มทดสอบของโครงงานเป็นอาสาสมัครสุขภาพดีที่จำลองท่าเดินผิดปกติ ซึ่งไม่มีค่าฐานระยะยาวให้เก็บอยู่แล้ว

> **S9 note:** the quiet-standing baseline of §7.1 is a Model A input step only (it removes each insole's resting offset before the model sees the window). No alert threshold and no status level uses it; the rules in this section stay symmetry-based.

แทนที่จะเทียบกับประวัติของผู้ใช้ ระบบใช้ **เท้าอีกข้างของผู้ใช้เองเป็นกลุ่มควบคุม** ซึ่งเป็นหลักการเดียวกับที่เกณฑ์ ΔT 2.2 °C ของ Lavery ใช้อยู่ — งานวิจัยไม่ได้กำหนดว่าอุณหภูมิสัมบูรณ์เท่าใดคืออันตราย แต่กำหนดจากผลต่างระหว่างสองข้างที่วัดพร้อมกัน เพราะวิธีนี้ตัดตัวแปรกวนอย่างอุณหภูมิห้อง น้ำหนักตัว และช่วงเวลาของวันออกไปได้เกือบทั้งหมด

**ข้อดีเพิ่มเติม** — ระบบใช้งานได้ทันทีตั้งแต่นาทีแรกที่สวมใส่ ไม่ต้องรอสะสมข้อมูล และเทียบระหว่างผู้ใช้ต่างคนได้โดยไม่ต้องปรับค่าตามน้ำหนักตัว

### 8.2 ตัวชี้วัดเชิงสมมาตร

| ตัวชี้วัด | สูตร | เกณฑ์ |
|---|---|---|
| Peak Asymmetry Index (PAI) | `abs(L−R) / ((L+R)/2) × 100` | > 15% = เฝ้าระวัง |
| PTI Asymmetry Index | เทียบแรงกดสะสมซ้าย-ขวา | > 20% = เฝ้าระวัง |
| Load Concentration | `จุดที่สูงสุด / ผลรวม 6 จุด × 100` (v1.7) | จุดเดียว > 40% = เสี่ยง |
| Within-Session Drift | เทียบ 5 นาทีแรกกับ 5 นาทีท้าย | เพิ่ม > 25% = ล้า/ชดเชยท่าเดิน |

> **ข้อควรระวัง** — การเทียบซ้าย-ขวาใช้ FSR คนละชุด หากเซนเซอร์สองข้างให้ค่าไม่ตรงกันจะเกิดความไม่สมมาตรปลอม (False Asymmetry) จึงต้องทำ **bench calibration** ตอนประกอบ โดยกดแผ่นรองเท้าทั้งคู่ด้วยน้ำหนักมาตรฐานเดียวกันแล้วบันทึกค่าชดเชยลง NVS (ดูข้อ 5.1) ขั้นตอนนี้ทำครั้งเดียวที่โรงงาน/ห้องแล็บ ไม่ต้องเก็บข้อมูลจากผู้ใช้เลย

> **v1.7:** the sum is over the 6 sites again, the layout
> `asymmetry.concentrationPct` (40 %), `steps.contactKpa` (a sum over the
> zones) and the `gait.*` PTI shares were set for. v1.6 divided by 8 zones
> and flagged them for SR (`docs/BACKLOG.md` items 64 and 65, resolved by
> S11). SR still records how often they fire on the real boards, like
> every provisional value.

### 8.3 เกณฑ์รายตัว

| รหัส | เงื่อนไข | ระดับ | ที่มา |
|---|---|---|---|
| `TEMP_DELTA` | ΔT ซ้าย-ขวา ตำแหน่งเดียวกัน > 2.2 °C ต่อเนื่อง ≥ 2 ครั้งวัด | 4 | Lavery et al. (2004) |
| `PRESSURE_WATCH` | จุดใดจุดหนึ่ง > 75 kPa | 2 | เกณฑ์เฝ้าระวังของโครงงาน |
| `PRESSURE_PEAK` | Peak > 200 kPa ขณะเดิน | 3 | Owings et al. (2009) |
| `PRESSURE_PTI` | PTI > 80 kPa·s สะสมในหน้าต่าง 1 ชม. | 3 | Waaijman et al. (2014) |
| `ASYMMETRY_PEAK` | PAI > 15% ต่อเนื่อง ≥ 20 ก้าว | 2 | ตัวชี้วัดของโครงงาน |
| `LOAD_CONCENTRATION` | จุดเดียวรับน้ำหนัก > 40% ของฝ่าเท้า | 3 | ตัวชี้วัดของโครงงาน |
| `DEVICE_LOST` | ขาดการเชื่อมต่อ > 5 นาที | 1 | — |
| `BATTERY_LOW` | แบตเตอรี่ < 15% | 1 | — |

> **`TEMP_DELTA` per site (v1.6, user decision 2026-10-29; 6 sites since v1.7).** The rule
> is applied per site: site i qualifies when |ΔT_i| (left site i − right
> site i, both read with quality 0 in the same reading pair) is above
> `deltaC` on `consecutiveReadings` consecutive reading pairs. There is one
> alert per warmer foot: it names the qualifying site with the largest |ΔT|
> (stored as its zone id), its details list every qualifying site with its
> |ΔT| and when it qualified (`tempSites`), and repeat suppression (§8.5) is
> per code and foot (`TEMP_DELTA|side`). Like every rule, the alert is
> raised when the foot's condition starts to hold, not again while it
> keeps holding. A site that qualifies on the same foot while that
> condition holds, or while the alert suppresses repeats, is added to the
> alert's `tempSites`, not raised as a new alert. An alert stored before
> v1.6 (no `tempSites`) is never extended: during its suppression window
> right after the update, a newly qualifying site is only logged.

> **`GAIT_ABNORMAL` ถูกตัดออกใน v1.2** — เดิม (v1.1) กฎนี้ยิงแจ้งเตือนจาก `argmax` ของ Model A ตรงๆ เมื่อทายคลาส index 3 หรือ 4 (ตอนนั้นคือ `abnormal_gait`/`critical` ซึ่งเป็นระดับความเสี่ยง) แต่ v1.2 เปลี่ยนคลาสของโมเดลเป็นรูปแบบการเดิน (ข้อ 7.2) ทำให้ index 3/4 กลายเป็น `heel_walking`/`rotated_foot` ซึ่งเป็นแค่ท่าทาง ไม่มีนัยความเสี่ยงในตัวเอง การคงกฎเดิมไว้จะเตือนผิดทุกครั้งที่มีคนเดินลงส้นตามปกติ จึงตัดออกจากเกณฑ์แจ้งเตือนไปก่อน แทนที่ด้วยชั้นข้อความเสริมในข้อ 8.3.1 ที่ไม่สร้างเกณฑ์แจ้งเตือนใหม่ ไม่กระทบ `statusLevel`

#### 8.3.1 ข้อความเสริมตามรูปแบบการเดิน (ไม่ใช่เกณฑ์แจ้งเตือนใหม่)

เมื่อเกณฑ์ข้อใดข้อหนึ่งข้างต้น (`PRESSURE_WATCH`/`PRESSURE_PEAK`/`PRESSURE_PTI`/`LOAD_CONCENTRATION`) ทริกเกอร์ที่โซนใดโซนหนึ่ง **และ** ในช่วงเวลาเดียวกัน Model A ทายรูปแบบการเดินที่สอดคล้องกับโซนนั้นด้วย confidence ≥ `MIN_CONFIDENCE` (0.60) ให้เติมข้อความอธิบายเหตุผลต่อท้ายข้อความแจ้งเตือนเดิม **โดยไม่เปลี่ยนระดับ (`statusLevel`) หรือสร้างเกณฑ์แจ้งเตือนใหม่**

| รูปแบบการเดิน | โซนที่เกี่ยวข้อง | ข้อความเสริม (ไทย) | ที่มา |
|---|---|---|---|
| `heel_walking` | heel | "ตรวจพบรูปแบบเดินลงส้น ซึ่งอาจเพิ่มแรงกดบริเวณส้นเท้า" | ส้นเท้าเป็นหนึ่งในบริเวณเสี่ยงแผลกดทับหลักตามวรรณกรรม (Ahmad Sharoni et al., 2021) |
| `toe_walking` | hallux, meta1 | "ตรวจพบรูปแบบเดินเขย่งปลายเท้า ซึ่งอาจเพิ่มแรงกดบริเวณปลายเท้า" | นิ้วหัวแม่เท้าและหัวกระดูกฝ่าเท้าที่ 1 เป็นบริเวณเสี่ยงแผลกดทับหลักตามวรรณกรรม (Ahmad Sharoni et al., 2021); PPP บริเวณปลายเท้าสูงกว่ากลุ่มควบคุมในผู้ป่วยเบาหวานที่มีเส้นประสาทเสื่อม (Mueller et al.) |
| `rotated_foot` (in-toeing) | midfoot, meta5 | "ตรวจพบรูปแบบเดินบิดเท้าเข้า ซึ่งงานวิจัยพบว่าเพิ่มแรงกดด้านนอกเท้าได้ถึง 61% (กลางเท้า) และ 49% (ปลายเท้า)" | Chang et al. — การเดิน in-toeing เพิ่มภาระกลางเท้า/ปลายเท้าฝั่งนอกอย่างมีนัยสำคัญ |
| `rotated_foot` (out-toeing) | midfoot, meta1 | "ตรวจพบรูปแบบเดินบิดเท้าออก ซึ่งงานวิจัยพบว่าเพิ่มแรงกดด้านในเท้าได้ถึง 72% (กลางเท้า) และ 52% (ปลายเท้า)" | Chang et al. — การเดิน out-toeing เพิ่มภาระกลางเท้า/ปลายเท้าฝั่งในอย่างมีนัยสำคัญ |
| `antalgic` | — (ไม่ระบุจุดเจาะจง) | "ตรวจพบรูปแบบเดินไม่สมมาตร ควรตรวจสอบแรงกดทั้งสองข้างเทียบกัน" | ความไม่สมมาตรของการเดินสัมพันธ์กับแรงกดฝ่าเท้าที่เพิ่มขึ้นและความเสี่ยงต่อเนื้อเยื่ออ่อน (งานวิจัยกลุ่มผู้พิการขาส่วนล่าง — ใช้เป็นหลักฐานเชิงกลไก ไม่ใช่ประชากรเดียวกับกลุ่มทดสอบ) |
| `normal` | — | ไม่เติมข้อความ | — |

> **v1.7 zones:** the heel is site 5 (heel centre); `toe_walking` stays
> hallux and meta1. (v1.6 also counted site 7, the lateral heel; the medial
> arch, 6, had no note.)

**ข้อจำกัดที่ต้องระบุในเล่มกำกับตารางนี้เสมอ:**
1. งานวิจัยทั้งหมดข้างต้นวัด**การกระจายตัวของแรงกด** ไม่ใช่**อัตราการเกิดแผลจริง** จากรูปแบบการเดินนั้นๆ โดยตรง — ความเชื่อมโยงกับความเสี่ยงแผลกดทับมาจากการต่อกับความรู้แยกต่างหากว่าบริเวณแรงกดสูง = บริเวณเสี่ยงแผล ไม่ใช่ข้อสรุปที่วัดตรงในงานวิจัยเดียวกัน
2. หลักฐานมีน้ำหนักไม่เท่ากันในแต่ละท่า — `rotated_foot` มีงานที่ให้ผู้เข้าร่วมเดินเลียนแบบท่านั้นโดยตั้งใจแล้ววัดจริง (methodology ใกล้เคียงกับโปรโตคอลของโครงงานนี้ที่สุด) ส่วน `toe_walking`/`heel_walking` เป็นการต่อข้อเท็จจริงสองอย่างเข้าด้วยกัน (ไม่ได้วัดตรง) และ `antalgic` เป็นการอนุมานข้ามกลุ่มประชากร (ผู้พิการขาเทียม ไม่ใช่คนสุขภาพดีที่แกล้งเดินกะเผลก) จึงมีน้ำหนักอ่อนที่สุด ใช้ถ้อยคำ "อาจ" กำกับในสองท่านี้เพื่อสะท้อนความไม่แน่นอนนี้
3. ข้อความเสริมเหล่านี้มีไว้เพื่อ**อธิบายเหตุผล** ประกอบการแจ้งเตือนที่เกิดจากค่าที่วัดได้จริงเท่านั้น ไม่ใช่เกณฑ์ที่ใช้ตัดสินใจแจ้งเตือนเอง — ถ้าไม่มีเกณฑ์อื่นทริกเกอร์ ท่าเดินเพียงอย่างเดียวจะไม่ทำให้เกิดการแจ้งเตือน

**ข้อเสนอแนะงานวิจัยต่อ (บันทึกไว้ ยังไม่ทำในโครงงานนี้):** ความเชื่อมโยงระหว่างรูปแบบการเดินกับตัวชี้วัดความเสี่ยงที่วัดได้จริง (PTI/PAI/load concentration ต่อโซน) สามารถทดสอบได้จากข้อมูลที่เก็บจากอาสาสมัคร 30 คนโดยเปรียบเทียบแบบ paired กับท่า `normal` ของคนเดียวกัน — ยังไม่ได้ทำในเวอร์ชันนี้เพื่อไม่ให้เบี่ยงเบนขอบเขตของโครงงานจากการพัฒนาระบบไปเป็นงานวิจัยเชิงสถิติ

#### 8.3.2 เกณฑ์ตรวจจับการเดิน (Walking Gate) สำหรับ `PRESSURE_PEAK`

> **เพิ่มเติมนอกเอกสารต้นฉบับ (local addition, v1.5) — ยังไม่ส่งกลับให้เจ้าของสัญญา.** ต่างจากหมายเหตุใน §5.1 ซึ่งเป็นการ "แก้ไข" สูตรที่มีอยู่แล้วในเอกสารต้นฉบับให้ถูกต้อง ข้อ 8.3.2 นี้คือ "เพิ่ม" กลไกที่ไม่เคยมีอยู่ใน draft ใดของเจ้าของสัญญาเลย — implement แล้วจริงใน `AlertStore.ts`/`constants.ts` ของแอป (ดู `docs/BACKLOG.md` ข้อ 10 และ `docs/reports/017-*.md`) แต่ยังไม่เคยเสนอกลับให้เจ้าของสัญญารับทราบหรือรับรอง

ตาราง §8.3 กำหนดเงื่อนไข `PRESSURE_PEAK` ว่าต้องเป็น "Peak > 200 kPa **ขณะเดิน**" — ไม่ใช่ขณะนั่งหรือยืนนิ่งที่บังเอิญมีแรงกดสูงที่เท้า เดิมทีไม่มีกลไกใดในแอปตรวจสอบเงื่อนไข "ขณะเดิน" นี้เลย (พบระหว่างตรวจสอบเกณฑ์ทั้งหมดในตาราง §8.3 กับสิ่งที่ implement จริง) ข้อนี้อธิบายกลไกที่ `AlertStore` ใช้อุดช่องโหว่นั้น

**หลักการทำงาน:** ระดับแจ้งเตือนของ `PRESSURE_PEAK` (แรงกด > `alertKpa`) จะยิงแจ้งเตือนได้ก็ต่อเมื่อตรวจพบว่าผู้ใช้กำลังเดินอยู่ ณ ขณะนั้นเท่านั้น หากแรงกดสูงเกิดขึ้นขณะไม่ได้เดิน (เช่น นั่งพักโดยเท้าทับของหนัก) การแจ้งเตือนจะ**ไม่ตกไปเป็น "ไม่แจ้งเตือนเลย"** แต่ยังคงแสดงผลที่ระดับ `PRESSURE_WATCH` (เฝ้าระวัง) แทน เพราะเงื่อนไขของ `PRESSURE_WATCH` ในตาราง §8.3 ไม่มีข้อกำหนดเรื่อง "ขณะเดิน" กำกับไว้ — แรงกดสถิตสูงยังคงมีประโยชน์ที่จะแสดงบน heatmap แม้จะยังไม่ใช่อันตรายเฉียบพลันที่ควร push notification

**วิธีตรวจจับ:** คำนวณค่าเฉลี่ยของส่วนเบี่ยงเบน (mean deviation) ของขนาดเวกเตอร์ความเร่ง (accel magnitude = √(x²+y²+z²), หน่วย g) จาก 1g ในช่วงหน้าต่างเวลา `walkingWindowMs` ล่าสุด แล้วเทียบกับเกณฑ์ `walkingAccelG` — ถือว่า "กำลังเดิน" เมื่อค่าเฉลี่ยนี้ ≥ `walkingAccelG`

ใช้ **ขนาดเวกเตอร์** (ไม่ใช่ค่าจากแกนใดแกนหนึ่งของ IMU โดยตรง) เพราะทิศทางของ IMU ที่ติดอยู่กับเท้าหมุนเปลี่ยนไปตลอดวงจรการเดิน (gait cycle) — ขนาดเวกเตอร์เป็นค่าคงที่ (invariant) ที่ยังคง ≈1g เมื่อเท้านิ่ง ไม่ว่าเท้าจะวางในทิศทางใดขณะนั้น ในขณะที่การเทียบค่าจากแกนใดแกนหนึ่งตรงๆ จะไม่เป็น orientation-invariant — ผลลัพธ์จะแกว่งไปตามมุมที่เท้าวาง ไม่ใช่ตามการเคลื่อนไหวจริง

เพิ่มบล็อก `motion` ในโครงสร้าง `thresholds.json` ของข้อ 8.3:

```json
"motion": { "walkingAccelG": 0.15, "walkingWindowMs": 800 }
```

> **PROVISIONAL — สถานะเดียวกับ `PRESSURE_WATCH_KPA`/`PRESSURE_ALERT_KPA` ข้างต้น (ตกลงกันไว้ ไม่ใช่ตรวจสอบแล้ว).** ค่าทั้งสอง (0.15g, 800ms) เป็นค่าประมาณเบื้องต้น (best-guess) เลือกจากการประมาณช่องว่างระหว่างสัญญาณรบกวนของเซนเซอร์ขณะยืนนิ่งกับความเร่งทั่วไปขณะเดิน — **ยังไม่มีข้อมูลจริงจาก IMU ที่ติดตั้งบนเท้าจริงมายืนยัน** เพราะยังไม่มี PCB ให้ทดสอบ (สถานะเดียวกับข้อ 12 ในภาคผนวก backlog ของแอป) ต้องปรับค่าอีกครั้งเมื่อมีข้อมูลการเดินจริงจากฮาร์ดแวร์

**ข้อตกลงเรื่องเกณฑ์แรงกดสองระดับ**

| ระดับ | ค่า | การแสดงผล | แจ้งเตือน |
|---|---|---|---|
| เฝ้าระวัง | 75 kPa | วงกลมสีส้มบน heatmap | ไม่ push notification |
| แจ้งเตือน | 200 kPa | วงกลมสีแดง + ป้าย ALERT | push notification |

> **หมายเหตุทางเทคนิคที่ต้องระบุในเล่ม** — ค่า 200 kPa จากงานวิจัยได้มาจากแผ่นวัดที่มีเซนเซอร์หลายร้อยจุด ขณะที่ระบบนี้มี FSR เพียง 6 จุดต่อข้าง (v1.7) จึงมีโอกาสวัดไม่ตรงตำแหน่งที่แรงกดสูงสุดจริง ทำให้ค่าที่อ่านได้มีแนวโน้มต่ำกว่าความเป็นจริง ตัวชี้วัดเชิงสมมาตรในข้อ 8.2 จึงถูกออกแบบมาเพื่อชดเชยข้อจำกัดเชิงพื้นที่นี้โดยเฉพาะ

**ค่าเกณฑ์ทั้งหมดต้องเก็บในไฟล์ `thresholds.json` ห้าม hardcode ในโค้ด** เพราะจะต้องปรับหลังการทดสอบกับฮาร์ดแวร์จริงอย่างแน่นอน

```json
{
  "version": 1,
  "pressure": { "watchKpa": 75, "alertKpa": 200, "ptiKpaS": 80 },
  "temperature": { "deltaC": 2.2, "consecutiveReadings": 2 },
  "asymmetry": { "peakPct": 15, "ptiPct": 20, "concentrationPct": 40 },
  "model": { "minConfidence": 0.60 },
  "motion": { "walkingAccelG": 0.15, "walkingWindowMs": 800 },
  "battery": { "lowPct": 15 }
}
```

S7 adds keys to the same file (local addendum below):

```json
{
  "pressure":  { "ptiWindowMin": 60, "ptiMinSteps": 20, "peakHoldMs": 2500 },
  "asymmetry": { "peakSteps": 20, "concentrationSteps": 20 },
  "device":    { "lostAfterMin": 5 },
  "alerts":    { "repeatMin": 30, "quietNotifyMin": 2 },
  "steps":     { "contactKpa": 10, "minStanceMs": 250, "maxStanceMs": 2500, "mergeGapMs": 120 }
}
```

> **`battery` added 2026-10-23 (S5), a local addendum to v1.5.** `lowPct` is the `BATTERY_LOW` boundary from the table above (below 15 %), moved into the file so the app does not hardcode it (FLUTTER-PLAN rule 12; `docs/BACKLOG.md` item 30). Additive only: no existing key changed, so the file's `"version"` stays 1. This applies to `shared/thresholds.json`; the frozen web app keeps its own `public/thresholds.json` without this key. Like `motion`, it is an addition outside the original document and has not been sent back to the contract owner.

> **S7 keys and readings, added 2026-10-24, a local addendum to v1.5.** Additive only (the file's `"version"` stays 1); outside the original document and not yet sent back to the contract owner.
> - **Numbers moved into the file** (FLUTTER-PLAN rule 12), each from the table above or §8.5: `pressure.ptiWindowMin` 60 (the PTI "1 ชม." window), `asymmetry.peakSteps` 20 ("≥ 20 ก้าว"), `device.lostAfterMin` 5 ("> 5 นาที"), `alerts.repeatMin` 30 (§8.5).
> - **Local readings of rules the table does not fully define** (user decision 2026-10-24, `docs/BACKLOG.md` items 31 and 37), all on **walking steps**: a step is a stance whose summed kPa goes above `steps.contactKpa` and back, lasting `steps.minStanceMs`–`maxStanceMs`, with the §8.3.2 walking gate on during it. **S9 (BACKLOG 51):** a dip to or below `contactKpa` that lasts less than `steps.mergeGapMs` (120 ms, provisional; from the first sample at or below it to the next sample above it) does not end the stance: the dip is part of it, peak and PTI included. A stance ends at the first sample of a dip that lasts `mergeGapMs` or longer, so each step is known — and the step-based rules see it — **at most `mergeGapMs` after its end** (exactly `mergeGapMs` with no lost samples). The step's start, end, peak and PTI are those at its end, as before; only the time it is reported moves. A lost packet or a new connection while a step waits out `mergeGapMs` drops that step (the stance may have continued in the lost samples), as a stance cut by a loss always was. Chosen from the pre-fix simulator walk (synth.cpp before 2e2a326), whose dip lasted one sample (20 ms), against a swing of about 500 ms; SR checks it against a hand count. `PRESSURE_PTI`: per zone, PTI = ∫kPa dt over each step; it holds while the mean per-step PTI over the steps of the last `ptiWindowMin` is > `ptiKpaS`, once there are ≥ `pressure.ptiMinSteps` (20) steps. `LOAD_CONCENTRATION`: per step, the top zone's peak ÷ the sum of the zone peaks > `concentrationPct`, with the same zone on top for `asymmetry.concentrationSteps` (20) steps in a row. `ASYMMETRY_PEAK`: PAI (§8.2) of the two feet's latest step peaks > `peakPct` for `peakSteps` steps in a row, both feet usable.
> - **Provisional technical values** (like `motion`): `steps.*` (to be checked against a manual step count with the real boards in SR) and `pressure.peakHoldMs` (how long `PRESSURE_WATCH` / `PRESSURE_PEAK` keep holding after the last sample above their boundary, so a rule that is true at every step does not end and restart between steps).
> - **`TEMP_DELTA` boundary.** The rule stays |ΔT| > `deltaC` (Lavery et al. 2004), compared at the sensors' 0.01 °C resolution. Proposal doc 03 counts a warm-compress event as qualifying when the reference thermometer shows ≥ 2.2 °C. The two differ only at exactly 2.20 °C; the study analysis uses doc 03's definition for qualifying events.

> **S8A keys, readings and the Model A slot, added 2026-10-25, a local addendum to v1.5.** Additive only (the file's `"version"` stays 1); outside the original document and not yet sent back to the contract owner.
> - **New keys:** `"model": { "highConfidence": 0.85 }` (the Gait tab shows 3 confidence segments "สูง" from here, 2 "ปานกลาง" from `minConfidence`; display only) and `"gait": { "ruleSteps": 4, "toeHeelPtiPct": 10, "heelForefootPtiPct": 15, "stanceAsymmetryPct": 15 }`.
> - **`RuleBasedEngine` for gait (§7.5), provisional:** while both feet are usable and each foot's latest walking step (S7's definition above) ended within `steps.maxStanceMs`, on the last `gait.ruleSteps` walking steps of each foot (S7's step definition above), with zone PTI (∫kPa dt per step) summed over those steps of both feet, checked in this order: `toe_walking` when the heel zones' share of the total is below `toeHeelPtiPct`; `heel_walking` when the forefoot zones' share is below `heelForefootPtiPct` (v1.7: heel = site 5, forefoot = sites 0–3; the lateral midfoot counts only in the total; v1.6 also had the lateral heel in the heel and the medial arch in the total); `antalgic` when the PAI formula (§8.2) on the two feet's mean stance durations is above `stanceAsymmetryPct`; otherwise `normal`. The rules never give `rotated_foot` (the FSR cannot see foot rotation). The four values are best guesses tuned on the app's mock walks and the simulator; SR records the rules' class for each instructed gait trial and tunes them before the study starts on 2026-11-12 (`docs/SESSIONS.md`). Rule-based results never add a gait note (§8.3.1 uses Model A results only) and, like every gait result, never change a level (§8.4).
> - **PTI Asymmetry Index (§8.2, Model B feature 7), display only:** the PAI formula on each foot's mean whole-foot PTI per walking step (the sum of the zones' ∫kPa dt) over the walking steps of the last 5 minutes; no value unless both feet are usable. Shown on the Gait tab with `asymmetry.ptiPct` as a reference ("ยังไม่ใช้แจ้งเตือน"); no alert uses it yet.
> - **Model A slot (§7.1–7.2):** the app reads `mobile/assets/models/model_a.tflite` and `normalization.json`. `normalization.json` was `{"version": 2, "channels": [28 names in the order of shared/model_input.json], "mean": [28], "std": [28]}` until S9; **since S9 it is the min/max format of §7.1** (`"method": "baseline-minmax"`) and a z-score file is refused (v1.7: version 3, 24 channels; versions 1 and 2 are refused) (any other keys are ignored); a `"version"` other than `shared/model_input.json`'s, a different channel order, a missing channel or a max not above its min is refused (the reason shows on the BLE debug screen). The model must take `[1, 100, 24]` float32 (v1.7) and give `[1, 5]` and `[1, 32]` float32 outputs (found by shape, so their order does not matter), using TFLite builtin ops only (no Flex / Select TF ops). An optional `check.json` (a window, since S9 its baseline, its preprocessed form and the expected outputs) is run once and shown on the BLE debug screen. A missing or refused model means rules only, with the reason on that screen.

> **`motion` เพิ่มใน v1.5 — ดูข้อ 8.3.2.** สี่บล็อกแรก (`pressure`/`temperature`/`asymmetry`/`model`) มาจากเจ้าของสัญญา; `motion` เป็นการเพิ่มเติมนอกเอกสารต้นฉบับ ยังไม่ส่งกลับให้เจ้าของสัญญา — เหมือนสถานะของสูตร §5.1 ที่แก้ไขในรีโปนี้แต่ยังไม่อัปสตรีม

`{ "version": 1, ... }` ในบล็อกนี้คือเลขเวอร์ชันของ**ไฟล์ `thresholds.json` เอง** (schema ของไฟล์ค่าคงที่รันไทม์) แยกจากเลขเวอร์ชันของเอกสารสัญญาฉบับนี้ (v1.7) — สองเลขนี้ไม่ผูกกัน

### 8.4 การรวมผล (Fusion)

```
statusLevel = max(ระดับจากทุกกฎที่เข้าเงื่อนไข, ระดับจาก Model B)
```

ใช้ค่าสูงสุดเพื่อความปลอดภัยของผู้ป่วย (fail-safe) — ยอมเตือนเกินดีกว่าพลาด

> `gaitClass` (ผลของ Model A) **ไม่เข้าสมการนี้โดยตรง** ใช้เฉพาะเป็นข้อความเสริมตามข้อ 8.3.1 เท่านั้น — สอดคล้องกับหลักการในข้อ 7.2 ที่ว่าความสัมพันธ์ระหว่างรูปแบบการเดินกับความเสี่ยงต้องพิสูจน์ด้วยข้อมูล ไม่ใช่ข้อสมมติที่ฝังไว้ในระบบ

### 8.5 การป้องกันการเตือนซ้ำ


- แจ้งเตือนรหัสเดียวกันได้ไม่เกิน 1 ครั้งต่อ **30 นาที**
- ทุกการแจ้งเตือนต้องมีข้อความคำแนะนำภาษาไทยกำกับเสมอ ไม่แสดงเพียงตัวเลข

---

## 9. Schema ของ Firebase

**หลักการ: ไม่ส่งข้อมูลดิบ 50 Hz ขึ้น cloud** — เก็บใน SQLite และซิงค์เฉพาะข้อมูลสรุปกับเหตุการณ์

```
users/{uid}
  ├─ profile        : { displayName, iwgdfRiskGroup, createdAt }
  ├─ devices/{id}   : { side, lastSeen, firmware, batteryPct }
  ├─ hourly/{yyyyMMddHH}
  │     { steps, walkMinutes, peakKpaL, peakKpaR, ptiL, ptiR,
  │       avgTempForefootL, avgTempForefootR, maxDeltaT,
  │       symmetryScore, dominantGaitClass }
  ├─ alerts/{alertId}
  │     { code, tUnixMs, level, valueSnapshot, adviceTh,
  │       acknowledged, source }
  └─ sessions/{sessionId}
        { startMs, endMs, sampleCount, uploadedAt }
```

**นโยบายการซิงค์**

| ข้อมูล | ความถี่ | เงื่อนไข |
|---|---|---|
| `alerts` | ทันที | เมื่อมีเน็ต ถ้าไม่มีให้ queue ไว้ |
| `hourly` | ทุก 1 ชม. | Wi-Fi หรือ mobile data |
| `devices` | เมื่อสถานะเปลี่ยน | — |
| ข้อมูลดิบ | ไม่ซิงค์ | เก็บใน SQLite เท่านั้น |

---

## 10. รายการส่งมอบระหว่างทีม

| จาก | ถึง | สิ่งที่ส่งมอบ | จำเป็นก่อนเฟส |
|---|---|---|---|
| ฮาร์ดแวร์ | แอป | ยืนยัน packet format + UUID | 2 |
| ฮาร์ดแวร์ | แอป | ไฟล์ calibration JSON | 3 |
| ฮาร์ดแวร์ | แอป | ต้นแบบใช้งานได้ 1 คู่ | 5 |
| แอป | AI | ข้อมูลจริงจาก sensor สำหรับเทรน | 4 |
| ฮาร์ดแวร์ | แอป | ผล bench calibration ซ้าย-ขวา (บันทึกลง NVS) | 5 |
| AI | แอป | `model_a.tflite` + `normalization.json` | 4 |
| AI | แอป | `model_b.tflite` (dual-branch fusion) | 4 |
| AI | แอป | รายงาน accuracy + confusion matrix ของทั้ง 2 โมเดล | 4 |

---

## ภาคผนวก A — รหัสข้อผิดพลาด

| รหัส | ความหมาย |
|---|---|
| 0 | ปกติ |
| 1 | IMU ไม่ตอบสนอง |
| 2 | อ่านค่า NTC ไม่ได้ |
| 3 | ADC อิ่มตัว (สงสัยสายลัดวงจร) |
| 4 | แรงดันแบตเตอรี่ต่ำวิกฤต |
| 5 | หน่วยความจำภายในเต็ม |

## ภาคผนวก B — Checklist ก่อนอนุมัติเอกสาร

- [ ] ทีมฮาร์ดแวร์ยืนยันว่า ESP32 ส่งข้อมูลตาม format นี้ได้จริง
- [ ] ทีมฮาร์ดแวร์ยืนยันรุ่นบอร์ดที่ใช้ (ต้องมี BLE — **ห้ามใช้ ESP32-S2**)
- [ ] ทีม AI ยืนยัน input shape และลำดับ channel
- [x] ตัดสินใจเรื่องเกณฑ์ 75 kPa vs 200 kPa แล้ว → ใช้สองระดับ (ข้อ 8.3)
- [ ] ทีมฮาร์ดแวร์ยืนยันว่าเขียน calibration ลง NVS และเปิดให้อ่านผ่าน BLE ได้
- [ ] วางแผนขั้นตอน bench calibration ซ้าย-ขวาแล้ว (ข้อ 8.2)
- [ ] ทีม AI ยืนยันว่า Model A ส่งออก embedding 32 มิติได้
- [ ] Hardware team confirms the 6 sites (thin-film FSR + NTC each) and channel order of §3.1 (v1.7), with sites 0–5 on mux channels that are not bridged
- [ ] Hardware team confirms the 26-byte temperature v2 packet (§3.2) and a 6-channel calibration JSON (§5.1); see Appendix C
- [ ] ตกลงว่าใครเป็นผู้ดูแลเอกสารนี้เมื่อมีการเปลี่ยนแปลง

## Appendix C — v1.7 for the hardware team

What changes in the firmware for the 6 + 6 insole (v1.7, 2026-11-25).
Everything not listed here is unchanged: UUIDs, advertising, the Device
Status packet, Control commands, the calibration formula and the units of
v1.6 addendum 2, little-endian byte order.

1. **Sites.** 6 per foot, the same order on both feet (§3.1):
   0 hallux, 1 MTH1, 2 MTH2–3, 3 MTH5, 4 lateral midfoot, 5 heel centre.
   Indexes 0–5 mean what they meant in v1.5 and v1.6. Each site has one
   round thin-film FSR (a generic FSR 402-style part, user 2026-12-02) and one NTC next to
   it: NTC i sits next to FSR i.
   - **The insoles keep their 8 pressure sensors.** The firmware reads only
     the pads at sites 0–5. The pads at v1.6's sites 6 (medial arch) and
     7 (lateral heel) stay in the insole, unread, and are never sent.
   - **Mux channels.** Each site needs its own mux channel. On the right
     board checked in report 043, pressing the hallux showed on C05 and
     C06 together: choose the 6 channels so that no two sites share a
     bridged pair, and tell us which channel each site uses.
2. **Sensor Stream** (`...b45901`): the same format with N = 6: 24-byte
   samples (fsr uint16 × 6, accel int16 × 3, gyro int16 × 3), 8 + 8 × 24 =
   200-byte packets, which fit MTU 247 (the app needs MTU 203; with 4
   samples per packet, 104 bytes, MTU 107).
3. **Temperature v2** (`...b45902`): `8 + 3 × count` bytes every 30 s,
   with count 6: **26 bytes**. seq uint16, t_ms uint32, count uint8 = 6,
   reserved uint8 = 0, temp int16 × 6 (0.01 °C, -32768 = could not read),
   quality uint8 × 6 (0 normal, 1 poor contact, 2 sensor error). The
   quality bytes start at offset `8 + 2 × count` = 20 (0x14). A site with no NTC
   fitted sends -32768 with quality 2.
4. **Calibration JSON** (`...b45905`): `channels` lists exactly 6 entries,
   indexes 0–5. Send it compact (no spaces or newlines), at most 512 bytes:
   a GATT characteristic value holds at most 512 bytes. The example below
   is 381 bytes compact.

**The app needs 6 sites exactly.** It does not guess around a mismatch:
it refuses, and shows why per foot on Researcher › Diagnostics. It checks
a temperature packet in this order: its length first, then its count,
then the quality bytes.

| What the board sends | What the app does | Diagnostics shows |
|---|---|---|
| Calibration JSON with a channel count other than 6 (for example v1.6's 8) | Refuses the insole ("calibration rejected"); nothing streams | format `N 8 (needs 6)` (for example), reject `calibrationFsrCount` |
| The old 12-byte temperature packet, a packet shorter than its 8-byte header, or a length other than `8 + 3 × count` for its own count byte | Drops it and counts it | reject `tempLength` |
| A temperature packet whose length matches its count, but the count is not 6 (the v1.6 32-byte packet has count 8) | Drops it and counts it | reject `tempCount` |
| A temperature quality byte above 2 | Drops the packet and counts it | reject `invalidQuality` |
| A sensor packet whose length does not match its count at N = 6 (a 232-byte v1.6 packet included) | Drops it and counts it | reject `lengthMismatch` or `truncated` |
| A sensor packet shorter than its 8-byte header, or a status packet shorter than 8 bytes | Drops it and counts it | reject `tooShort` |

On a correct board, Diagnostics shows `format N 6 · temperature v2, 6
sites · rejects 0` for each foot once the first temperature packet has
arrived. If it shows anything else on the real boards, the mismatch is on
the firmware side: compare the board's packets and calibration JSON with
the examples below before anything else (`tools/board_check/compare.py`
prints a board's first packets next to them).

**Examples.** Generated from the app's test vectors in
`shared/test_vectors/` (the files the parser tests run against), not typed
by hand. Offsets on the left are hex.

**Sensor Stream, N = 6, 8 samples, 200 bytes** (`sensor.json` → `normal_8_samples_200_bytes`):

```
0000  d2 04 cd 81 01 00 08 00 94 00 9f 02 aa 04 b5 06
0010  c0 08 cb 0a 37 f1 c5 f0 00 10 4d fc b9 ff 00 00
0020  65 04 70 06 7b 08 86 0a 91 0c 9c 0e 6e f2 8a f1
0030  db 0f 82 fc 72 ff 0d 00 36 08 41 0a 4c 0c 57 0e
0040  62 00 6d 02 a5 f3 4f f2 b6 0f b7 fc 2b ff 1a 00
0050  07 0c 12 0e 1d 00 28 02 33 04 3e 06 dc f4 14 f3
0060  91 0f ec fc e4 fe 27 00 d8 0f e3 01 ee 03 f9 05
0070  04 08 0f 0a 13 f6 d9 f3 6c 0f 21 fd 9d fe 34 00
0080  a9 03 b4 05 bf 07 ca 09 d5 0b e0 0d 4a f7 9e f4
0090  47 0f 56 fd 56 fe 41 00 7a 07 85 09 90 0b 9b 0d
00a0  a6 0f b1 01 81 f8 63 f5 22 0f 8b fd 0f fe 4e 00
00b0  4b 0b 56 0d 61 0f 6c 01 77 03 82 05 b8 f9 28 f6
00c0  fd 0e c0 fd c8 fd 5b 00
```

Header: seq 1234, t0_ms 98765, count 8, flags 0. Sample 0 (bytes 8–31): fsr [148, 671, 1194, 1717, 2240, 2763], accel raw [-3785, -3899, 4096], gyro raw [-947, -71, 0]; sample 1 starts at byte 32 (t_ms 98785).

**Temperature v2, 26 bytes** (`temperature_v2.json` → `quality_mixed`):

```
0000  06 00 20 bf 02 00 06 00 6c 0c 8f 0c 7e 0c 32 0c
0010  a8 0c 21 0c 00 01 02 00 01 00
```

seq 6, t_ms 180000, count 6, reserved 0; °C per site 0–5 [31.8, 32.15, 31.98, 31.22, 32.4, 31.05]; quality per site 0–5 [0, 1, 2, 0, 1, 0] (bytes 0x14–0x19).

A site that could not be read (`temperature_v2.json` → `unreadable_one_site`): site 4 is `00 80` (-32768) → no value (could not read).

```
0000  04 00 c0 d4 01 00 06 00 6c 0c 8f 0c 7e 0c 32 0c
0010  00 80 21 0c 00 00 00 00 00 00
```

**Device Status, 8 bytes, unchanged** (`status.json` → `left_streaming`):

```
0000  57 93 0f 00 01 04 01 00
```

battery 87 % (3987 mV), foot_side 0 (left), firmware 1.4, state 1 (streaming), error_code 0.

**Calibration JSON with 6 channels** (`sensor.json` → `calibrations.varied`; the values are test values, each board has its own). Sent compact, as here, it is 381 bytes:

```json
{"device_id":"INSOLE-R-002","r_pulldown_ohm":10000,"sensor_area_m2":0.000113,"channels":[{"index":0,"a":123000,"b":-1.05,"offset_adc":12},{"index":1,"a":98000,"b":-1.02,"offset_adc":0},{"index":2,"a":141000,"b":-1.1,"offset_adc":40},{"index":3,"a":105000,"b":-0.98,"offset_adc":100},{"index":4,"a":87000,"b":-1.07,"offset_adc":7},{"index":5,"a":160000,"b":-1.12,"offset_adc":250}]}
```

The same, spaced out for reading:

```json
{
  "device_id": "INSOLE-R-002",
  "r_pulldown_ohm": 10000,
  "sensor_area_m2": 0.000113,
  "channels": [
    {"index": 0, "a": 123000, "b": -1.05, "offset_adc": 12},
    {"index": 1, "a": 98000, "b": -1.02, "offset_adc": 0},
    {"index": 2, "a": 141000, "b": -1.1, "offset_adc": 40},
    {"index": 3, "a": 105000, "b": -0.98, "offset_adc": 100},
    {"index": 4, "a": 87000, "b": -1.07, "offset_adc": 7},
    {"index": 5, "a": 160000, "b": -1.12, "offset_adc": 250}
  ]
}
```

**Rejected: the old 12-byte temperature packet** (`temperature_v2.json` → `legacy_v1_12_bytes`, reason `tempLength`):

```
0000  0a 00 e0 93 04 00 6c 0c d1 0b 00 00
```

**Rejected: the v1.6 packet, 32 bytes with count 8** (`temperature_v2.json` → `v16_8_sites_32_bytes`, reason `tempCount`; the parser's reason text: "temperature count 8, needs 6 (the v1.6 8-site packet)"):

```
0000  0e 00 a0 68 06 00 08 00 6c 0c 8f 0c 7e 0c 32 0c
0010  a8 0c 21 0c bc 0c 12 0c 00 00 00 00 00 00 00 00
```


### Acceptance: when an insole is ready for the study (user, 2026-12-05)

This appendix is the acceptance spec for the insoles. The app is frozen at
build 1.0.0+10 (S12 added only the capture pre-check's manual battery
check for boards reporting `battery_pct` 255; no format change) and its thresholds stay as shipped, so the insoles are made
to match the app, not the other way round. **An insole is ready** when
both of these hold for it:

1. `tools/board_check/compare.py` (run as in `tools/board_check/README.md`)
   passes with **no mismatches**: its mismatch table is empty.
2. On the study Note 10, Researcher › Diagnostics shows, for that foot,
   **"N 6 · temperature v2, 6 sites · rejects 0"** (after at least one
   temperature packet, 30 s).

Each foot is accepted on its own. A problem found later in SR is fixed
in the firmware or the hardware, or recorded as a study limitation.

---

## ประวัติการแก้ไข

| เวอร์ชัน | วันที่ | ผู้แก้ไข | รายละเอียด |
|---|---|---|---|
| 1.0 | — | — | ฉบับร่างแรก |
| 1.1 | — | — | เก็บ calibration ใน NVS ของ ESP32 (ข้อ 5.1), แยกโมเดลเป็น 2 ตัวแบบ multi-timescale พร้อม dual-branch fusion (ข้อ 7), เปลี่ยนจาก baseline ส่วนบุคคลมาใช้ตัวชี้วัดเชิงสมมาตร (ข้อ 8.1–8.2), กำหนดเกณฑ์แรงกดสองระดับและย้ายค่าเกณฑ์ไป `thresholds.json` (ข้อ 8.3) |
| 1.2 | — | — | เปลี่ยนคลาสของ Model A จากระดับความเสี่ยง (`minor_asymmetry`/`high_pressure`/`abnormal_gait`/`critical`) เป็นรูปแบบการเดิน (`antalgic`/`toe_walking`/`heel_walking`/`rotated_foot`) เพื่อให้สอดคล้องกับสิ่งที่อาสาสมัครสุขภาพดีจำลองได้จริงในโปรโตคอลการทดสอบ (ข้อ 7.2) — output shape `[1,5]` ไม่เปลี่ยน ระบุชัดเจนว่า `statusLevel` มาจากกฎเกณฑ์ทางคลินิก ไม่ใช่จากผลของโมเดลโดยตรง |
| 1.3 | — | — | ตัดกฎ `GAIT_ABNORMAL` ออกจากเกณฑ์แจ้งเตือน (ข้อ 8.3) เพราะยังอ้างอิง index คลาสแบบ v1.1 ที่ไม่มีความหมายอีกต่อไปหลังเปลี่ยนเป็นรูปแบบการเดิน — แทนที่ด้วยชั้นข้อความเสริมตามรูปแบบการเดิน (ข้อ 8.3.1) ที่ไม่สร้างเกณฑ์แจ้งเตือนใหม่และไม่กระทบ `statusLevel` พร้อมอ้างอิงวรรณกรรมด้านชีวกลศาสตร์ประกอบ ระบุน้ำหนักของหลักฐานที่ไม่เท่ากันในแต่ละท่าเดินอย่างชัดเจน |
| 1.4 | — | — | เพิ่มข้อ 8.0 พื้นหลังทางคลินิกเรื่องกลไกการเกิดแผลกดทับ (LOPS → โครงสร้างเท้าเปลี่ยนรูป → แรงกดสะสม) พร้อมระบุข้อจำกัดสำคัญว่าอาสาสมัครสุขภาพดีในโปรโตคอลยังรับรู้ความรู้สึกและปรับท่าเดินได้ปกติ ต่างจากกลไกจริงในผู้ป่วยที่สูญเสียการรับความรู้สึก |
| 1.5 | — | — | เพิ่มข้อ 8.3.2 อธิบายเกณฑ์ตรวจจับ "ขณะเดิน" (walking gate) ของ `PRESSURE_PEAK` — ค่าเฉลี่ยส่วนเบี่ยงเบนของขนาดเวกเตอร์ความเร่งจาก 1g เทียบกับเกณฑ์ในหน้าต่างเวลาหนึ่ง — และเพิ่มบล็อก `motion` (`walkingAccelG`, `walkingWindowMs`) ในโครงสร้าง `thresholds.json` ของข้อ 8.3 ให้ตรงกับสิ่งที่ implement แล้วจริงใน `AlertStore.ts`/`constants.ts` (`docs/BACKLOG.md` ข้อ 10, `docs/reports/017-*.md`) เป็นการเพิ่มเติมนอกเอกสารต้นฉบับ ยังไม่ส่งกลับให้เจ้าของสัญญา ทั้งสองค่าเป็น PROVISIONAL รอการตรวจสอบกับฮาร์ดแวร์จริง สถานะเดียวกับ `PRESSURE_WATCH_KPA`/`PRESSURE_ALERT_KPA` — ยืนยันแล้วว่าฟิลด์ `pressure.ptiKpaS`/`asymmetry.ptiPct`/`asymmetry.concentrationPct` ที่มีอยู่แล้วในบล็อก JSON ตรงกับค่าที่ใช้จริงในโค้ด ไม่มีการเปลี่ยนค่าทั้งสามนี้ |
| 1.5 addendum | 2026-10-23 | — | Added the `battery` block (`lowPct`: 15, the `BATTERY_LOW` boundary from §8.3) to the `thresholds.json` structure in §8.3. Additive: the file's `"version"` stays 1. Addition outside the original document, not yet sent back to the contract owner. |
| 1.5 addendum | 2026-10-24 | — | S7: added `pressure.ptiWindowMin`/`ptiMinSteps`/`peakHoldMs`, `asymmetry.peakSteps`/`concentrationSteps`, `device.lostAfterMin`, `alerts.repeatMin` and the `steps` block to `thresholds.json` (§8.3), and recorded the app's per-step readings of `PRESSURE_PTI`, `LOAD_CONCENTRATION` and `ASYMMETRY_PEAK` and the `TEMP_DELTA` / doc 03 boundary note. Additive: the file's `"version"` stays 1. Not yet sent back to the contract owner. |
| 1.5 addendum | 2026-10-25 | — | S8A: added `model.highConfidence` and the `gait` block (provisional rule-based gait classes) to `thresholds.json` (§8.3), defined the PTI Asymmetry Index as the app displays it, and recorded the Model A slot's file formats (`normalization.json`, builtin ops only, optional `check.json`). Additive: the file's `"version"` stays 1. Not yet sent back to the contract owner. |
| 1.6 | 2026-10-29 | S8D (this repo) | 8 FSR + 8 NTC per foot, NTC i next to FSR i (§1, §3.1 sites and mm positions, `shared/sensor_layout.json`); sensor sample 28 bytes, packet 232 bytes at N = 8 (§2.2, §3.1); temperature packet v2, 32 bytes, 8 sites, the 12-byte packet rejected (§3.2); the calibration JSON must list 8 channels (§5.1); per-site ΔT (§6) and `TEMP_DELTA` per site with one alert per warmer foot (§8.3); Model A input `[1, 100, 28]`, `model_input.json` version 2 (§7.1); Model B features to be redefined (§7.3); load concentration over 8 zones, 40 % unchanged and flagged for SR (§8.2); heel = heel centre + lateral heel for the gait rules and notes (§8.3.1, S8A addendum); Appendix C for the hardware team. Defined in this repo; not yet confirmed by the hardware team or the contract owner. |
| 1.6 addendum | 2026-11-01 | S9 (this repo) | Model A preprocessing "ทางเอ" (§7.1): personal quiet-standing baseline (median, all 28 channels) subtracted, then Min-Max with the training subjects' min/max (per LOSO fold), no clipping; replaces the z-score. `shared/model_preprocess.json` version 1, `normalization.json` `method` `"baseline-minmax"` with `min`/`max` (the z-score format is refused), shared test vectors; without both insoles' baselines Model A is not used. §8.1 note: the baseline is a model input step only. `steps.mergeGapMs` (§8 addendum, BACKLOG 51). Not yet sent back to the contract owner. |
| 1.6 addendum | 2026-11-02 | S9-2 (this repo) | §7.1: one baseline function for capture trial 00 (training) and the Researcher recording (app): the first `baselineSeconds` × 50 samples per foot, refused on a reconnect, lost packets, a TARE, a marked-invalid sample, not 8 FSR, the walking gate, a foot not loaded, or too few samples; training uses the newest valid trial-00 attempt that passes; a trial 00 that ends at most `baselineToleranceSamples` short still passes. `shared/test_vectors/baseline/` (with `slow_clock`). Not yet sent back to the contract owner. |
| 1.6 addendum | 2026-11-02 | S10 (this repo) | `alerts.quietNotifyMin` (2): a foot alert notification within this many minutes of the last one that sounded for the same foot is posted silently (app notification behaviour only, no alert rule changes; BACKLOG 76, DESIGN-SPEC §11.9). Additive: the file's `"version"` stays 1. Not yet sent back to the contract owner. |
| 1.6 addendum | 2026-11-09 | SR-1 (this repo) | Appendix C item 4: the calibration JSON is sent compact (no spaces or newlines), at most 512 bytes (the GATT value limit; the Appendix C example is 594 bytes as printed, 478 compact). Found while preparing the first real-board check (report 042). For the hardware team. |
| 1.6 addendum 2 | 2026-11-09 | FW-1 plan (this repo, user decisions) | §3.1 / §5.1: `fsr` and `offset_adc` are the divider voltage in 12-bit counts of 3.3 V (`mV × 4095 / 3300`), not the raw ADC code; the ESP32-C3 tops out at 2.5 V and sets flags bit0 there. §3.3: `battery_pct` 255 with `battery_mv` 0 = no battery (external power). §5.2: one IMU axis frame for both insoles (x toes, y left, z up), mapped per foot in firmware. |
| 1.7 | 2026-11-25 | S11 (this repo, user decision) | 6 sites per foot, the v1.6 indexes 0–5 with their meaning; a pressure sensor (then called Velostat; a thin-film FSR since 2026-12-02) and an NTC at each site, NTC i next to FSR i; the insoles keep 8 pads, sites 6 (medial arch) and 7 (lateral heel) are no longer read and stay only as names for v1.6 data (§1, §3.1, `shared/sensor_layout.json` version 2). Sensor sample 24 bytes, packet 200 bytes at N = 6 (§2.2, §2.3, §3.1); temperature v2 generalized to `8 + 3 × count` bytes, count 6 = 26 bytes, checked length (12-byte v1 hint first), count, then quality (§3.2); the calibration JSON lists exactly 6 channels (§5.1); Model A input `[1, 100, 24]`, `model_input.json` version 3 (§7.1); Model B features over 6 sites (§7.3); load concentration over 6 zones, 40 % as set for 6 sensors (§8.2); heel = heel centre (§8.3.1, S8A addendum). Appendix C rewritten for the hardware team (8 pads stay, 6 read, avoid bridged mux pairs). Defined in this repo; not yet confirmed by the hardware team or the contract owner. |
| 1.7 addendum | 2026-12-05 | S10b (this repo, user decision) | Appendix C becomes the acceptance spec for the insoles: an insole is ready when `tools/board_check/compare.py` reports no mismatches and Diagnostics shows "N 6 · temperature v2, 6 sites · rejects 0" for that foot. The app is frozen at 1.0.0+9; no format or threshold change. |
