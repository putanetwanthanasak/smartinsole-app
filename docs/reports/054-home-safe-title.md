# 054 — Home's green card title and line (1.0.1+14)

**Superseded by 1.0.1+15 (report 055)**, which removes the line.

Text only, user wording 2026-12-14. Replaces 1.0.1+13 (report 053), which
was built and never installed.

| | Before (+12) | Now |
|---|---|---|
| Title | "ตอนนี้เท้าปลอดภัย" | "ไม่มีการเตือนเรื่องเท้าตอนนี้" |
| Line | "น้ำหนักและความอุ่นของเท้าทั้งสองข้างอยู่ในเกณฑ์ปกติ" | "ยังไม่พบค่าที่เกินเกณฑ์ที่ตั้งไว้" |

- The title stays true with a low battery or after a foot alert has
  ended, when the Alerts badge still shows an unread count.
- Settings' text-size preview keeps "ตอนนี้เท้าปลอดภัย" as its sample text.
- Model inputs and alerts are identical to 1.0.1+11's, on the synthetic
  session and on the recorded sessions (local). No diff in the model,
  device, rules, capture, storage or config code, nor in any file the
  ML-2 freeze hashes. `flutter analyze` clean, full suite 1217 passed.

**Open:** the line is not always true. The card is green for level 1–2
events, so a site above the 75 kPa watch threshold, which the details
table on My feet lists as "เฝ้าระวัง 75 kPa", or above 200 kPa while
standing, still shows "ยังไม่พบค่าที่เกินเกณฑ์ที่ตั้งไว้".

## Build

- `smartinsole-1.0.1+14-release.apk`, release build of commit 48ec003, in
  `~/smartinsole-releases/` with `SHA256SUMS`.
- SHA-256 `1a93d13974385302faf7737cd1500b6b84401e1836fc48475f161472a5c0a060`.
- Model, normalization and thresholds files and the signing certificate
  are the same as +12's.
- Installed on the Note 10+ over +12 on 2026-12-14 (user approval), data
  kept; the APK read back from the phone has the same SHA-256.
