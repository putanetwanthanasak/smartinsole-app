# 053 — Home's green card text (1.0.1+13)

Text-only fix after S14 (report 052), user request 2026-12-14. **Never
installed**: 1.0.1+14 (report 054) replaced it and settles both open points.

- The green card's line "น้ำหนักและความอุ่นของเท้าทั้งสองข้างอยู่ในเกณฑ์ปกติ"
  is now "ยังไม่มีการแจ้งเตือน". The insoles' kPa is not calibrated, so the
  app cannot say the load is normal. No other app code changed.
- Model inputs and alerts are identical to 1.0.1+11's, on the synthetic
  session and on the recorded sessions (local). No diff in the model,
  device, rules, capture, storage or config code, nor in any file the
  ML-2 freeze hashes. `flutter analyze` clean, full suite 1217 passed.

## Open for the user

1. **The line can contradict the Alerts badge.** The green card follows the
   alerts that hold *now* and ignores battery alerts. With a low battery, or
   after a foot alert has ended, it reads "ยังไม่มีการแจ้งเตือน" while the
   Alerts tab still shows an unread count (golden `home_lowBattery_100.png`).
2. **The title "ตอนนี้เท้าปลอดภัย" is unchanged** and still claims more than the
   app checks.

## Build

- `smartinsole-1.0.1+13-release.apk`, release build of commit aa11651, in
  `~/smartinsole-releases/` with `SHA256SUMS`.
- SHA-256 `2a5aa52d86b3d23b8a83ed1a61e1a49b369b8d4b6d64906614d6cc4983d89eee`.
- Model, normalization and thresholds files and the signing certificate
  are the same as +12's.
