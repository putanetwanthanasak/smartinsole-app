# 052 — S14: pressure map by load share (display only)

Session S14, on PR #47's branch `work/s13-app-mask-baseline`. App
**1.0.1+12**. The user reopened the app freeze for this session only.
Installed on the Note 10+ over +11 on 2026-12-14 with the user's
approval, data kept; the APK read back from the phone has the SHA-256 below.

No study numbers or subject codes here, as in reports 049–051. They are
in `~/smartinsole-data/s14-plan/`.

## 1. Problem

While standing, the map could show every site red ("มาก") while the banner
said "ยังไม่มีจุดใดรับน้ำหนักมากเกินไป". The dots used the kPa levels
(75 / 200), and the insoles' kPa is far above realistic values. The
banner used the alert rules, which judge 200 kPa only while walking. The
user saw this on live insoles before they had the per-site calibration
used in data collection.

## 2. What changed

| Place | Before | Now |
|---|---|---|
| Map dots | kPa level; high = red | the site's share of its foot's load: < 20 %, 20–40 %, > 40 %; one blue ramp |
| Red | every "high" dot | only the ring and pulse of a site with a level-3 pressure alert |
| Words | "น้อย" / "ปานกลาง" / "มาก" | "น้อย" / "ปานกลาง" / "มากกว่าจุดอื่น", headed "สัดส่วนน้ำหนักของเท้าแต่ละข้าง" |
| My feet banner and Home caption, no alert | "แรงกดกระจายดี…" + a second line | "ยังไม่มีการเตือนเรื่องแรงกด" only |
| Home caption, warning | any high dot | only while a pressure alert holds |
| Top 3 | ranked by kPa | ranked by share; an alerting site first, "กำลังเตือน" |
| kPa table | "แรงกดตอนนี้ (kPa)" | "แรงกดตอนนี้ (kPa โดยประมาณ)" + "ยังไม่ได้สอบเทียบ ตัวเลขอาจคลาดเคลื่อนมาก" |
| Saved-alert map | the stored kPa levels | recoloured for display from the stored kPa; nothing stored changes |
| Gait tab, no result | "ยังไม่มีผลตอนนี้" | "ยังไม่มีผลที่ชัดเจน" + "เดินต่อเนื่องสักครู่ ระบบจะแสดงผลเมื่อมั่นใจพอ" |

- **The stops** come from the development recordings, standing and
  walking, checked on the later participants. 40 % is also the
  `LOAD_CONCENTRATION` share. They are display constants in
  `lib/ui/pressure_share.dart`, not in `shared/thresholds.json`: the frozen
  ML-2 config hashes that file.
- **The banner says nothing about walking** (user): a foot whose IMU reads
  all zero always counts as walking, so "only while walking" would be
  untrue for it (BACKLOG 101).
- `PRESSURE_WATCH` (level 2) is still stored but no longer shows as an
  orange dot. It was never listed and still is not.

## 3. Nothing else changed

- `git diff 8066527` is empty for `lib/{ble,device,gait,rules,capture,storage,config}`,
  `assets/` and `shared/`, and for every file in `train_ml2.FROZEN_FILES`.
- `test/regression/display_only_test.dart` runs sessions through the app's
  own pipeline (device manager, baseline, masks, gait estimator, alert
  engine) and hashes every model input tensor and every stored alert.
  The reference was taken on +11's code **before** any change.
  - Synthetic session, in the normal suite: same hashes.
  - All recorded sessions, run locally with `--dart-define=REPLAY_RAW`
    and `REPLAY_REF`: **byte-identical inputs and identical alerts**.
- `flutter analyze` clean; full suite 1217 passed. Goldens changed only on
  Home, My feet, the Gait tab's idle state and pressure alert details; a
  sample at 100 % and 200 % text was looked at.

Not done: new screenshots from the recorded-session replay on the
emulator. That needs the new debug build installed there, and the user
said to stop before any install.

## 4. For the thesis (no app change)

- **One shared cause.** The right foot's load often never falls to 10 kPa
  while walking. That made the old map red, and it keeps the rules from
  ever counting steps. It needs insole calibration, not an app change
  (BACKLOG 102).
- **200 kPa alerts while standing.** With an all-zero IMU the walking gate
  is always open, so the alert can fire in quiet standing. Counts per foot
  are in the local folder (BACKLOG 101).
- A share map compares sites within one foot only. It inherits any
  site-to-site calibration error.

## 5. Build

- `smartinsole-1.0.1+12-release.apk`, release build of commit 94a7a8b.
- SHA-256 `73f935be6290d4ad1bd9b2b641fe78fdb16cf55dcc7076060fe6d0d2dedcb72f`.
- In `~/smartinsole-releases/` with `SHA256SUMS` (read-only, outside the
  repo). +11 stays there unchanged.
- Model, normalization and thresholds files inside the APK are
  byte-identical to +11's; same signing certificate.
- `tool/check_release_resources.sh` passes.
