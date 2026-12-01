# 045 — S11-2: six sites per foot, UI, docs, release 1.0.0+7, Note 10 checkpoint

**Status: done, waiting for review** (2026-12-02, branch `work/six-sites-ui`).
S11-1 (data path, report 044) is merged as PR #40. **One decision is open:**
the pressure dot sizes (§6).

## 1. What changed

| Commit | Change |
|---|---|
| 09dd944 | Pressure dots back to 8 / 11 / 14 (legend 5 / 7 / 9), no data and not recorded 10, trigger ring + 7 (user decision 2026-11-25). Temperature sites stay at 8 / ring 12 (§5). Retired v1.6 names (`medialArch`, `lateralHeel`) added to both line-break guards: `thai_break_test.dart` checks they are in `thaiWords` and that retired alert titles and details only break between words; `thai_line_break_test.dart` checks a v1.6 `TEMP_DELTA` sites line keeps them whole. |
| 87a5721 | Docs at 6 sites: DESIGN-SPEC (S11 change note, §1, §5 with a retired-names table, §7.3, §8.1, §8.2, §8.4, decisions 33–35, Appendix A), SESSIONS (status rows, hardware team to v1.7, SR first connection and checklist items 1, 5, 8, 9), BACKLOG 64 / 65 resolved by design, 66, 67 and 81 updated, PROGRESS, `mobile/CLAUDE.md` (v1.7 parsing rules, the Appendix C test, retired names in the joiner table). |
| ab5def5 | `pubspec` 1.0.0+7. |
| 620a5fb | Spec-review fixes (§4): top-3 pressure row dots back to the boards' 0.8 × the level radius; DESIGN-SPEC corrections. |
| this commit | BACKLOG 82–84 and S10b follow-ups from the checkpoint; this report. |

The Temperature top-3 rows keep their dot at 8 × 1.12 through a new
`Dimens.tempRowDotScale`, in a slot as wide as a high pressure row dot, so
the 8 Temperature goldens are byte-identical to main. The 12 Pressure
goldens differ from main only in the larger map dots.

## 2. Verification

| Check | Result |
|---|---|
| `flutter analyze` | no issues |
| `flutter test` (goldens included) | 1137 passed |
| Emulator (Pixel 7, mock preset `watch`) | 6 dots per foot on Pressure and Temperature; top 3 of 6; font scale 1.88 wraps cleanly; retired-name alerts can't come from the mock source (covered by goldens and tests) |
| Release APK | 1.0.0+7, versionCode 7, 93 802 157 bytes, SHA-256 `3fc6e5673fe18ce52970637df8fecfd5a2ae1d01e8fd1f2f8790b1e2d1bd0081`; `check_release_resources.sh`: both notification icons present |
| Spec review (`git diff main...HEAD`) | 4 findings, all fixed in 620a5fb (§4) |
| Note 10 checkpoint | §3 |

An earlier build of +7 (SHA-256 `8f347b33…09979`) was made before the
spec-review fix and was never installed anywhere.

## 3. Note 10 checkpoint (2026-11-27 install, items run 2026-12-01/02)

Installed with `adb install -r` on 2026-11-27 (1.0.0+5 → 1.0.0+7). The
user asked Claude to run items 1–11 over adb on 2026-12-01. Nothing was
uninstalled or cleared, no phone setting was changed, and no other APK was
installed. Screenshots are in `~/smartinsole-data/s11-2-checkpoint/`
(outside the repo; screenshots of the notification shade are cropped to
this app's rows).

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | Install keeps data | **PASS** | `firstInstallTime` 2026-10-18 19:20:47 before and after; versionCode 5 → 7. Diagnostics › Storage on 2026-11-27 was identical before and after the install: temperature rows L 635 / R 359, alerts 70 (9 capture-tagged), latest `PRESSURE_PEAK` 11/9 15:32. Name "ม่อน", settings and the alerts list are intact. On 2026-12-01 the counts were lower (L 595 / R 319, alerts 66, still 9 capture-tagged; foot photos 8 → 0). That is the 30-day retention at start (`retentionPeriod`), not the upgrade: the cutoff was about 1 Nov 23:32, the photos were the S8C checkpoint's two checks of 26 Oct, and capture-tagged alerts are never removed. |
| 2 | Diagnostics format line | **PASS** | Both feet `N 6 · temperature v2, 6 sites · rejects 0`, MTU 247, 8 per packet, calibration `SIM-L-001` / `SIM-R-001`, side from `foot_side`. The app's LEFT binding pointed to an older SMARTINSOLE-L board (seen in SR-1's scans) that was not powered; the left board in use is the one checked live with `sim_check` in S11-1, so it was rebound with Diagnostics › "Connect as LEFT". |
| 3 | 5 min with no gaps | **PASS** | Left 2838 packets, right 3583 packets (about 7.6 and 9.6 min), 0 gaps, 0 missing, 0 rejects, 1 session, 0 link losses each; 6.2–6.3 packets/s. |
| 4 | `t` gives a `TEMP_DELTA` at a site | **PASS** (alert); **sound not confirmed** | `t` on the left board at 00:42:06 → notification id 91 "เท้าซ้ายอุ่นกว่าเท้าขวา" at 00:43:06 on the sounded channel `foot_alert`. The detail names "โคนนิ้วหัวแม่เท้าซ้ายอุ่นกว่าโคนนิ้วหัวแม่เท้าขวา 2.5 องศา" and rings the left MTH1 on a 6-site map; the other foot reads "เท้าขวา จุดวัดความอุ่นทั้ง 6 จุด" (`item4_temp_delta_map.png`). The phone was in silent mode (notification stream muted by the ringer), and the user heard no sound. Not changed, per the user; SR checklist item 2 already checks the volume. |
| 5 | Old 8-site alerts | **PASS** | The one stored v1.6 alert at a retired site, `PRESSURE_PEAK` 9 Nov 15:32 at the medial arch: title "อุ้งเท้าซ้ายรับน้ำหนักมากตอนเดิน", details "587 kPa ที่อุ้งเท้าซ้าย", no map, no raw id (`item5_*.png`). No lateral-heel alert or retired-site `TEMP_DELTA` is on the phone, so the retired sites line was not seen on the phone (covered by `thai_line_break_test.dart`). Opening it marked it read. |
| 6 | Old baseline → "record again"; new recording | **PASS for what the phone can show** | Researcher shows "ยังไม่ได้บันทึก: ซ้าย, ขวา". This phone never stored a baseline: only the Researcher screen saves one, and every S9-2 attempt was refused while the simulators walk. So the 14-value guard is not exercised here; S11-1's v3-database test covers it. A new recording was refused within seconds as "ผู้เข้าร่วมขยับหรือเดิน (เท้าขวา)" and nothing was saved (`item6_baseline_refused.png`). Acceptance while standing still stays with SR on real boards (S9-2 decision 5b). |
| 7 | TEST capture → export → check | **PASS** | Session TEST-014_20261202-001251 run through the UI: trial 00 (rehearsal, 10 s) 500 / 500; trials 01–05 1500 / 1500 each except trial 05 R 1499; no gaps. "Staged 14 files (0 alerts)". `export_capture.py`: every SHA-256 OK, then `load_capture.py check` PASS (INFO: trial-00 baseline notLoaded, expected for a 10 s rehearsal). Every file is schema 3; the CSVs have `fsr0–5` and `temp0–5`; `model_channels(3)` gives 24. The staged copy was kept on the phone. |
| 8 | 6 dots per foot, Samsung font | **PASS**; dot size **decision open** (§6) | Pressure and Temperature show 6 sites per foot; low dots and temperature sites have clear gaps. With `p` on the left board, the high MTH1 dot's trigger ring runs over the low MTH2–3 dot next to it (`item8_phone_high_dot_crop.png`). |
| 9 | Header "SmartInsole", footprints icon; round icon not the Flutter logo | **PASS** | Each foot alert in the tray shows the footprints small icon (`item9_foot_alerts_expanded_crop.png`); a reminder shows "SmartInsole" with the camera icon, as designed. The launcher icon is the footprints mark on teal (`item9_launcher_icon.png`). Android's auto-group header over all of the app's notifications borrows the camera icon (BACKLOG 84, minor). |
| 10 | Second same-foot alert within 2 min is silent, stays in the tray | **PASS** | Left `PRESSURE_PEAK` id 88 on `foot_alert` (sounded) at 00:38:53.9; left `LOAD_CONCENTRATION` id 90 "น้ำหนักลงที่ปลายเท้าซ้ายจุดเดียวมากเกินไป" on `foot_alert_silent` at 00:40:11.5 (78 s later); both in the tray (`dumpsys notification`). |
| 11 | Thai names whole, no boxes, Samsung font | **PASS, one finding** | No boxes anywhere; site names and joined phrases are whole in titles, details, maps and the tray. My feet's Safe banner line wraps as "…มากเกิน / ไป" because it is not passed through `keepTogether` (BACKLOG 82, S10b; unchanged since S10). |

### How the run went (for whoever repeats it)

- Neither simulator was advertising at first. Once the user powered them,
  both were seen. They were powered off-laptop, and there were not enough
  USB ports for both boards and the phone, so only the left board was put
  on USB (port 5) for `t` and `p`. Its boot line read `side L, fsr_count 6`
  before anything was sent.
- **25 stray `p` reached the board 0.3 s after it booted on the USB
  replug**, with no `>` (not the logger's own sends), although
  `99-cp2102-no-modemmanager.rules` is in place. The phone connected
  5 s later, streamed the `p` plateau, and raised the left `PRESSURE_PEAK`
  at 00:38:53 (sounded). `n` was sent at 00:39:16. That alert became item
  10's first alert; item 4 was run after the 2-minute window had passed.
  The `?` check after a replug, already in the memory notes, caught it.
- Claude ran `am force-stop` on the app once before relaunching it on
  2026-12-01. It ended the process only (no data change) and was not
  needed. It also makes BACKLOG 83's cause less certain.
- The phone's 1.3 text scale and silent mode were left as they were.

## 4. Spec review

`spec-reviewer` on `git diff main...HEAD`, before the install:

| # | Finding | Fix |
|---|---|---|
| 1 | major: DESIGN-SPEC Appendix A still listed "ดีทั้ง 16 จุด" (the code shows 12) | Now "ดีทั้ง 12 จุด". |
| 2 | minor: §7.3's `TEMP_DELTA` example still named the retired "ส้นเท้าด้านนอก" | Now "ขอบเท้าด้านนอก". |
| 3 | minor: "two high neighbours touch, as on the boards" is wrong at the v1.6/v1.7 positions | Restated with the geometry (§6), in DESIGN-SPEC §1 and the `FootDotColors` comment. |
| 4 | minor: the top-3 row dots were 1.4× the boards' size: S8D-2's × 1.12 only matched the boards at 6 / 8 / 10, and the Temperature rows' text moved with it | Pressure rows back to × 0.8; Temperature rows keep 8 × 1.12 through `Dimens.tempRowDotScale`. APK rebuilt before the install. |

Also fixed: decisions 23 and 25 marked as replaced by decision 33, and the
retired-site fields in `sensor_layout.json` described exactly. Not
changed: §12's "radius + 5" is the reduced-motion pulse ring
(`Motion.pulseStillRadius`), not the trigger ring. The reviewer confirmed
the line-break tests guard the retired names. One weak spot is left as
is: nothing asserts a retired title contains its retired region name.

## 5. Notes

- **Temperature site size (user decision 2026-11-25: 10 / ring 14 only if
  they don't overlap).** They would. MTH2–3 is 24.3 units from MTH5 and
  25.1 from MTH1; a ring of 14 (outer edge 15.5) next to a dot of 10
  (outer edge 11) needs 26.5. At 8 / 12, 12 + 1.5 + 8 + 1 = 22.5 leaves a
  gap. They stay 8 / 12 (DESIGN-SPEC §1).
- **Thesis / IRB:** unchanged from report 044 — the app is now 6 pressure
  + 6 temperature sites per foot, matching doc 03's 24 model channels;
  the temperature count and "Velostat" are thesis edits for the user.
- Old v1.6 alerts at a retired site keep working: Thai names, no map, no
  raw id (item 5).

## 6. Decision needed: pressure dot sizes

At 8 / 11 / 14 with the v1.6/v1.7 positions (MTH1 and MTH5 are 25.1 and
24.3 units from MTH2–3):

| Neighbours | Centre distance needed to just touch | Result |
|---|---|---|
| high + high | 28 | overlap about 3–4 units (more with the 2 px outlines) |
| medium + high | 25 | touch (MTH1 side) to overlap 0.7 (MTH5 side) |
| low + high | 22 | gap about 2–3 units; the + 7 trigger ring (radius 21) runs over the low dot |

On the original boards the same pairs were 27.2 and 28.8 apart, so two
highs just met. Screenshots: `item8_phone_high_dot_crop.png` (phone,
`p`: high MTH1 with its ring over the low MTH2–3) and
`item8_emulator_dots_crop.png` (emulator, mock `watch`: medium MTH2–3
touching high MTH1, ring over it). Options: keep 8 / 11 / 14 (current,
decision 34); or something like 7 / 10 / 12 with ring + 5, which keeps a
gap between any two levels. A change would go into S10b's build +8.

### User decisions after the checkpoint (2026-12-02)

- **Dots:** 7 / 10 / 12 with the trigger ring at + 5, built in S10b
  (build +8); DESIGN-SPEC decision 36. Measured before recording it: at
  those sizes a ring around a high MTH1 or MTH5 dot still reaches
  2.5–3.3 units over a low MTH2–3 dot (5.5–6.3 over a medium), and two
  high neighbours' outlines overlap by about 2. So "a ring never covers a
  neighbour" needs one more step; proposed for S10b: draw all trigger
  rings beneath all dots. DESIGN-SPEC §1 lists it as open.
- **Item 4's sound:** left to STUDY-CAPTURE step 0 ("one test foot alert
  is heard" before the first participant).
- **Stray serial bytes:** added to report 043 §7 (item 6) as a requirement
  for the real insole firmware: no single-character commands, nothing on
  serial that injects data, and a deliberate multi-character command for
  anything that changes what the insole reports. FW-1's own parser was
  checked and already meets it (043 §7, "FW-1's own serial input").
- **Item 6 (baseline accepted):** moved to SR with a person standing on
  the real insoles (SR checklist item 3).
- **Force-stop:** never force-stop the app without asking.

## 7. Build numbers on the study phone

| Build | Session | SHA-256 |
|---|---|---|
| 1.0.0+5 | S9-2 | report 040 |
| 1.0.0+6 | S10 | built, never installed on the Note 10 |
| **1.0.0+7** | **S11-2** | `3fc6e5673fe18ce52970637df8fecfd5a2ae1d01e8fd1f2f8790b1e2d1bd0081` |
| 1.0.0+8 | S10b | — |
