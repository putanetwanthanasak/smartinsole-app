# 055 — Home's green card: title only (1.0.1+15)

User request 2026-12-14, after report 054's open point.

- Home's green card shows only "ไม่มีการเตือนเรื่องเท้าตอนนี้". The line
  "ยังไม่พบค่าที่เกินเกณฑ์ที่ตั้งไว้" is gone: the card stays green above the
  75 kPa watch threshold, and above 200 kPa while standing, so the line was
  not always true. The other status cards keep their line.
- Settings' text-size preview uses the same sentence as its sample.
- Model inputs and alerts are identical to 1.0.1+11's, on the synthetic
  session and on the recorded sessions (local). No diff in the model,
  device, rules, capture, storage or config code, nor in any file the
  ML-2 freeze hashes. `flutter analyze` clean, full suite 1217 passed.
- **The app is frozen again for the demo:** no further changes without the
  user's explicit request.

## Build

APK_LINES
