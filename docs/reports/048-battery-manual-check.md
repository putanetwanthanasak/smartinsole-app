# 048 — S12: battery manual check, build 1.0.0+10

Branch `work/battery-manual-check` (from `main` after PR #43). The user
reopened the 1.0.0+9 freeze once (2026-12-09) for this change only; the
app is re-frozen at 1.0.0+10.

**Why:** the hardware team's insoles (firmware `insole_ble_v17`) report
`battery_pct` 255 / 0 mV because they have no battery measurement, and +9
refuses every `SI-` capture on a 255 board.

## 1. Done

| Area | Change |
|---|---|
| Pre-check | `precheckIssues(..., manualBatteryCheck:)` (`capture_session.dart`): 255 with an `SI-` code is refused with "battery not measured (USB/255): SI- captures need the manual battery check confirmed below; TEST- captures are allowed" until that foot is confirmed. A real 0–100 value keeps ≥ 80 % or refused, with no confirmation path. `TEST-` unchanged. |
| Confirmation | `CaptureHomeScreen`: under each foot that is streaming and reports 255, a checkbox "Left/Right: I charged this insole's battery fully or measured it at ≥ 3.9 V just now." (required for `SI-`, optional and recorded for `TEST-`). It is held only in screen state, keyed to that foot's board (BLE address + calibration id), and records the tick time from `clockProvider`. It is cleared when any session opens (new or resumed) and when the screen closes. A foot's tick is dropped when that foot stops streaming (user decision 1a), and it stops counting when the board changes or stops reporting 255. Each tick belongs to one subject code (1a): a tick made before a valid code is typed is claimed by the first valid code, and any other code clears it. Never remembered between sessions. |
| Row text | `FootLinkRow`: 255 reads "battery not measured (USB/255)" (was "USB power (no battery)") on the pre-check and the capture flow. Home, Connection and the readiness card still show "USB". |
| Files | `CaptureSession.create(batteryManualCheck:)`. `session.json` gets `batteryManualCheck: {L: {batteryManualCheck, batteryManualCheckUnixMs}, R: …}`, and every sidecar foot gets `batteryManualCheck` (true/false, false written explicitly) and `batteryManualCheckUnixMs` (or null). `batteryStartPct`/`batteryEndPct` and `externalPower*` stay as reported. Resume reads it back from `session.json`. Capture schema stays 3 (the change only adds fields). Recording and timing are unchanged. |
| Loader | `load_capture.py`: `manual_battery_checks()`. `check` prints `INFO session: battery checked manually (L)` / `(L/R)`, never a FAIL. A session from before +10 has no field and gets no line. |
| Fixture | New `shared/capture_fixture/schema3_manual_battery/TEST-011_…`: left 255 with the tick, right 85 without it, written by `capture_fixture_test.dart` (same `UPDATE_CAPTURE_FIXTURE=1` run). The existing `schema3/` fixture is regenerated: it only gains the new fields (all false). |
| Build | `pubspec.yaml` 1.0.0+10. |
| Docs | STUDY-CAPTURE: header (+10), step 0 (charge fully or measure ≥ 3.9 V before each participant, and the battery log table: subject code, time, method, left V, right V, checked by; every tick must match a log line), step 2, step 4 (pre-check), "What the checks say" (INFO line), Files table. Also SESSIONS (status row, S12 entry, SR freeze line), PROGRESS, `mobile/CLAUDE.md` (freeze, battery 255), DESIGN-SPEC "Battery 255" line, DATA-CONTRACT Appendix C freeze note, HARDWARE-HANDOFF (Thai; version and the pre-check rule), BACKLOG 95. |

## 2. Checks

| Check | Result |
|---|---|
| `flutter analyze` | pass, no issues |
| `flutter test` | pass, 1176 tests (including goldens) |
| Pre-check unit tests: 255 SI- not confirmed refused, confirmed allowed; TEST- allowed either way; a real 79 % refused even with the flag (SI- and TEST-); 80 % passes | pass (`capture_session_test.dart`, "pre-check") |
| Widget tests: one foot 255 (only that foot's checkbox, Start disabled until ticked, unticking disables again, TEST- needs none); both feet 255 (each needs its own tick; `session.json` has both times; back on the screen both are unticked and a new SI- session is blocked again); opening an older session clears the ticks (fails without the fix); a foot that stops streaming loses its tick, and the box comes back unticked; a tick belongs to one code (claimed by the first valid code; SI-005 → SI-007 clears it; SI-007 → TEST-007 clears it); both of these fail without the 1a change; a real 79 % shows no checkbox | pass (`capture_screens_test.dart`, "manual battery check (S12)") |
| Sidecar / session.json fields written; 255 kept as reported; resume keeps the session's own check; a new session starts with none | pass (`capture_session_test.dart`, "manual battery check (S12)") |
| BATTERY_LOW never fires for 255 | pass (`alert_engine_test.dart`, new test) |
| Home / Connection "USB" for 255 | pass (existing `battery_usb_test.dart`, unchanged) |
| `python3 tools/capture/load_capture.py --selftest` | PASS (new fixture: fields read, INFO line, never a FAIL, L/R form) |
| Goldens | `capture_home`, `capture_home_missing`, `capture_home_foot_ineligible`, `capture_home_precheck_fail` changed only by the longer pre-check help line. New `capture_home_usb_confirm` (both feet 255, left ticked and green, right still blocking). Reviewed: `mobile/test/goldens/screens/capture_home_usb_confirm.png`, `…/capture_home_precheck_fail.png`. |
| Emulator + Dart MCP screenshots | **not done, by user decision 2a:** no mock preset or fake BLE board reports 255. The goldens and widget tests above render the real screen at 390×844, and the Note 10 checkpoint (§4) shows it with a real v17 insole. |
| FLUTTER-PLAN §6 | Rule 2: the tick is not a latched state; it is checked against the board and 255 at each build. Rule 12: no threshold touched (80 % is still `CaptureTimings.minBatteryPct`; 3.9 V is copy only, never compared in code). Rule 1/10: recording path untouched. Other rules not affected. |
| Release | `flutter build apk --release` (needs `JAVA_HOME=/snap/android-studio/current/jbr`) + `tool/check_release_resources.sh`: both runtime resources present. **1.0.0+10, 94 031 833 bytes, SHA-256 `a5f0ea5ebc46baf91d917abd7fa14052f8ea7156eb4193bf98926611d8236175`, built from d47d387.** Two earlier +10 builds were never installed anywhere: `ddb1c269…01c5` (before the spec-review fix) and `97bce2a4…6b27` (75e32ef, before decision 1a). |

**Install record:** `adb install -r` on the study Note 10 (SM-N975F), 2026-12-09 15:48, over 1.0.0+9: Success, `versionCode=10`. The APK was SHA-256 `a5f0ea5e…6175`. No uninstall, no `pm clear`, no force-stop.

## 3. Spec review (`spec-reviewer` on `git diff main...HEAD`)

| # | Severity | File:line | Finding (as returned, shortened) | Resolution |
|---|---|---|---|---|
| 1 | major | `capture_home_screen.dart:143` | `_start()` clears the ticks, but `_resume()` doesn't. Resuming an older session and coming back leaves the tick set, and the next new `SI-` session starts with it and its old time. | **Fixed** in 75e32ef: `_open()` (new and resumed) clears all ticks. The widget test fails without the fix. |
| gap | — | — | A tick survives the same board dropping and reconnecting while the screen is open (hidden while not streaming; Start is blocked meanwhile). | **Fixed** in d47d387 (user decision 1a): the foot's tick is dropped when it stops streaming. |
| gap | — | — | A tick survives a change of the subject code (e.g. TEST- → SI-). | **Fixed** in d47d387 (1a): a tick belongs to one code. |
| gap | — | — | Each sidecar repeats the session's tick even if the board later reports a real level or is swapped mid-session. | Kept: it matches "per session" as written. Each sidecar also carries the reported battery and calibration id, so this can be seen. |

## 4. Note 10 checkpoint — **waiting on user**

Needs the Note 10 on USB (unlocked, USB debugging allowed) and one or two
hardware-team insoles on firmware `insole_ble_v17` (they report 255).
Don't start an `SI-` session (user decision 4).

1. Install over +9: `adb install -r mobile/build/app/outputs/flutter-apk/app-release.apk` (never uninstall). Settings › เกี่ยวกับแอป reads "1.0.0+10". Existing sessions are still listed under Research capture › 3 · On this phone.
2. Home and Connection show "USB" for the v17 insole(s), and no BATTERY_LOW alert appears.
3. Research capture › 1 · Pre-check: the v17 foot reads "battery not measured (USB/255)" with the checkbox under it. Type an `SI-` code (e.g. `SI-999`) and fill the fields, but don't press Start: Start is disabled. Tick the box (both boxes if both feet are v17): Start becomes enabled. Untick: disabled again. Clear the code field.
4. With `TEST-0xx`: Start is enabled without a tick. Tick it, run the calibration trial, then export the session and run `load_capture.py check` on the laptop copy: it prints `INFO session: battery checked manually (L…)`, and the sidecar shows `batteryStartPct: 255`, `batteryManualCheck: true` and a time.
5. Back on Research capture after that session, the boxes are unticked.
6. Record the result here; I'll update the SHA line in STUDY-CAPTURE/`mobile/CLAUDE.md` if needed.

## 5. Leftovers

- The ML-1 branch (`work/ml1-model-a-training`, with `main` merged locally in `ee0f7cf`, not pushed) will need this branch's `main` merged after this PR. Its BACKLOG 92–94 and report 047 are why this report is 048 and the new item is 95.

## 6. Decisions (user, 2026-12-09)

1. **1a:** a foot's tick also clears when that foot stops streaming, and a tick belongs to one subject code. Done in d47d387, with tests, and +10 rebuilt.
2. **2a:** the goldens plus the Note 10 checkpoint stand in for emulator screenshots of the 255 state.

## 7. Next

After the checkpoint passes and the PR is merged, the app is frozen at
1.0.0+10. Then: merge `main` into the ML-1 branch, and SR / study day 1
with the battery log in use.
