# 046 — S10b: final app fixes before the study build, release 1.0.0+9 (frozen)

**Status: done. Ready to merge.** The Note 10 checkpoint ran on
2026-12-05 (§6); its unchecked items moved to the SR checklist. **The app
is frozen at 1.0.0+9** (user, final decision 2026-12-05, §8): SHA-256
`07edaed3218345d752c07ecf2a7b190cc834148dfb6640d3c98baf2168b99bad`, built from commit 0e68400, installed on the study Note 10.
(2026-12-03 to 05, branch `work/s10b-study-fixes`, from main after PR #42.)
Plan approved 2026-12-02 with every recommended default. The expert text
is not in any build (thesis future work). No firmware was flashed;
`firmware/insole` comments only (item 8).

## 1. What changed

| Commit | Item | Change |
|---|---|---|
| 65eee82 | A3 | Pressure dots 7 / 10 / 12, no data and not recorded 9, trigger ring + 5, **painted before (beneath) every dot** (decision 36). Top-3 row dots stay 0.8 × the level radius (11.2 / 16 / 19.2 px). |
| 2de69da | A4 | BACKLOG 82 / 85: Safe banner ("ทั้งสองข้าง", "น้ำหนัก", "เกินไป") and the finding title ("แพทย์ดู") through `keepTogether`; `thaiWords` gains both phrases; the line-break guard runs every app text size × phone font 1.0 / 1.3 with a control proving the +7 text did split. |
| b0ed571 | A1, A2 | BACKLOG 86: a finding without photos says "ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน" (draft) in the Alerts list and on Something found, and the "ดูรูปที่บันทึกไว้" button shows only when the check has photos. BACKLOG 87: `measuredVsThreshold` (§3). *This commit alone does not compile (it uses `batteryText` from the next one); noted in its message.* |
| a7d1d3c | B5 | Battery 255 → "USB" everywhere a battery is shown; the capture pre-check refuses an `SI-` start on a USB board (TEST- allowed); sidecar per foot gains `address`, `externalPowerStart`, `externalPowerEnd`; capture fixture regenerated (additive keys). |
| 68c6dc1 | B6 | Board binding (BACKLOG 80, option C, §4). |
| a2ad0f0 | C8 | "Velostat" → thin-film FSR (generic FSR 402-style) in the living docs, `sensor_layout.json` + `foot_layout.dart`, `firmware/insole` comments and `cal_trial.py`. Reports 043–045 unchanged. `pio run -e buildcheck` SUCCESS, native tests 28/28; nothing flashed. |
| cf44970 | — | Goldens regenerated and reviewed (69 changed: dots, banner, finding, USB text); the Bound boards card moved after "ข้อมูลอุปกรณ์" (it pushed the baseline row out of a golden's lazy list); the Connection disconnect test now expects the binding to stay. |
| bdf0bda | docs | DESIGN-SPEC §1, §7.1 (measured vs threshold), §10.2 (boards card, re-pair sheet, battery 255), §11.4, Appendix A, decision 36; STUDY-CAPTURE (binding, re-pair, SI- pre-check, sidecar keys); `mobile/CLAUDE.md`; BACKLOG 80, 82, 83, 85–87 updated, new 88–90; `pubspec` 1.0.0+8. |
| 2a9e469 | — | Screenshots (this folder); `mobile/CLAUDE.md` disconnect line. |
| 846a98a | review 1, 3 | Re-pair sheet: a board shows as found only after the old binding is cleared and a fresh search bound one; Bluetooth off keeps the binding and says so; DESIGN-SPEC §10.2; STUDY-CAPTURE battery Unrestricted and the between-participants clear. |
| 6e5cde6 | checkpoint | §6 results (first pass); STUDY-CAPTURE step 0 greeting "อาสาสมัคร"; BACKLOG 91. |
| 0e68400 | BACKLOG 91 | `BleHub` restarts the scan every 25 min while it is needed (Android downgrades a 30-min scan to opportunistic); `FakeBleCentral.downgradeAfter`; 2 tests; `pubspec` **1.0.0+9**; SESSIONS (+9 scan fix; battery 255 and the long-wait reconnect to SR). |
| (this commit) | freeze | App frozen at +9: SESSIONS (no +10 row, SR freeze rule, SR items 18–20), PROGRESS, `mobile/CLAUDE.md`, STUDY-CAPTURE; DATA-CONTRACT v1.7 Appendix C "Acceptance"; BACKLOG 43 note, 91 resolved; this report. |

## 2. Verification

| Check | Result |
|---|---|
| `flutter analyze` | no issues |
| `flutter test` (goldens included) | 1161 passed after the re-pair fix; **1163 passed** at 0e68400 (the two BACKLOG 91 tests; the refresh test fails without the fix, `LinkSearching`) |
| `load_capture.py --selftest` | PASS |
| Goldens reviewed | `my_feet_watch_100` (dots separated, ring under neighbours), `alert_detail_pressure_peak_100`, `foot_check_something_found` (no-photo step, no photo button) |
| Emulator (Pixel, `MOCK=safe`, Dart MCP) | [My feet Safe banner](046-study-fixes/emu-my-feet-safe.png) one line each, unbroken words; [PEAK detail map](046-study-fixes/emu-alert-peak-map.png): the ring around the high MTH1 dot is drawn under the low MTH2–3 dot; [Researcher boards card](046-study-fixes/emu-researcher-boards.png) (locked with the mock, "ข้อมูลจำลอง"). No runtime errors. |
| Release APK, **frozen study build** | **1.0.0+9**, 93 835 225 bytes, SHA-256 `07edaed3218345d752c07ecf2a7b190cc834148dfb6640d3c98baf2168b99bad`, built from 0e68400; `check_release_resources.sh`: both notification icons present. Installed 2026-12-05 07:27 with `adb install -r`: versionCode 9, `firstInstallTime` 2026-10-18 19:20:47 unchanged, the app's 49 external files byte-identical before and after. |
| Release APK (superseded) | 1.0.0+8, 93 835 225 bytes, SHA-256 `a4951c5be24d2ccfa77988e0cb6a1722511bd385f280541a131d085fbe7ebf8c`; `check_release_resources.sh`: both notification icons present. Built from 846a98a (the re-pair fix); later commits are docs only. An earlier +8 (`0f46d8b9…57f9`, before the fix) was never installed anywhere. (The build needed `JAVA_HOME=/snap/android-studio/current/jbr`; no JDK is on the PATH.) |
| `pio run` (firmware/insole, comments only) | buildcheck SUCCESS, native 28/28; the left/right envs stop at the pin-map `#error` guard by design |
| Spec review | §7 |
| Note 10 checkpoint | §6: run 2026-12-05; open items moved to SR |

### Dots: before and after (item 3)

| Before (+7, Note 10) | After (+8, emulator) |
|---|---|
| ![before](046-study-fixes/note10-before-alert-map.png) | ![after](046-study-fixes/emu-alert-peak-map.png) |

Before: 8 / 11 / 14 with the ring painted last, so a high MTH1 ring cut
across the low MTH2–3 dot and high neighbours touched. After: 7 / 10 / 12,
ring + 5 beneath; the neighbour sits on top of the ring. The before
screenshots are bench test data (no volunteer data exists yet). The Note
10 "after" pictures are checkpoint item 6.

## 3. Measured vs threshold (item 2, BACKLOG 87)

Every rule fires strictly above its threshold, so a value displayed at or
below the threshold is a rounding artefact. `measuredVsThreshold(value,
threshold, {decimals})` in `alert_view.dart` starts at the row's usual
precision and adds a decimal (up to 2) until the shown value is above the
shown threshold; beyond that it shows "มากกว่า {threshold}" (draft).
Applied to PEAK, WATCH, PTI, LOAD_CONCENTRATION and the ΔT row (|ΔT|, one
decimal to start). Tests at the boundaries (`alert_view_test.dart`): 81.4 vs 80 → "81"
(no collision, unchanged); 80.4 → "80.4"; 80.04 → "80.04"; 80.6 → "81";
200.3 vs 200 → "200.3"; 60.2 % vs 60 → "60.2"; ΔT 2.21 vs 2.2 → "2.21";
80.0004 → "มากกว่า 80"; plus a sweep over every threshold and step that
checks the shown value is always above the shown one (or "มากกว่า"). Other codes: DEVICE_LOST rounds
minutes up, BATTERY_LOW and ASYMMETRY_PEAK show no threshold row.

## 4. Board binding (item 6, BACKLOG 80)

Option C as approved: each foot binds one board at pairing (BLE address +
calibration `device_id`).

- A bound foot connects only its address; any other board of that side is
  never tried. A board at the bound address with a different calibration
  id is refused before START (`ProblemKind.otherBoard`, shown on
  Diagnostics), the same place rule 8 refuses a wrong side.
- 5a: the patient's "ยกเลิกการเชื่อมต่อ" stops the link and pauses the
  reconnect at app start; the binding stays. Connecting again from
  Connection unpauses.
- 5b: a calibration id ending `-TEST` is refused by the pre-check for
  `SI-` codes; `TEST-` codes accept it.
- 5c: the Note 10's existing address-only binding records its calibration
  id at the next stream (logged "found this foot's insole … (calibration
  …)").
- Researcher › "แผ่นรองเท้าที่จับคู่ไว้": id · address · state per foot,
  and "จับคู่เท้า…ใหม่" (sheet: switch the other boards of that foot off,
  search, show the found id, "ใช่ ใช้แผ่นนี้" / "ไม่ใช่แผ่นนี้" which skips
  that board and searches again). Locked during a capture and with the
  mock. **The S11-2 case** (left bound to the old unpowered board): open
  the card, "จับคู่เท้าซ้ายใหม่", the study board is the only powered left
  board, confirm its id: one step.
- Every sidecar already carried both calibration ids
  (`calibration.deviceId`); it now also records each board's `address`.

Tests: `foot_finder_test.dart` group "board binding" (5 tests: pairing
remembers address and id, a bound foot never tries another board, the
bound address with another id is refused before START, an address-only
binding records its id, re-pair replaces the old unpowered board), the
rewritten disconnect test (pauses, keeps the binding), the Connection
disconnect widget test, and capture pre-check tests for USB and `-TEST`.

## 5. Report-only items

### B7. BACKLOG 83: three reminders at once — Android deep doze, not the app

Read-only adb on the Note 10 (Android 12), 2026-12-02 evening; raw output
kept outside the repo.

- The app schedules one-shot daily alarms (`inexactAllowWhileIdle`,
  window + 1 h) correctly: 3–6 Dec at 16:22 were queued.
- 2 Dec: the screen was off 15:10–23:18. At 16:18:14 the app's standby
  bucket went to RARE (`reason=p`, adaptive battery's prediction); at
  16:18:15 the phone entered deep idle; the next maintenance window was
  22:18:15 (`max_idle_to` 6 h). The 16:22 reminder was posted at 22:20:57
  with the app not opened (last opened 23:18). Android held the alarm to
  the maintenance window.
- The app is not on the deviceidle whitelist; its app-ops allow alarms.
- 1 Dec's "all at 23:32:57" coincided with the process starting after a
  force-stop, which re-posts missed reminders together.

**Not an app bug, so no code change.** Options (decision needed, §8):
(a) accept, a reminder can be hours late on an idle phone; (b) ask
volunteers to set the app's battery to "Unrestricted" (Settings › Apps ›
SmartInsole › Battery), which takes it off adaptive battery's buckets
(deep doze still applies, but allow-while-idle alarms get through more
often); (c) exact alarms (`SCHEDULE_EXACT_ALARM`), not requested, per your
instruction.

### C9. FSR range check (datasheet estimate, no code)

The part is generic, so this uses the Interlink FSR 400-series typical
force–resistance curve (≈ 30 kΩ at 0.2 N, 6 kΩ at 1 N, 1 kΩ at 10 N,
250 Ω at 100 N; log-log interpolation). Circuit: FSR from 3.3 V, pull-down
to ground, ADC across the pull-down; option B counts = mV × 4095 / 3300;
the C3 reads to 2.5 V and flags saturation from 2.45 V. Pressure is
force over the active area. **The bench test (BACKLOG 89) is the real
answer; these numbers can be off by a factor of 2 (part-to-part ±25 %,
plus the puck/area assumption).**

FSR 402-style, active Ø 12.7 mm (127 mm²):

| kPa | N | R_fsr | 1 kΩ: V / counts | 3.3 kΩ | 10 kΩ |
|---|---|---|---|---|---|
| 10 | 1.3 | 5.0 kΩ | 0.55 V / 683 | 1.31 V / 1630 | 2.20 V / 2732 |
| 75 | 9.5 | 1.04 kΩ | 1.62 V / 2007 | 2.51 V / sat | 2.99 V / sat |
| 200 | 25.3 | 571 Ω | 2.10 V / 2606 | sat | sat |
| 400 | 50.7 | 376 Ω | 2.40 V / 2975 | sat | sat |

FSR 400-style, active Ø ≈ 5 mm (20 mm²):

| kPa | N | R_fsr | 1 kΩ | 3.3 kΩ | 10 kΩ |
|---|---|---|---|---|---|
| 10 | 0.2 | 29.6 kΩ | 0.11 V / 134 | 0.33 V / 411 | 0.83 V / 1034 |
| 75 | 1.5 | 4.3 kΩ | 0.62 V / 768 | 1.43 V / 1771 | 2.30 V / 2857 |
| 200 | 4.1 | 2.0 kΩ | 1.09 V / 1356 | 2.05 V / 2541 | sat |
| 400 | 8.1 | 1.2 kΩ | 1.52 V / 1881 | 2.43 V / 3018 | sat |

Where it saturates (FSR 402, Ø 12.7 mm):

- **ADC limit (2.45 V):** 1 kΩ at ≈ 58 N ≈ 460 kPa; 3.3 kΩ at ≈ 8 N ≈
  66 kPa; 10 kΩ at ≈ 2 N ≈ 16 kPa.
- **FSR force limit:** the datasheet's range ends near 20 N ≈ 158 kPa;
  above it the curve flattens and repeatability and drift get worse.

**Is 200 kPa reachable?** With 1 kΩ, yes on the ADC (≈ 2.1 V, 2,600
counts, ≈ 1.8 counts per kPa between 200 and 400), but 200 kPa is ≈ 25 N,
past the 402's ~20 N range: the reading exists but sits on the flattened,
least repeatable part of the curve. With 3.3 kΩ or 10 kΩ the ADC
saturates below `watchKpa` 75 and `alertKpa` 200 — neither can be used
with the 402. **Keep 1 kΩ for a 402-size sensor.**

**Smaller FSR (FSR 400):** the same pressure is ~6× less force, so 200 kPa
is ≈ 4 N, well inside the range. With 3.3 kΩ it covers 10–400 kPa
without saturating (just under 2.45 V at 400), with most of the span in
the useful range; with 1 kΩ the low end (10 kPa ≈ 0.2 N) is at the turn-on
threshold. Trade-off: a 5 mm spot under a metatarsal head is very
placement-sensitive and can miss the peak. A design question for the
hardware team, not an app change.

**Does §5.1's F = a·R^b fit an FSR 402?** Roughly. A least-squares fit to
the typical curve over 1–60 N gives a ≈ 1.9 × 10⁵, b ≈ −1.41, within
±13 %. The curve is not a single power law: the local slope is −1.29 over
1–10 N and −1.66 over 10–60 N, so one (a, b) pair is about ±13 % across
the range — inside the part's own ±25 % spread. The contract's example
(a = 1.23 × 10⁵, b = −1.05) is far flatter than a 402 curve and is only an
example; each board's real a, b come from calibration (report 043 §8). If
the bench test shows the 10 kPa and 200 kPa ends disagree by more than
~15 %, a two-segment fit is the fix (a contract change, not this session).

### C10. Delete from phone and what stays

Confirmed: "Delete from phone" deletes the session folder **and** that
capture's alerts (`alerts.deleteForCapture(stamp)`; test "Delete from phone
removes the session and its alerts only" in `capture_alerts_test.dart`).
Report 029's gap is closed. Capture-stamped alerts are the ones raised
while that session's screen was open.

What stays on the phone after export + delete (BACKLOG 90):

| Data | Where | Kept until |
|---|---|---|
| Staged export copy | `<ext>/export/<sessionId>` | removed by `export_capture.py` unless the researcher answers "n" |
| Alerts raised outside the session screen | database | 30-day retention, or "Clear app database" |
| Temperature readings, daily summaries | database | 30 days, or the clear |
| Foot checks and photos | database + app files | 30 days, "ลบรูปถ่ายเท้าทั้งหมด", or the clear |
| Quiet-standing baselines (per insole id) | database | replaced, or the clear |
| Settings: name, text size, reminder, bound boards, paused flag | shared preferences | changed by hand |
| BLE log | memory | app restart |

"Clear app database (test data)" removes everything in the database rows
above except capture-stamped alerts; it never touches capture folders or
the export folder. Whether the study procedure runs it between
participants is a decision (§8).

### C11. Model A timing

From `GaitEstimator` and `shared/model_input.json`:

- **When:** only while both feet are usable, walking is detected, both
  quiet-standing baselines exist, and the window has no gap.
- **How often:** every stride of 50 samples = 1 s of **sample time**
  (from sample timestamps, not a timer).
- **Window and overlap:** 100 samples = 2 s at 50 Hz; stride 1 s, so 50 %
  overlap.
- **Smoothing:** none. The app shows the latest result only. A result for
  an older stride that arrives late is dropped; if the model is still busy
  when a stride ends, that stride is skipped.
- A result counts as fresh for window + stride (3 s). Below
  `model.minConfidence` (0.60, `thresholds.json`) the rule-based result is
  shown instead, and the gait note uses only a fresh model result ≥ 0.60.

## 6. Note 10 checkpoint (run 2026-12-05; open items moved to SR)

Before installing: plug in the Note 10, unlock, allow USB debugging. I
record Diagnostics › Storage counts and `firstInstallTime`, then install
with `adb install -r` (keeps all data) **only after your OK**, and check
both are unchanged afterwards.

**Install record (2026-12-05 02:50, done by me, read-only checks):**
`adb install -r` of `a4951c5b…bf8c`: Success. versionCode 7 → 8,
`firstInstallTime` 2026-10-18 19:20:47 unchanged. App external files:
49 before and after, same content hash. Diagnostics › Storage before and
after: alerts 57 · capture-tagged 9 · temperature rows L 403 / R 196.
Researcher › boards card after the install: both feet bound by address
only ("รหัสแผ่นยังไม่ทราบ", "ไม่ได้เชื่อมต่อ"; boards off), as expected
before their next stream (5c). Screenshots with board addresses are kept
out of the repo.

1. **Install +8:** Settings shows "1.0.0+8"; Storage counts and
   `firstInstallTime` unchanged.
2. **Binding (5c):** both feet reconnect on their own; Researcher ›
   "แผ่นรองเท้าที่จับคู่ไว้" shows each foot's calibration id and address.
   If the left shows the old board's id or "ไม่ได้เชื่อมต่อ", that is the
   S11-2 case: switch every other left board off, "จับคู่เท้าซ้ายใหม่" →
   "จับคู่ใหม่", check the id, "ใช่ ใช้แผ่นนี้".
   Then, with the phone's Bluetooth off, "จับคู่เท้าซ้ายใหม่" →
   "จับคู่ใหม่" shows "บลูทูธยังไม่พร้อม" (no spinner) and the card still
   shows the same id; Bluetooth back on.
3. **Other board refused:** with the bound left board off and another left
   board on, the app does not connect to it (Diagnostics log).
4. **Disconnect keeps the binding:** Connection › "ยกเลิกการเชื่อมต่อ"
   (left), close and reopen the app: the left is not reconnected and the
   boards card still shows its id; "เชื่อมต่อเท้าซ้าย" brings the same
   board back.
5. **USB:** with a board on USB power (no battery), Home and Connection
   show "USB", not "255%". Research capture: with a `TEST-` code the
   pre-check passes; type an `SI-` code and the pre-check shows "no
   battery (USB power) …". Go back without starting.
6. **Dots:** an alert detail and My feet › Pressure: dots 7 / 10 / 12
   readable, the ring under its neighbours, no-data dots and the top-3 row
   dots readable (please send a screenshot of each for this report).
7. **Line breaks:** My feet Safe banner and a finding title at "ใหญ่มาก"
   with the phone's font at its largest: no word split, no lone "ดู".
8. **No-photo finding:** a foot check "ตอบคำถามอย่างเดียว" with one "มี":
   step 4 reads "ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน", no "ดูรูปที่บันทึกไว้"
   button; the Alerts list's "ควรทำ" is the same.
9. **Battery setting (yours, STUDY-CAPTURE step 0):** Settings › Apps ›
   SmartInsole › Battery › Unrestricted.
10. **(optional, BACKLOG 83)** leave the app closed today; note when the
   16:22 reminder arrives.

### Results (2026-12-05 06:48–07:06, run by me over adb at the user's request)

Boards: the bound right simulator (SIM-R-001) on the laptop's USB, and a
left simulator (SIM-L-001) on battery that was **not** the left board
bound before (the S11-2 case). The previously bound left board was off.
Screenshots are kept outside the repo; board addresses are not quoted.

| # | Result | Evidence |
|---|---|---|
| 1 | **PASS** | Settings › เวอร์ชัน "1.0.0+8 · รุ่นทดสอบงานวิจัย"; versionCode 8, `firstInstallTime` 2026-10-18 19:20:47 unchanged; Storage counts as in the install record. |
| 2 | **Re-pair PASS; auto-reconnect FAIL (new bug, below)** | Bluetooth off (`svc bluetooth disable`) → "จับคู่เท้าซ้ายใหม่" → "จับคู่ใหม่": "บลูทูธยังไม่พร้อม", no spinner, card unchanged. Bluetooth on → "ลองอีกครั้ง": "กำลังค้นหาแผ่นรองเท้าเท้าซ้าย…" first, then "จับคู่แผ่นรองเท้าเท้าซ้ายแล้ว", รหัสแผ่น SIM-L-001, กำลังรับข้อมูล; "ใช่ ใช้แผ่นนี้". Right: "bound board id recorded: SIM-R-001" on its first stream (5c). But neither foot reconnected on its own: see "Stuck reconnect scan". |
| 3 | **PASS** | Bound left off, SIM-L-001 on: log "found <other> (advertised name "SMARTINSOLE-L")" at 06:53:23 and no left connect in the next 3+ min. |
| 4 | **PASS** | "ยกเลิกการเชื่อมต่อ" (left) → app closed with Back and launched again: Home "เท้าซ้าย ไม่ได้เชื่อมต่อ" after 30 s, card "SIM-L-001 · … · ไม่ได้เชื่อมต่อ · ผู้ใช้ยกเลิกการเชื่อมต่อ"; "เชื่อมต่อเท้าซ้าย" → "เชื่อมต่อแล้ว · แบต 99%". |
| 5 | **Not testable with the simulators** | The simulator firmware always reports a real percentage (`synth::battery`, 100 → 50 %), never 255, so "USB" and the SI- refusal cannot be shown on the phone. Covered by widget and pre-check tests only. Needs a real board on USB power with no battery. |
| 6 | **PASS** | Same PRESSURE alert as the before shot (ring "โคนนิ้วก้อยซ้าย"): dots 7 / 10 / 12, ring under the low neighbour, which now sits clear of the high dot; no-data dots readable. My feet › Pressure (left live, right no data): dots, dashed no-data dots and the top-3 row dot readable at font 1.3. Comparison image sent to the user. |
| 7 | **Finding PASS; Safe banner waiting** | At "ใหญ่มาก" × phone 1.3: list and detail title "พบสิ่งที่ควรให้ / แพทย์ดู", no lone "ดู", no word split. The Safe banner needs both feet streaming; the right board was off (below). Text size set back to "ปกติ". Minor: the list's "ควรทำ … ภายใน 1–2 / วัน" leaves "วัน" alone on the last line (not a word split). |
| 8 | **PASS** | "ไม่ถ่ายรูป ตอบคำถามอย่างเดียว", redness "มี / ไม่แน่ใจ", others "ไม่มี": step 4 "ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน", no "ดูรูปที่บันทึกไว้"; Alerts list "ควรทำ: ไปพบแพทย์หรือพยาบาลภายใน 1–2 วัน". (One test FOOT_CHECK_FINDING at 07:03 is now on the phone; the between-participants clear removes it.) |
| 9 | **PASS** (07:42) | `dumpsys deviceidle whitelist` lists `user,th.ac.kmutt.smartinsole` after the user set Unrestricted (it did not at 06:51 and 06:53). |
| 10 | **Moved to SR** (item 20) | Needs the app closed for a whole day; it was opened on 2026-12-05. |

**Stuck reconnect scan (new, blocks the study start).** At app start
(02:51) both boards were off; the app started its reconnect scan and kept
that one scan running. At 06:48 the bound right board was on and
advertising (seen by the laptop), yet the app's scan had returned **0
results in 14 332 s** (`dumpsys bluetooth_manager`: "Forced Filter(1) 0/0
results"). Android downgrades an app's scan that runs longer than 30 min
to opportunistic, so the board is never seen. Going to the background and
back did not restart it; turning the phone's Bluetooth off and on did
(right streaming 06:50:39, "auto-reconnect #1 → streaming after 14377.1
s"). Study impact: if the app is opened before the insoles are switched
on and they come on more than 30 min later, they never reconnect on their
own. Fixed in build 1.0.0+9 (BACKLOG 91, commit 0e68400; next section).

### After installing 1.0.0+9 (2026-12-05 07:27–07:47)

- **Item 2, reconnect on its own: PASS at app start.** After the install
  the left (SIM-L-001) reconnected at app start; the right (SIM-R-001),
  whose board had stopped advertising after its USB trouble, connected
  2 s after its reset at 07:27:56, with no tap.
- **Item 2, the 30-min case: not shown on the phone; moved to SR item
  18.** The right board was held in reset over USB from 07:30:21 (EN low
  via RTS) with the app in the background and the phone locked, to be
  released at 08:10:21, 40 min after the app's scan began. The user
  stopped the test at 07:46 (app freeze decision); the board was released
  at 07:46:40 and a central connected within 2 s, but the scan was then
  only about 16 min old, so this does not show the 25-min refresh. Battery
  optimisation during the test: normal until about 07:41, then
  Unrestricted (the user set it during the test, not after). The app came
  to the foreground twice while the board was off (07:37:20–07:38:15 and
  07:41:26–07:41:43); going to the foreground does not restart the scan
  (seen at 06:50 on +8). The fake-clock test (0e68400) is the evidence for
  the fix until SR item 18 runs.
- **Item 7, Safe banner: moved to SR item 19.** It needs both feet
  streaming and safe; the test above held the right board off until the
  freeze. The finding title at "ใหญ่มาก" ("พบสิ่งที่ควรให้ / แพทย์ดู")
  was accepted by the user as it is.
- **Item 5 (battery 255): moved to SR item 17** (user): it needs a real
  board on USB power with no battery.
- **Phone settings (STUDY-CAPTURE step 0):** battery Unrestricted
  confirmed at 07:42 (item 9). **Sound was still not on at 07:42**:
  vibrate mode, notification stream muted at volume 0; the user reports
  it set afterwards; SR checklist item 2 checks it with a heard alert.
  Greeting "อาสาสมัคร": set by the user at about 07:41 (not re-read by
  me).

## 7. Spec review

| # | Severity | File:line | Mismatch (summary of the reviewer's text) | Resolution |
|---|---|---|---|---|
| 1 | major | `researcher_sheets.dart:197-227` | `_repair` rebuilds before `repair()` has stopped the link and forgotten the old address, so the sheet can briefly show the **old** board as "found" (and again the rejected one after "ไม่ใช่แผ่นนี้"); confirming then lets the background search bind an unchecked board | **Fixed in 846a98a.** The sheet has its own phases (confirm → clearing → searching / Bluetooth off); it reads the store only after `repair()` has cleared the old binding and started a fresh search, so "found" can only be a board that search bound. Test `repair_sheet_test.dart` (the STOP write delayed 300 ms, as on a phone; fails on the old code with "found shown before the clear"). |
| 2 | major | `researcher_sheets.dart:208-261` | Sheet copy has extra lines/labels vs DESIGN-SPEC §10.2 | Fixed: DESIGN-SPEC §10.2 now lists the built (draft) copy of every sheet state and the card values. |
| 3 | minor | `researcher_sheets.dart:227-251`, `foot_finder.dart:150-155` | Bluetooth not ready: `find()` returns without a state, the sheet spins forever, binding already cleared | **Fixed in 846a98a.** `repair()` checks Bluetooth first and returns false without clearing anything; the sheet shows "บลูทูธยังไม่พร้อม" with "ลองอีกครั้ง", no spinner. Tests: `repair_sheet_test.dart` (fails on the old code) and `foot_finder_test.dart` "re-pair with Bluetooth off keeps the binding". |

Spec gaps the reviewer listed: now in §10.2: a board is bound when found (closing keeps it), cancelling a search leaves the foot unbound, "ลองอีกครั้ง" keeps the skipped boards (fixed: it used to forget them), the card values. Still open, noted only: Connection shows `otherBoard` as the generic not-found card; a board is bound before "ใช่ ใช้แผ่นนี้"; "ลองอีกครั้ง" after "ไม่ใช่แผ่นนี้" forgets the exclusion; card values "รหัสแผ่นยังไม่ทราบ" / "ข้อมูลจำลอง" not in the spec; cancelling a re-pair leaves the foot unbound; the "จุดที่เกินเกณฑ์" ΔT list still rounds to 1 decimal; resuming an SI- session skips the pre-check (pre-existing).

## 8. Decisions (user, 2026-12-05)

1. **BACKLOG 83:** the study Note 10's SmartInsole battery setting goes
   to **Unrestricted** (volunteers use the study phone). STUDY-CAPTURE
   step 0; set by the research team, not by me.
2. **BACKLOG 90:** "Clear app database (test data)" after each
   participant, **only after** export, `load_capture.py check` PASS,
   backup and Delete from phone (STUDY-CAPTURE, Export step 6). Checked:
   the clear works on the database and the photo folder only
   (`lib/storage/test_data.dart`), so **the board binding, paused flag,
   sound, text size, reminder and greeting name all stay**. It does
   remove the quiet-standing baselines, so each participant records a new
   one. The greeting name stays "อาสาสมัคร" for every participant (user,
   2026-12-05: IRB allows codes only, never a real name; STUDY-CAPTURE
   step 0). No code change.
3. **BACKLOG 88 / 89:** the user confirms 6 FSRs per foot and runs the
   1 kΩ bench test at 75 and 200 kPa when an FSR is wired.
4. **BACKLOG 91:** fixed as build **1.0.0+9** (+8 was already on the
   study phone), scan restarts within Android's limits, with a test that
   simulates the 30-min downgrade.
5. **Item 7:** the large-text finding title "พบสิ่งที่ควรให้ / แพทย์ดู"
   breaks between words: accepted.
6. **App freeze (final):** the app is frozen at **1.0.0+9**. No more
   builds, including the planned +10: the medical expert's text feedback
   goes into the thesis as future work. Any problem found in SR is fixed
   in the firmware or the hardware, or recorded as a study limitation;
   thresholds stay as shipped. Recorded in SESSIONS (SR), PROGRESS,
   `mobile/CLAUDE.md` and STUDY-CAPTURE.
7. **Insole acceptance:** DATA-CONTRACT v1.7 Appendix C is the acceptance
   spec: an insole is ready when `tools/board_check/compare.py` reports no
   mismatches and Diagnostics shows "N 6 · temperature v2, 6 sites ·
   rejects 0" for that foot (new "Acceptance" subsection, history row
   1.7 addendum).
8. **Unchecked phone items to SR:** battery 255 (SR 17), the long-wait
   reconnect (SR 18), the Safe banner at large text (SR 19), the reminder
   timing (SR 20).

## 9. Leftovers and next session

- No next app session: the app is frozen at 1.0.0+9. Next is SR with the
  real boards (SESSIONS §3 SR, checklist items 1–20), the insoles accepted
  against Appendix C "Acceptance".
- A Model A trained after data collection would need a new build; under
  the freeze it is not added to the app unless the user reopens it
  (PROGRESS).
- BACKLOG 84 (group header icon) after the study (no build).
- One test FOOT_CHECK_FINDING (07:03, item 8) and the re-pair are on the
  study phone; the between-participants clear (STUDY-CAPTURE Export step
  6) or the SR pre-study clear removes the finding.

## 10. Build numbers on the study phone

| Build | Session | SHA-256 |
|---|---|---|
| 1.0.0+7 | S11-2 | `3fc6e5673fe18ce52970637df8fecfd5a2ae1d01e8fd1f2f8790b1e2d1bd0081` |
| 1.0.0+8 | S10b | `a4951c5be24d2ccfa77988e0cb6a1722511bd385f280541a131d085fbe7ebf8c` (installed 2026-12-05 02:50, replaced at 07:27) |
| **1.0.0+9** | **S10b, frozen study build** | `07edaed3218345d752c07ecf2a7b190cc834148dfb6640d3c98baf2168b99bad` (commit 0e68400; installed 2026-12-05 07:27) |
