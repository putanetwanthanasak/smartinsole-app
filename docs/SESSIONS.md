# Claude Code Session Plan — SmartInsole Flutter App (v2.6)

> Updated 2026-10-29 (v2.6: the real insole is final at 8 FSR + 8 NTC per foot; new session S8D (split S8D-1 / S8D-2); real boards about 8 Nov, SR 8–11 Nov, study starts 2026-11-12. v2.5, 2026-10-24: S6A + S7 on Sat 24, S6B now includes the My feet shell and the Pressure tab. v2.4, 2026-10-22: two sessions a day, all sessions finish by 2026-10-27. v2.3, 2026-10-22: all sessions finish by 2026-10-31; model-input units fixed for S4C/S8A. v2.2: the phone app becomes the research capture tool; new sessions S4C and SR) · Use together with `docs/FLUTTER-PLAN.md` and `docs/design/DESIGN-SPEC.md`
> Run Claude Code on the Ubuntu machine in `~/smartinsole-app`

---

## Status (2026-11-27)

| Session | Result | PR / report |
|---|---|---|
| S0A | ✅ Tools installed (Flutter 3.47.7, Android SDK 36, Note 10, emulator Pixel 7, Claude Code, Dart MCP) | — |
| S0B | ✅ Repo setup, plan docs, `shared/thresholds.json` | PR #15 · report 019 |
| S1A | ◐ Home (4 states) + Foot check (4 screens) designed; Gait, Temperature, Alerts, Connection, Settings still to design | design canvas |
| S1B | ✅ `mobile/` scaffold, theme, bundled fonts, motion, 7 placeholder screens, goldens | PR #16 · report 020 |
| S2A | ✅ Dart parser for N FSR, 69 test vectors from the TS parser, 129 tests | PR #17 · report 021 |
| S2B | ✅ New simulator core; 10-min bleak run: 3,750 packets, 0 gaps, 6.25 Hz; encoders match vectors 33/33 | PR #18 · report 022 |
| S2C | ✅ All 6 opcodes; TARE → NVS; 2 concurrent centrals (laptop 1,896 packets with no gaps while the phone stopped/reconnected); MTU 120 → 4-sample packets live | PR #19 · report 023 |
| S3A | ✅ Per-foot BLE (connect sequence, rules 8/9, reconnect), temporary debug screen, 183 tests; Note 10 checkpoint passed: both feet 6.25 Hz with 0 gaps, interval 11.25 ms | PR #20 · report 024 |
| S3B | ✅ Web app fallback works with the new simulator: 9-min capture, both feet 26 984 rows, no lost packets, 20 ms spacing; resync steps of 160 ms (BACKLOG 28) and reconnect via the picker (BACKLOG 29) handled in `docs/STUDY-FALLBACK.md` | PR #21 · report 025 |
| S4 | ✅ DeviceManager (50 Hz / 10 Hz, read-time staleness, ΔT), DeviceClock (no steps, never backwards), 7 mock presets, 242 tests; Note 10 checkpoint passed: L/R ≤ 3.4 ms (laptop-clock method, ±3 ms), 0 lost over 10.6 min, 20 ± 0.25 ms steps; BACKLOG 27 fixed and seen on the phone | PR #22 · report 026 |
| S4C | ✅ Research capture mode on the phone | PR #23 · report 027 |
| S5 | ✅ Home (style D), 4-tab navigation | PR #24 · report 028 |
| S6A | ✅ Local storage (drift), retention | PR #25 · report 029 |
| S7 | ✅ AlertEngine (8 codes) | PR #26 · report 030 |
| S6B | ✅ Alerts list and detail (part 1), My feet shell, Pressure and Temperature tabs (part 2) | PR #27, #29 · reports 031, 033 |
| S8A | ✅ Gait tab, GaitClassifier + Model A slot | PR #30 · report 034 |
| S8B | ✅ Connection, Settings, Researcher | PR #31 · report 035 |
| S8C | ✅ Daily foot check, evening reminder | PR #32 · report 036 |
| S8D-1 | ✅ 8 FSR + 8 NTC data path, DATA-CONTRACT v1.6, simulator 8 + 8 | PR #33 · report 037 |
| S8D-2 | ✅ UI for 8 sites (Temperature layout A, alert map, dot sizes) | PR #34 · report 038 |
| S9-1 | ✅ Step merge (BACKLOG 51), preprocessing "ทางเอ", foot alert notifications | PR #35 · report 039 |
| S9-2 | ✅ One baseline function, release 1.0.0+5, Note 10 checkpoint (items 1 and 5 moved to SR) | PR #36 · report 040 |
| S10 | ✅ Wrap-up before SR: BACKLOG sort, 76, 56, 54, Thai line breaks, docs, SR checklist, release 1.0.0+6 (its Note 10 checks moved to S11-2) | PR #37 · report 041 |
| SR-1 | ✅ Step 1: the real right board checked against DATA-CONTRACT v1.6 from the laptop (it ran a self-test sketch, no BLE) | PR #38 · report 042 |
| FW-1 | ◐ Step a merged: our firmware for the real boards (`firmware/insole/`), right-board sensor findings; waits for the hardware team's pin map | PR #39 · report 043 (in progress) |
| S11-1 | ✅ 6 sites per foot (6 FSR + 6 NTC, v1.6 indexes 0–5): data path, DATA-CONTRACT v1.7, simulator and FW-1 at 6 + 6, laptop tools, Appendix C drift test; both simulators reflashed and checked live | PR #40 · report 044 |
| S11-2 | ⏳ 6 sites per foot: UI, docs, release 1.0.0+7, Note 10 checkpoint (with the S10 phone checks) | this PR · report 045 |
| S10b | ✅ Study fixes: battery-255 "USB" / `SI-` capture guard, board binding (BACKLOG 80), dots, line breaks, no-photo finding; build 1.0.0+8, then **1.0.0+9 = the reconnect scan fix** (BACKLOG 91, found at its Note 10 checkpoint). **App frozen at 1.0.0+9** (user, 2026-12-05) | PR #43 · report 046 |
| S12 | ⏳ Battery manual check (freeze reopened once by the user, 2026-12-09): a board reporting `battery_pct` 255 may start an `SI-` capture after the researcher's per-session, per-foot confirmation; build **1.0.0+10**, then re-frozen | this PR · report 048 |
| S13 | ⏳ The frozen ML-2 v2 model in the app (freeze reopened by the user, 2026-12-10): training's baseline rule, live FSR validity masks, mask-aware re-export of the frozen weights, model trigger not gated on walking; inference only, recording unchanged; build **1.0.1+11** for app deployment only (study data 1–20 collected with +10) | this PR · report 051 |
| SR | ⏳ with the real boards once their firmware passes (checklist in §3 SR); SR-1 done | — |
| Study | ⏳ waits for IRB approval (second round in review since 2026-11-09; no fixed date) | — |
| ML-1 | ⏳ Model A training pipeline on the laptop (`tools/model/`): LOSO, augmentation and channel-set ablation, the app's rules as baseline, export + loader check; tested on synthetic and TEST- data only (no study data yet). The app stays frozen at 1.0.0+9 and does not run the model | this PR · report 047 |
| ML-2 | ⏳ Model A on the study data, interim N=10 (laptop, `tools/model/`): clean_v2 layer (masks, ceiling restore), fallback baseline, pressure-only primary with validity masks + left-IMU ablation, shortcut check, sensitivity runs, frozen config for the final-N re-run, deployable `[1,100,24]` export with an IMU-zeroing layer, temperature descriptives, hardware fault list. Results stay in `~/smartinsole-data/ml2/` (none in the repo while interim); no app change. v2 (user 2026-12-10): no gate, in-toeing excluded, dev round → `v2_rel` frozen; final run locked to one command (`final_ml2.py`) | reports 049, 050 |

**Demo state of the app:** installed on the Note 10 as release 1.0.0+5 (S9-2; S10 brings 1.0.0+6, S11 1.0.0+7); every screen is built. From S11-1 the app, the simulator and FW-1 are on 6 sites per foot (6 FSR + 6 temperature, contract v1.7); the phone build before 1.0.0+7 still expects 8 + 8.

## Study plan (decided 2026-10-21)

- **Data collection waits for IRB approval** (user, 2026-11-09: the second round is in review, date unknown; it was planned for 2026-11-12, moved from 10 Nov on 2026-10-29). No session is rushed for a date until the approval is in. One researcher (the user) runs every session alone and walks beside the volunteer during the abnormal gaits.
- **The phone app is the research capture tool** (new session S4C). Each insole has exactly one central during a study session: the phone. The researcher carries the phone, so Bluetooth range and operating two devices are not a problem.
- **One phone only (user decision 2026-10-31, BACKLOG 63).** The Note 10 is the only capture device. The laptop web app is retired as a fallback (it cannot read the 8-sensor boards; its code stays untouched). If the phone fails mid-session, that participant is stopped and rescheduled inside the IRB window. (Until 2026-10-31 the web app was the fallback; S3B checked it against the 6-FSR simulator.)
- **The user is also the AI team**, so the CSV format is designed for training (S4C), not copied from the web app.

What the study protocol (proposal doc 03) needs from the app:

| Protocol step | Needs | Session |
|---|---|---|
| 30 s standing calibration, 5 gaits × 3 min, raw 50 Hz data with labels | Research capture mode | S4 + S4C |
| Warm-compress test: watch alerts and link continuity, alert times recorded | Alert rules + stored alert history | S6A + S7 |
| Volunteer usability tasks: pressure map, alert list, explain an alert message | Home with heatmap, Alerts screen, plain-Thai advice | S5 + S6B + S7 |
| Alert text shown to volunteers | Reviewed by the medical expert | before 2026-11-05 |

Schedule (v2.6, user decision 2026-10-29: the real insole is final at 8 FSR + 8 NTC per foot, NTC i next to FSR i; the IRB confirmed no amendment is needed; real boards ready about 8 Nov):

| Date | Session | Notes |
|---|---|---|
| Thu 29 Oct | S8C Note 10 run · S8D plan | S8C merged (PR #32) |
| Fri 30 Oct | **S8D-1** (data path) + its Note 10 checkpoint | both simulator boards reflashed to 8 + 8 |
| Sat 31 Oct | **S8D-2** (UI for 8 sites) | requires S8D-1 merged |
| Sun 1 – Tue 3 Nov | S9 (integration + APK) | S9-1 code, S9-2 Note 10 checkpoint; first item: BACKLOG 51; BACKLOG 63 decided 2026-10-31 (one phone only) |
| Wed 4 – Thu 5 Nov | S10 (wrap-up) | **medical text review by Thu 5 Nov** (Appendix A) |
| Fri 6 – Sat 7 Nov | **S10b** + buffer | expert text fixes (medical feedback due 5 Nov) and build 1.0.0+7, before SR |
| Sun 8 – Wed 11 Nov | SR with the real boards | boards ready about 8 Nov; the simulator if not |
| **Thu 12 Nov** | **study starts** | IRB window 1–30 Nov; study phone build frozen 12–30 Nov |

Earlier schedules (v2.5, 2026-10-24; v2.4, 2026-10-22) put SR on 2–5 Nov and the study start on 10 Nov; both are replaced by the table above.

If a day slips, use the buffer (6–7 Nov) first. S8D-1 is needed for the study (the real boards speak only the v1.6 format); S8D-2 is the UI for 8 sites and S10 is wrap-up. **During the study (12–30 Nov) the study phone's build is frozen:** new work goes on branches and is tested on the emulator or another phone.

If real boards are not ready by 8 Nov, SR runs on the simulator boards (8 + 8 since S8D-1) and the real-board checks move to the last SR days.

### Decisions made during S2A–S2C
- Parser keeps `lengthMismatch`: every sensor notification must be exactly `8 + count × (2N + 12)` bytes; never padded.
- Simulator verification uses a laptop bleak script (`firmware/simulator/tools/sim_check.py`) and `shared/test_vectors/`, not the web app. The web app first connects to the new simulator in S3B.
- Normal synthetic walk stays below `watchKpa` (heel peak ≈ 60 kPa); higher pressure comes from the future scenario mode (BACKLOG 18).
- Simulated battery never falls below 50 %; low battery comes from scenario mode.
- `seq` restarts at 0 on every `START_STREAM`, per connection; `t0_ms` counts from boot and never restarts (BACKLOG 19 asks the contract owner to add this).
- Rule 9 design for S3A/S4 (BACKLOG 20): primary checks are (1) drop packets before this connection's START is acknowledged and (2) `t0` never goes backwards within a connection. Seq look-ahead is only an optional idea. (S4: check 1 now opens at the START write, not its ack; BACKLOG 27.)
- Opcode scope: START, STOP, SYNC_TIME per connection; SET_RATE, TARE, REBOOT device-wide.
- SET_RATE accepts only 50 Hz (other values logged and ignored) because the packet has no sample-spacing field (rule 1).
- TARE in the simulator = per-channel minimum over one stride (55 samples), flags bit1 during the window.
- SYNC_TIME is validated (8-byte payload) and logged only; nothing changes on the wire.
- BACKLOG 21: the phone app must guard REBOOT and TARE (confirmation dialog, no research capture running, or hidden during the study); real TARE needs the foot lifted off the insole.

### Carry-forward notes for later sessions
- **S3A:** request MTU 247 on every connect and reconnect. At MTU 23 the simulator sends nothing (by design) with no error, so the app must show a problem state if the MTU is too small. Pick the device by service UUID and judge the side only by `foot_side` (BlueZ/Android cache device names).
- **S3A:** opening the ESP32 serial port resets the board; start any serial log before connecting centrals.
- **S4:** `deviceMs` uint32 wrap; L/R timing check ±10 ms. The Note 10 grants an 11.25 ms connection interval after the HIGH request (BACKLOG 25).
- **S4:** the first packet after START can be dropped as "before START" when Android delivers it before the write ack; the gap counter misses it (BACKLOG 27).
- **S4:** do not copy the web app's resync formula (offset = send time − last received sample): it is quantised to the 160 ms packet period and gives ±160 ms steps (BACKLOG 28). Anchor the offset to each packet's own arrival time.
- **S4 checkpoint:** the left board's USB (laptop port 3-6, old cable) re-enumerated 4 times at plug-in and dropped once in S3B; replace that cable or use another port before the next serial log. (Done in S4: new cable, port 6, no drops.)
- **Note 10 checkpoints:** restart adb (`adb kill-server`) if it loses the phone while USB stays attached; serial output can be garbage for the first minutes after plugging in a board, so check it reads cleanly before a test; if it stays garbled, kill that logger by PID and reopen it before the phone connects (S4).
- **S4C:** read `DeviceManager.batches` (50 Hz, unix-timed, raw ADC kept) and take the column order from `shared/model_input.json`; write `seq`.
- **S7:** `thresholds.json` has no battery threshold (BACKLOG 30); confirm with the contract owner that PTI and concentration are per step, as the mock presets assume (BACKLOG 31). (Done in S7: per step, user decision; still to send to the contract owner.)
- **S9:** the L/R timing check needs both boards' serial logs on one laptop; real insoles have no serial port, so it needs another reference (report 026).
- **S5 / S7:** zero load reads ≈ 0.01 kPa (display rounding); ADC 4095 ≈ 37,000 kPa (saturation; flags bit0).
- **S8B:** REBOOT/TARE guard (BACKLOG 21).

### Waiting on others
- **Phumirapee (hardware):** firmware to DATA-CONTRACT v1.7 (6 sites per foot of the 8 pads, 200-byte sensor packets, 26-byte temperature v2, 6-channel calibration JSON; the contract's Appendix C is the hand-off the user sends); the mux channel of each of sites 0–5, avoiding both halves of a bridged pair (report 043: C05 = C06); exact-length packets; SET_RATE must not change the real rate (or add a spacing field); contract gap BACKLOG 19. (Reduced from 8 + 8 to 6 + 6 on 2026-11-25.)
- **Phumirapee:** real boards ready about 8 Nov for SR. **Update 2026-11-09 (SR-1, report 042):** the right board arrived running a hardware self-test sketch with no BLE (MPU6050 and SD card present); the left board `INSOLE-L-001` runs their firmware 1.6, whose calibration JSON is cut off at 511 bytes (BACKLOG 78, 79). **New plan, agreed with the hardware team:** each side writes its own v1.6 firmware for the real boards; whichever passes first is used on both insoles. Ours is FW-1 (`firmware/insole/`, report 043). Their left board stays theirs: no connection to it without their agreement.
- **Advisor (2026-10-26):** daily foot check in scope?; IRB notification needed?; medical expert to review advice text; NTC 6 per foot.
- **User:** a full-app redesign started on 2026-10-20 (three Home directions A/B/C on the design canvas). Pick one before S5; the Alerts and Temperature designs are needed before S6B. DESIGN-SPEC is updated after the choice.

---

## 0. Rules for every session

| Topic | Rule |
|---|---|
| Order | **Plan → Do → Verify → Report.** Never skip a step. |
| Plan approval | Use plan mode, then **stop and wait for the user's approval** before changing anything. |
| Git | Branch `work/<topic>` from the latest `main` → push → open a PR → **the user merges**. Never push to `main`. |
| Report | `docs/reports/NNN-<name>.md` (next number after the highest existing one) + a chat summary of at most 10 lines |
| Size | If a session is too big, split it into sub-sessions (A, B, …); each sub-session still does all 4 steps. |
| New session | The user runs `/clear` before every session. |
| Web app | **Do not modify** unless the user asks because of a bug that affects data capture. |
| Uncertainty | Never guess. Ask. |
| Language | English for everything you write: code, comments, commits, reports, docs. Thai only for quoted UI strings. |

### Step 1: Plan
1. Read `CLAUDE.md`, `mobile/CLAUDE.md` (if it exists), `docs/FLUTTER-PLAN.md`, the relevant parts of `docs/DATA-CONTRACT.md` / `docs/design/DESIGN-SPEC.md`, and the latest reports.
2. Check the session's "Requires". If anything is missing, stop and say so.
3. Propose a plan: files to create/change, ordered steps, how each "Done when" item will be verified, risks, open questions.
4. **Stop and wait for approval.**

### Step 2: Do
- Create the branch; commit in small steps.
- Stay within scope. Problems found outside scope go into the report, not into code.

### Step 3: Verify
- Flutter work: `flutter analyze` has no errors and `flutter test` passes.
- Check your diff against the 16 rules in `docs/FLUTTER-PLAN.md` section 6, one relevant rule at a time.
- Check every "Done when" item.
- **UI checks are done by you, not the user:** run the app on the Android emulator (`flutter run -d emulator-…`, with `MockDataSource` when no ESP32 is needed), use the Dart & Flutter MCP server to take screenshots, inspect the widget tree and read runtime errors, and compare against `docs/design/DESIGN-SPEC.md`. Add golden tests for every screen state you build. Put the screenshots you checked into the report.
- **The user tests on the Note 10 only at the checkpoints listed in section 2** (anything needing real Bluetooth or the real camera). For those, write a checklist for the user and **wait for their results**. Never mark them passed yourself.
- If the Dart MCP server is not connected or no emulator is running, stop and tell the user what to start; do not skip the check.

### Step 4: Report
1. Write the report: what was done / result of each check (pass, fail, waiting on user) / leftovers / decisions needed / suggestion for next session.
2. Update `docs/BACKLOG.md` if there is new leftover work.
3. Commit → push → open PR.
4. Short chat summary pointing to the report.

---

## 1. Prompt template (prompts are always in English)

```
Session [ID]: [title]
Read docs/SESSIONS.md section 0 and follow it in order: Plan → Do → Verify → Report.
Use plan mode and stop for my approval before writing any code.
Session details are in docs/SESSIONS.md, section [ID].
Additional info: [optional]
```

---

## 2. Overview

**Test tooling (set up by the user before S1B):** an Android emulator (Pixel 7, created in Android Studio → Virtual Device Manager) and the Dart & Flutter MCP server (`claude mcp add --transport stdio dart -- dart mcp-server`, run once in the repo root). The MCP runtime tools need `flutter run` running in a separate terminal.

**Simulator tooling:** PlatformIO; ESP32 on a CP2102 bridge (select the port by `/dev/serial/by-id/usb-Silicon_Labs_CP2102…`; the other ttyUSB is a Quectel LTE modem, never touch it); user `pumon` in `dialout`; laptop checks with `firmware/simulator/tools/sim_check.py` (bleak); phone checks with nRF Connect.

**Note 10 checkpoints (user):** after S3A (both ESP32 connect) ✅, S4 (left/right timing), S4C (a full capture session on the phone), SR (study rehearsal with real boards), S8C (real camera), S8D-1 (both simulator boards on 8 + 8), S9 (full 30-minute run).

| Date | Session | Who | Work | Branch |
|---|---|---|---|---|
| 0 | S0A ✅ | User | Install Flutter, SDK, Note 10, Claude Code | — |
| 0 | S0B ✅ | Claude Code | Repo setup + docs | `work/repo-setup` |
| 1 | S1A ◐ | Claude chat + user | Design: Home ✅, Foot check ✅, 5 more screens (in parallel) | — |
| 1 | S1B ✅ | Claude Code | `mobile/` scaffold + theme + fonts + shared motion + 7 empty screens + golden-test setup | `work/flutter-scaffold` |
| 2 | S2A ✅ | Claude Code | Parser + test vectors | `work/flutter-parser` |
| 2 | S2B ✅ | Claude Code + user | New simulator: core | `work/sim-core` |
| 3 | S2C ✅ | Claude Code + user | New simulator: control + 2 concurrent connections | `work/sim-control` |
| 21 Oct | S3A ✅ | Claude Code + user | BLE, both feet | `work/flutter-ble` |
| 21–22 Oct | S3B ✅ | Claude Code + user | Web app fallback check (laptop only) | `work/webapp-fallback-check` |
| 22 Oct | S4 ✅ | Claude Code + user | DeviceManager + timing checks | `work/flutter-device-manager` |
| 22–23 Oct | S4C | Claude Code + user | Research capture mode | `work/flutter-capture` |
| 23 Oct | S5 ✅ | Claude Code | Heatmap + Home + animation (style D) | `work/s5-home-style-d` |
| 24 Oct | S6A ✅ | Claude Code | SQLite (drift) | `work/flutter-storage` |
| 24 Oct | S7 | Claude Code | 8 alert rules + risk level + 3-level mapping | `work/flutter-rules` |
| 25 Oct | S6B | Claude Code | My feet shell + Pressure, Temperature and Alerts screens | `work/flutter-temp-alerts` |
| 8–11 Nov | SR | User + Claude Code | Study rehearsal with real boards | `work/study-readiness` |
| 25 Oct | S8A | Claude Code | Gait screen + model slot | `work/flutter-gait` |
| 25 Oct | S8B | Claude Code | Connection + Settings screens | `work/flutter-connect-settings` |
| 26 Oct | S8C ✅ | Claude Code + user | Daily foot check | `work/flutter-footcheck` |
| 30 Oct | S8D-1 | Claude Code + user | 8 FSR + 8 NTC: data path, simulator, contract v1.6 | `work/flutter-8-sensors` |
| 31 Oct | S8D-2 | Claude Code | 8 FSR + 8 NTC: UI | `work/flutter-8-sensors-ui` |
| 1–3 Nov | S9 | User + Claude Code | Integration test + APK | `work/flutter-integration` |
| 2–5 Nov | S10 | Claude Code | Wrap-up before SR (group A only) + docs | `work/flutter-wrapup` |
| 26 Nov | S11-1 | Claude Code + user | 6 FSR + 6 NTC: data path, contract v1.7, firmware, tools | `work/six-sites` |
| after S11-1 | S11-2 | Claude Code + user | 6 FSR + 6 NTC: UI, docs, release 1.0.0+7 | `work/six-sites-ui` |
| after S11 | S10b | Claude Code | Study fixes, builds 1.0.0+8 and +9 (scan fix) | `work/s10b-study-fixes` |

---

## 3. Session details

### S0B — Repo setup ✅
- **Requires:** S0A done; repo at `~/smartinsole-app`; the 3 plan files available.
- **Do:**
  1. Put the plan files at `docs/FLUTTER-PLAN.md`, `docs/SESSIONS.md`, `docs/design/DESIGN-SPEC.md`.
  2. Create `shared/` with `thresholds.json` (copied from `public/thresholds.json`) and `shared/README.md` explaining the web app still uses `public/` (frozen).
  3. Create `firmware/simulator/README.md` (placeholder until S2B) and `.gitignore` entries for `.pio/`, `mobile/build/`, `.dart_tool/`.
  4. Add a "Flutter app (Oct 2026)" section to `CLAUDE.md`: web app frozen, pointers to `docs/FLUTTER-PLAN.md` and `docs/SESSIONS.md`.
- **Verify:** `npm ci && npm run build` passes (web not broken); `git status` shows no build output.
- **Done when:** PR is open.

### S1A — Design (in Claude chat, not Claude Code)
- First version: Home (4 states) ✅ · Foot check (4 screens) ✅
- Redesign (started 2026-10-20): three Home directions on the canvas; the user picks one, then every screen is redone in that style (Home before S5, Alerts/Temperature before S6B, the rest after the study starts).
- Results go into `docs/design/DESIGN-SPEC.md` once approved.

### S1B — `mobile/` scaffold + theme ✅
- **Requires:** S0B merged.
- **Do:**
  1. `flutter create --platforms android --org th.ac.kmutt.smartinsole mobile` (ask the user to confirm the package id first).
  2. Add only the packages needed now (latest stable): Riverpod, `flutter_animate`, `animations`.
  3. `lib/` folders as in FLUTTER-PLAN section 3.
  4. Theme from DESIGN-SPEC: colours, type scale, radii, spacing.
  5. **Bundle fonts** IBM Plex Sans Thai and IBM Plex Sans Thai Looped in `assets/fonts/` (from Google Fonts or IBM's GitHub; check the OFL licence).
  6. Shared motion file `lib/ui/motion.dart` (durations, curves, reduce-motion check).
  7. 7 empty screens + bottom bar with 4 tabs (Home, Gait, Temperature, Alerts) + Settings button + routes to Connection and Foot check.
  8. Home placeholder includes the slot for the "foot check not done today" card (no logic yet).
  9. `mobile/CLAUDE.md`: the 16 rules, common commands, motion rules, "do not touch the web app", English-only rule, and the testing approach (emulator + Dart MCP + golden tests; Note 10 only at the 4 checkpoints).
  10. Golden-test setup (Thai fonts loaded in tests so goldens render real glyphs) + one golden per empty screen.
- **Verify:** analyze/test pass · widget test that every screen opens · **You:** run on the emulator, switch through all 7 screens, take screenshots via the Dart MCP server, confirm Thai text renders with the bundled fonts and the theme matches DESIGN-SPEC.
- **Done when:** all 7 screens reachable on the emulator, screenshots in the report, goldens committed.

### S2A — Parser + test vectors ✅
- **Requires:** S1B merged.
- **Do:** a Node script that uses the existing TS parser (read-only, do not modify the web app) to generate `shared/test_vectors/*.json` (normal packet, `count` < 8, ADC 0/4095, `offset_adc`, temperature `-32768`, quality 1/2, every status state, calibration blob) → Dart parser supporting N FSR → unit conversion per `BLE-INTERFACE.md`.
- **Verify:** 100% of test vectors pass; N = 4/6/8 pass; kPa matches TS to 3 decimal places.
- **Done when:** Dart and TS give identical values for every case.

### S2B — New simulator: core ✅
- **Requires:** S0B merged; PlatformIO installed; at least one BLE-capable ESP32.
- **Do:** PlatformIO + NimBLE-Arduino per `BLE-INTERFACE.md`: advertise the Service UUID, 5 GATT characteristics, sensor stream 8 samples/packet at 6.25 Hz (synthetic gait data), temperature every 30 s, status; build flags `FOOT_SIDE` and `FSR_COUNT`. Keep data generation in separate functions (future scenario mode).
- **Verify:** `pio run` passes for both L and R envs · packet encoders reproduce `shared/test_vectors/` byte-for-byte (`pio test -e native`) · flash and check the live stream with the laptop bleak script (`firmware/simulator/tools/sim_check.py`): exact packet sizes, no `seq` gaps, 6.25 Hz, temperature every 30 s, status. The web app is not used here; its first connection to the new simulator is in S3B.
- **Done when:** the bleak script passes a 10-minute live run and the encoder tests match every test vector.

### S2C — New simulator: control ✅
- **Requires:** S2B merged.
- **Do:** `START/STOP/SYNC_TIME/SET_RATE/TARE/REBOOT`, calibration blob (JSON, long read), at least 2 concurrent connections. **Do not** implement `0x10 SET_SCENARIO` now (backlog).
- **Verify:** the laptop bleak script covers the `docs/BLE-TEST-CHECKLIST.md` items that apply to the simulator (every opcode, calibration long read), and two centrals connect at once; one disconnecting or sending `STOP_STREAM` does not stop the other's stream. Packet bytes still match `shared/test_vectors/`. The web app is not used here; its first connection to the new simulator is in S3B.
- **Done when:** the bleak checks pass and nothing deviates from the contract.

### S3A — BLE, both feet ✅
- **Requires:** S2A and S2C merged; L and R boards flashed (second board → `pio run -e right`).
- **Do:** one `BleDataSource` per foot following FLUTTER-PLAN section 5; reject wrong side; auto-reconnect (request MTU 247 again on every reconnect); runtime permissions; temporary debug screen; rule 9 checks from BACKLOG 20.
- **Verify:** unit test of the connect sequence with a fake BLE · **User:** connect both, power-cycle a board and confirm auto-reconnect, swap slots and confirm rejection.
- **Done when:** both feet stream continuously for 5 minutes.

### S3B — Web app fallback check (reduced scope, decided 2026-10-21) ✅
- **Requires:** S3A merged; Google Chrome on Ubuntu.
- **Why:** the phone is now the capture tool (S4C). The laptop web app must still work as a fallback if phone capture fails on a study day. This is the frozen web app's first connection to the new simulator.
- **Do:** check on paper, then live, that the web app connects to both new simulator boards on its own (no phone connected), accepts per-connection `seq` (restarts at 0 on START) and boot-based `t0_ms`, that its report-015 stale check does not misfire, and that its raw capture mode exports a usable CSV. A small script analyses that CSV (missing `seq`, sample spacing, both feet present). **Do not modify the web app**; if it cannot capture correctly, stop and report the smallest fix, and the user decides.
- **Verify (user runs it, sends results):** 5 minutes of web-app raw capture from both boards, no missing `seq`, 20 ms spacing.
- **Done when:** the fallback capture works, or the problem and the smallest fix are documented for the user to decide.

### S4 — DeviceManager + timing
- **Do:** 50 Hz processing / 10 Hz display, read-time staleness, ΔT null when a foot is missing, `seq` gap detection, stale-packet drop, `SYNC_TIME` every 5 min, temperature history, timing log. Also a `MockDataSource` (same interface as `BleDataSource`) with presets for every Home state (safe, watch, rest, no data, one foot missing, low battery) so later UI sessions can run on the emulator without ESP32. Selectable only in debug builds.
- **Verify:** unit tests (stale, ΔT null, stale packet, seq wrap at 65535, `deviceMs` uint32 wrap) · **User:** run 10 minutes and send the log.
- **Done when:** L/R offset ≤ ±10 ms, 20 ms spacing, no lost packets. **Do not start S5 if this fails.**

### S4C — Research capture mode (new, decided 2026-10-21)
- **Requires:** S4 merged.
- **Do:** a researcher-only capture flow in the app, built for one person who walks beside the volunteer:
  1. Session setup: subject code (no names), room temperature, pre-checks (both feet streaming, battery ≥ 80 % on both, firmware/calibration recorded). Generates the trial order: normal gait first, then the 4 abnormal gaits in a random order per subject; simulated-pain side by odd/even subject number (proposal doc 03).
  2. 30 s standing calibration trial, then each gait trial: 3-minute timer that stops and saves by itself, sound + vibration cues at start, 10 s before the end and at the end, long press to stop early, "redo trial" (the old file is kept and marked invalid), large touch targets, screen kept on (`wakelock_plus`), no accidental input while the phone is in a pocket.
  3. Link loss during a trial: vibrate, keep recording after reconnect, and record the gap in the file.
  4. Files in the app's private storage: one CSV per trial (unix time from S4, side, seq, raw ADC and kPa per channel, IMU, temperature, flags) + one JSON sidecar (subject code, gait class, pain side, start/end, room temperature, app/firmware versions, calibration, gaps). **Model-input convention (user decision 2026-10-22):** FSR in kPa (raw ADC kept too), accel in g, gyro in °/s, and the 24 model channels in the exact order of DATA-CONTRACT §7.1. The app and the training scripts must use the same conversion code path (checked against `shared/test_vectors/`), so a model trained on these files runs unchanged in the app. Do not copy the web app's resync offset formula (BACKLOG 28). Export to the laptop over USB (`adb pull` script) with a manifest and checksums.
  5. A short `docs/STUDY-CAPTURE.md` for the user: the exact study-day steps on the phone, and how to export.
- **Verify:** unit tests (trial order and pain-side rules, timer stop, file contents, gap recording, redo) · **You:** emulator with `MockDataSource` for the flow, screenshots · **User checkpoint (Note 10):** one full simulated session with both simulator boards (calibration + 5 trials, shortened timers allowed), export, and the analysis script confirms 50 Hz with no gaps.
- **Done when:** a full session can be run alone on the phone and the exported files load cleanly in Python.

### S5 — Heatmap + Home
- **Do:** heatmap with `CustomPainter` from `sensor_layout.json`; Home per DESIGN-SPEC in all 4 states; animations per FLUTTER-PLAN section 8.
- **Verify:** widget + golden tests for the 4 states (no-data must not be green); reduce-motion disables animations · **You:** run on the emulator with each `MockDataSource` preset, screenshot via Dart MCP, compare with DESIGN-SPEC, check for jank in the 10 Hz updates.
- **Done when:** matches the mockup in every state and runs smoothly on the emulator. (Real-sensor check happens at the S9 checkpoint.)

### S6A — SQLite
- **Do:** tables for alerts, temperature history, daily summary, foot-check entries (date, answers, photo paths) with `drift`, behind a repository pattern.
- **Verify:** unit tests for write/read/delete of data older than 30 days.
- **Done when:** data survives an app restart.
- **Result (report 029):** drift schema v1 behind 4 repository interfaces; 30-day retention (alerts of a research capture are kept); app backup and device transfer turned off.

### S6B — My feet shell + Pressure, Temperature + Alerts
- **Requires:** S5 and S6A merged; these two designs approved.
- **Do:** per DESIGN-SPEC + animations: the My feet shell with its sub-tabs and the Pressure tab (DESIGN-SPEC §8, §8.1), the Temperature tab (§8.2) and the Alerts list and detail (§7). Read alerts, temperatures and summaries only through the S6A repositories; the list uses `AlertRepository.watchVisible` (same visibility rule as the badge).
- **Verify:** widget + golden tests · **You:** emulator + mock presets (including ΔT above threshold and one foot missing), screenshots via Dart MCP.
- **Done when:** both screens show mock data correctly in every state.

### S7 — Alert rules
- **Do:** 8 codes per contract §8.3, walking gate, ΔT 2 consecutive readings, 30-minute repeat suppression, level 1–5 (max), 3-level mapping per FLUTTER-PLAN section 7, plain-Thai advice for every code, thresholds from `thresholds.json`.
- **Verify:** unit tests for every code (trigger / no trigger / boundary) and every row of the mapping table.
- **Done when:** every rule passes; no threshold numbers in code.
- **Result (report 030):** `AlertEngine` with all 8 codes on the 50 Hz path, walking gate and step detection (per-step PTI, concentration and asymmetry, user decision); suppression read back from the alerts table (holds across a restart); Home status from the engine (BACKLOG 37/38); research alerts tagged, exported as `alerts.csv` and deleted with their capture (BACKLOG 40); simulator serial scenarios `t`/`p`/`n`/`?`. Note 10 checkpoint 7/7 passed; **accepted by the user 2026-10-24**. `PRESSURE_PTI` (60-min mean) is not expected to fire in 3-min study trials; its evaluation relies on the unit tests.

### SR — Study readiness (new, decided 2026-10-21)
- **Requires:** S4C, S5, S6A, S7, S6B merged; real boards from Phumirapee (fall back to the simulator if not ready).
- **App freeze (user, final decision 2026-12-05; reopened once for S12, 2026-12-09):** the app is frozen at **1.0.0+10** (S12, report 048: the battery manual check for boards reporting 255; SHA-256 in report 048). 1.0.0+9 (SHA-256 `07edaed3218345d752c07ecf2a7b190cc834148dfb6640d3c98baf2168b99bad`, commit 0e68400, report 046) was the frozen build before it. No more app builds. Any problem found in SR is fixed in the firmware or the hardware, or recorded as a study limitation; **thresholds stay as shipped**. Where this section says "adjust `thresholds.json`", record the finding as a limitation instead. The insoles are accepted against DATA-CONTRACT v1.7 Appendix C, "Acceptance": `tools/board_check/compare.py` passes with no mismatches and Diagnostics shows "N 6 · temperature v2, 6 sites · rejects 0" for each foot.
- **Do:** run the full protocol from proposal doc 03 end to end on the phone (about 75 minutes): device checklist, calibration, 5 trials, warm-compress alert check, the 3 usability tasks, export. The alert text is the draft of the frozen build (the expert's feedback is thesis future work). The final build is 1.0.0+10 (S12), installed over +9 with `adb install -r`.
- **Verify (user runs it, sends results):** all trial files complete at 50 Hz with no unexplained gaps; alerts appear with times recorded; nothing on the phone needs the laptop.
- **First, on the first real-board connection (added in S8D, user decision 2026-10-29):** on Researcher › Diagnostics, each foot must show N = 6 (from its calibration), "temperature v2, 6 sites" and 0 rejects (v1.7 since S11). If not, **stop** and compare the boards' packets and calibration JSON against DATA-CONTRACT v1.7 Appendix C before anything else: the app refuses N ≠ 6, the old 12-byte temperature packet and any temperature packet that is not 26 bytes with count 6, by design.
- **Also check with the real boards (added in S7):**
  - **Step detection.** In one normal-gait trial, count the volunteer's steps by hand (per foot) and compare with the app's count of walking steps. These keys are provisional: `steps.contactKpa`, `minStanceMs` and `maxStanceMs`, `steps.mergeGapMs` (120 ms, added in S9, BACKLOG 51) and the walking gate `motion.*`. Adjust `thresholds.json` if the counts disagree. Kept after S9's fix (user decision 2026-10-25): a real foot with a weak midfoot is the case the fix targets, and only a hand count shows it works. Also note how many stances are rejected as too short (in the S7 simulator run, 16 of 43 right-foot stances were blips around `contactKpa`).
  - **Peak hold** (`pressure.peakHoldMs` 2500, provisional, user decision 2026-10-24). In the same trial, check that `PRESSURE_WATCH` / `PRESSURE_PEAK` hold steadily through a walk rather than ending and restarting between steps (one alert per walk, not one per stride), and that they end within a few seconds of stopping. Adjust it in `thresholds.json` if not.
  - **Walking gate statistic** (BACKLOG 42, user decision 2026-10-24). Record the gate statistic (mean |‖a‖ − 1 g| over `motion.walkingWindowMs`) in the standing calibration and in each normal-gait trial, and adjust `motion.walkingAccelG` in `thresholds.json` if standing and walking do not sit clearly on either side of it.
  - **How often `PRESSURE_PTI` and `LOAD_CONCENTRATION` fire** during the normal-gait trials (from each session's `alerts.csv`). Both use provisional readings (BACKLOG 31); frequent firing on healthy volunteers' normal gait means the values need review before the study. `asymmetry.concentrationPct` (40 %) was set for 6 sensors, and since S11 it divides by 6 zones again (BACKLOG 64 resolved by design). Still record the per-step top-zone share in the normal-gait trials: 40 % is provisional for the real thin-film FSRs. The same goes for `steps.contactKpa` (a sum over 6 zones) and the `gait.*` shares (BACKLOG 65).
  - **Rule-based gait classes** (added in S8A, user decision 2026-10-25). For each of the 5 gait trials, note the class the Gait tab shows (My feet › การเดิน, "(กฎพื้นฐาน)" results; the release build has no model) against the instructed gait, in a small confusion table (rows = instructed gait, columns = class shown; "no result" is a column). The `gait.*` keys in `thresholds.json` are provisional best guesses (DATA-CONTRACT §8 S8A addendum): tune them before 2026-11-12 if the table shows they misclassify. Since S11 the heel share is zone 5 and the forefoot share zones 0–3, out of 6 zones (BACKLOG 65 resolved by design; S8D's 5 + 7 out of 8 is gone). Rule-based classes are display-only estimates: they add no gait note (only Model A results do) and never change a level (rule 11). `rotated_foot` is model-only, so the rules can never show it.
  - The warm-compress step is done with the session screen open, so its `TEMP_DELTA` lands in that session's `alerts.csv` (`docs/STUDY-CAPTURE.md`).
- **Clear the test data before the first study session (added in S6B).** On the study phone, Research capture → **4 · App database (test data)** → *Clear app database (test data)* (2 confirmations; see `docs/STUDY-CAPTURE.md`). It deletes untagged alerts, temperature readings, daily summaries, foot checks and foot photos; it never deletes capture-tagged alerts, capture session folders or the export folder. Then restart the app and confirm on Researcher › Diagnostics (S8B) that "alerts N" equals "capture-tagged N".
- **Done when:** the user is confident to run the study once the IRB approves it.

#### SR checklist (collected in S10 from reports 037–040 and the BACKLOG)

Every item that an earlier session sent to SR, in study-day order. Real
boards unless noted; record each result in the SR report.

1. **First real-board connection** (037, BACKLOG 67): Researcher ›
   Diagnostics shows `N 6 · temperature v2, 6 sites · rejects 0` for each
   foot; otherwise stop and compare against DATA-CONTRACT v1.7 Appendix C.
   Also "missing at start" 0 after a few reconnects: the real firmware
   restarts `seq` at 0 on START (BACKLOG 19).
2. **Kit and sound** (040 item 4, STUDY-CAPTURE step 0): notification
   volume up, not only the ringer; one test foot alert heard at the
   volunteer's volume, outside a capture. A second alert for the same foot
   within 2 min is silent by design (BACKLOG 76, S10).
3. **Baseline standing still** (040; S11-2 checkpoint item 6, report
   045): with a person standing on the real insoles, the Researcher
   "บันทึกค่ายืนนิ่ง 30 วินาที" recording is accepted; refused as "moved" when the person
   shifts, and on a disconnect. If refused standing still, record the
   walking-gate statistic and tune `motion.walkingAccelG`.
4. **Trial 00 in a rehearsal** (040): Saved shows "Baseline … OK" with
   1495–1501 samples per foot.
5. **Step hand count** (037, BACKLOG 51, 65): one normal-gait trial, steps
   counted by hand per foot vs the app; checks `steps.contactKpa`
   (6 zones), `minStanceMs`/`maxStanceMs` and `mergeGapMs` (120); note
   the too-short stances.
6. **Peak hold** (`pressure.peakHoldMs` 2500): one PEAK/WATCH per walk,
   ending within a few seconds of stopping.
7. **Walking gate statistic** (BACKLOG 42): in the standing calibration
   and each normal-gait trial; adjust `motion.walkingAccelG` if needed.
8. **PTI / concentration firing rate** (BACKLOG 31): from each
   session's `alerts.csv`; top-zone share per step over 6 zones (40 % was
   set for 6 sensors; BACKLOG 64 resolved by S11); confirm
   `asymmetry.concentrationPct` before the study.
9. **Gait confusion table** (BACKLOG 49): class shown vs instructed
   gait for the 5 trials; tune `gait.*` (heel = zone 5, forefoot = 0–3 of
   6 again; BACKLOG 65 resolved by S11).
10. **Pressure thresholds and FSR curve** (BACKLOG 4, 12): note real peak
    kPa at heel strike and any raw ADC ≥ 3000; 75/200 kPa stay as agreed
    unless the user decides otherwise.
11. **Warm compress** with the session screen open: `TEMP_DELTA` lands in
    that session's `alerts.csv` (STUDY-CAPTURE).
12. **30-minute unplugged run** at ≥ 60 % battery (040 items 1 and 5,
    BACKLOG 45, 52, 72): gaps, steps, smoothness, battery; resets with the
    screen off; a foot alert after 1, 5 and 15 min of screen off; the
    auto-reconnect scanning cost with one board off for a long time.
13. **Medical text** (BACKLOG 43, Appendix A): the phone shows the draft
    text of the frozen build 1.0.0+9. The medical expert's feedback is not
    put into the app (user, 2026-12-05): it goes into the thesis as future
    work, and the study records that volunteers saw the draft text.
14. **Thai text on the Samsung font** (S10): Home, one alert detail with
    site names and My feet show no boxes or missing glyphs.
15. **Export** after every rehearsal participant and `load_capture.py
    check` on the laptop copy before the next one.
16. **Before 12 Nov:** clear the test data (Research capture › 4 · App
    database (test data)), restart, and check Diagnostics "alerts N" =
    "capture-tagged N". Install the final build with `adb install -r`
    only and record its version and SHA-256.
17. **No-battery board (S10b, report 046 §6 item 5; moved here
    2026-12-05):** a real board on USB power with no battery: Home and
    Connection show "USB", not "255%"; Research capture with a `TEST-`
    code passes the pre-check, an `SI-` code is refused with "no battery
    (USB power) …". Go back without starting.
18. **Reconnect after a long wait (BACKLOG 91, build +9; S10b checkpoint
    item 2, stopped early on 2026-12-05):** open the app with both boards
    off, switch them on more than 30 min later: both reconnect on their
    own; Diagnostics shows "scan refresh: restarting after 25 min" lines.
19. **Large text, Safe banner (S10b checkpoint item 7):** with both feet
    streaming and safe, My feet at "ใหญ่มาก" with the phone font at 1.3:
    the Safe banner has no word split ("เกินไป" whole, BACKLOG 82). Set
    the text size back afterwards.
20. **Reminder timing (S10b checkpoint item 10, BACKLOG 83):** with the
    app's battery Unrestricted, leave the app closed for a whole day and
    note when the foot-check reminder arrives against its set time.

### S8A — Gait screen
- **Do:** PAI, CoP, step count, label "estimate, not a diagnosis", animations. `GaitClassifier` interface with a rule-based implementation and a TFLite implementation in an isolate per DATA-CONTRACT §7: loads `assets/models/model_a.tflite` + `normalization.json` when present, input `[1,100,24]` (2 s window, 1 s stride, channel order §7.1, units as in S4C), outputs `gait_probs` [1,5] and `gait_embedding` [1,32]; falls back to the rules when the model is missing or confidence < 0.60. Prove the slot with a dummy model of the right shapes generated by a committed Python script (untrained weights): loads, channel order correct, inference ≤ 100 ms on the Note 10. Swapping in the real model after data collection (late Nov) must need only the two asset files. Model B stays out of scope (S7 rules give the status level).
- **Verify:** unit + golden tests · **You:** emulator + mock presets, screenshots via Dart MCP.
- **Done when:** values shown from mock data; classifier swappable without touching the screen.
- **Also (BACKLOG 42, user decision 2026-10-24; the step count depends on it):** raise the simulator's normal-walk motion so the walking-gate statistic (contract §8.3.2: mean |‖a‖ − 1 g| over `walkingWindowMs`) is on for most of each stride, aiming for a mean around 0.3 g (typical of a heel-mounted IMU). Test it with the contract's statistic (not the SD), and keep `t` / `p` / `n` working.
- **Result (report 034):** Gait tab per DESIGN-SPEC §8.3 / §8.5; `lib/gait/` with the Model A slot (`tflite_flutter` 0.12.1 in its own long-lived isolate; release slot empty, dummy only in debug/profile with `GAIT_MODEL=dummy`), rule-based fallback (provisional `gait.*` keys), gait-note source (model results only), steps in `daily_summary.steps`; simulator walk gate lowest 0.17 g / mean 0.34 g, one step per stance. Note 10 (run 2026-10-25): dummy inference median 3.1 ms / max 21 ms, real BLE 109.4 steps a minute, drop-in release proof passed; **accepted by the user 2026-10-25** (screenshots match FeetDGait, FeetDGaitToe and FeetDGaitIdle). Follow-up: the app's step detector splits a stance on a short dip, now S9's first item (BACKLOG 51).

### S8B — Connection + Settings
- **Do:** connect left/right separately, per-side status, battery, firmware, scanning/success animations · Settings: text size, sound, TARE (with confirmation; BACKLOG 21 guard), foot-check reminder time, app info · hide the debug screen.
- **Verify:** golden tests for every connection state (scanning, connected, wrong side, error) · **You:** emulator with mock connection states, screenshots via Dart MCP. (Connecting real devices unaided is checked at the S9 checkpoint.)
- **Done when:** every state renders per DESIGN-SPEC.

### S8C — Daily foot check
- **Requires:** S6A merged.
- **Do:** 4 screens per DESIGN-SPEC; Home card shown until today's check is done; camera with guide outline + self-timer; photos in the app's private folder; compare with yesterday; 3 questions; "not sure" = abnormal; abnormal result logged as an alert; in-app evening reminder; photos deletable.
- **Verify:** unit/widget/golden tests for answer logic and the Home card · **You:** emulator (its virtual camera) for the flow · **User checkpoint:** real photos on the Note 10; photos do not appear in the gallery.
- **Done when:** a full check takes about 1 minute and photos stay inside the app.

### S8D — 8 FSR + 8 NTC per foot (new, user decision 2026-10-29)
- **Requires:** S8C merged (PR #32, including the reminder fixes from its Note 10 run).
- **Why:** the real insole is final: 8 FSR + 8 NTC per foot, NTC i next to FSR i; the IRB confirmed no amendment is needed. The contract is ours to define (v1.6); the user sends it to the hardware team.
- **Contract (user decisions 2026-10-29):**
  1. Channel order, same on both feet: 0 hallux, 1 MTH1, 2 MTH2–3, 3 MTH5, 4 lateral midfoot, 5 heel centre, 6 medial arch (new), 7 lateral heel (new). Indices 0–5 keep their old meaning. Approximate positions in mm (x from the lateral edge toward medial, y from the back edge of the heel; right foot mirrored): 0 (70, 247), 1 (75, 197), 2 (48, 205), 3 (22, 197), 4 (18, 140), 5 (43, 38), 6 (59, 126), 7 (22, 82).
  2. Sensor stream: same format with N = 8 → 28-byte samples, 232-byte packets (fits MTU 247).
  3. Temperature v2, 32 bytes, every 30 s: `seq` u16, `t_ms` u32, `count` u8 (= 8), reserved u8, temp int16 × 8 (0.01 °C, −32768 = invalid), quality u8 × 8 (0 ok, 1 poor contact, 2 error). The old 12-byte packet is not kept (rejected with a named reason).
  4. DATA-CONTRACT v1.6. Model A input becomes 28 channels (8 FSR × 2 feet + 6 IMU × 2); temperature is still not a model input.
- **Split** (too big for one session; plan approved 2026-10-29):
  - **S8D-1 — data path** (30 Oct, `work/flutter-8-sensors`): contract v1.6 with a hardware appendix (Appendix C: exactly 8 calibration channels, what the app rejects, one generated hex example of each packet); `shared/sensor_layout.json`; parser and new test vectors; simulator 8 FSR + temperature v2 by default (`t` warms site 1, MTH1; `p` / `n` unchanged); DeviceManager ΔT per site for all 8 sites (rule 4); storage schema v2 (additive); AlertEngine: `TEMP_DELTA` over the 8 site pairs, one alert per warmer foot listing every qualifying site, peak / PTI / concentration / asymmetry over 8 zones (the 40 % share unchanged, flagged for SR); rule-based gait and CoP zone mapping; research capture schema 2, `load_capture.py` (old 6-FSR files still load), export; Model A slot `[1,100,28]` with a regenerated dummy and drop-in check; mechanical UI fallout (maps get 8 dots; the Temperature tab keeps its widgets on the two sites with the largest difference until S8D-2); Diagnostics shows N, temperature format and rejects. The web app stays frozen: the report says whether its fallback can still capture and what is lost.
  - **S8D-2 — UI** (31 Oct, `work/flutter-8-sensors-ui`, requires S8D-1 merged): the Temperature tab for 8 sites (layout A, user decision 2026-10-29: both feet with 8 site dots, the 3 sites with the largest difference, one chart line = the largest difference of the 8 sites, details table × 8), the alert-detail temperature map with every qualifying site, dot sizes at 8 zones, zone names in all copy (Appendix A), DESIGN-SPEC, FLUTTER-PLAN, `mobile/CLAUDE.md`, BACKLOG.
- **Zone names (user decision 2026-10-29, draft for the medical review):** 0 "นิ้วหัวแม่เท้า", 1 "โคนนิ้วหัวแม่เท้า", 2 "กลางหน้าเท้า", 3 "โคนนิ้วก้อย", 4 "ขอบเท้าด้านนอก", 5 "กลางส้นเท้า" (renamed), 6 "อุ้งเท้า", 7 "ส้นเท้าด้านนอก". The heel group for the gait rules and the heel-walking note is 5 + 7.
- **`TEMP_DELTA` (user decision 2026-10-29):** rule 6 stays per site (the same site above `deltaC` on 2 consecutive reading pairs). One alert per warmer foot names the site with the largest difference; its details list every qualifying site with its difference and time, `alerts.csv` has a `temp_sites` column, and a site that qualifies on that foot during the 30-minute suppression is added to the open alert's details.
- **Verify:** analyze/test, goldens, `node shared/test_vectors/generate.mjs --check`, `pio test -e native`, `load_capture.py --selftest` (schema 1 and 2), emulator + Dart MCP screenshots, `spec-reviewer`.
- **Note 10 checkpoint (end of S8D-1, user):** both simulator boards on 8 + 8: connect, Diagnostics shows N = 8 and temperature v2 with 0 rejects, a 5-minute stream with no gaps, a `TEMP_DELTA` alert from `t`, a short capture → export → load.
- **Done when:** both feet stream 8 + 8 on the phone with every rule and capture working, and S8D-2's screens show 8 sites per DESIGN-SPEC.

### S9 — Integration + APK
- **Split (plan approved 2026-11-01):** **S9-1** code (`work/flutter-integration`, report 039): the decisions below, BACKLOG 51, preprocessing, alert notifications. **S9-2** Note 10 checkpoint + release APK (`work/flutter-integration-2`, after S9-1 is merged, report 040). If the preprocessing UI slips, it moves to the start of S9-2.
- **STEP 0 (2026-11-01): the evening reminder is not an app bug.** On the Note 10 the 31 Oct reminder (set for 16:22) was delivered by Android at 16:32:29, inside the inexact 1 h window (BACKLOG 62), and posted at 16:32:59; it stayed in the tray unseen. The phone was on vibrate with the screen off. `allowNoti=false` in `dumpsys notification` is printed for every app on this One UI build and is not the app's switch (report 037 corrected). Details in report 039.
- **User additions (2026-11-01):**
  1. **One phone only (BACKLOG 63, decided 2026-10-31).** The Note 10 is the only capture device; there is no laptop fallback and the web app is retired as one (its code stays untouched). Export after every participant and run `load_capture.py check` before the next one; if the phone fails mid-session, stop and reschedule that participant inside the IRB window (1–30 Nov); bring a charged phone, a power bank and a spare USB cable on study days (`docs/STUDY-CAPTURE.md`, `docs/STUDY-FALLBACK.md`).
  2. **Model A preprocessing "ทางเอ"** (decided 2026-10-25, proposal doc 03 §3.5), the same in the app and in training: (i) subtract each subject's personal baseline from the 30 s quiet-standing calibration recorded before the trials; (ii) Min-Max to 0–1 with min/max from the training subjects only (per LOSO fold), shipped in `normalization.json`. Build a Python reference in `tools/model/` and the Dart path, checked against shared test vectors so both give identical numbers; a researcher action "บันทึกค่ายืนนิ่ง 30 วินาที" that stores the baseline per insole; without a baseline Model A is not used (rules only, with the reason on the Gait screen). **Decisions (2026-11-01):** baseline on all 28 channels; the statistic is the median; no clipping after Min-Max (the same in training). No model has been trained yet, so the `normalization.json` format change (z-score → baseline + Min-Max) breaks nothing.
  3. **Alert notifications** (system notifications) for patient-visible foot alerts. **Decisions (2026-11-01):** only `TEMP_DELTA`, `PRESSURE_PEAK`, `PRESSURE_PTI` and `LOAD_CONCENTRATION` notify; no system notification while a research capture is open (alerts are still stored, tagged and shown on the session screen); a tap opens that alert's detail, Back goes to the Alerts list; two new channels ("แจ้งเตือนเรื่องเท้า", with and without sound) picked by the "เสียงแจ้งเตือน" setting; posted even while the app is on screen. The release-resource check (BACKLOG 61) covers the new icon. **v1 scope stays: no foreground service.** S9-2 measures what arrives with the screen off, recorded in BACKLOG and FLUTTER-PLAN as a stated limitation for the thesis.
  4. Reminder lateness (BACKLOG 62) stays for S10; no exact-alarm permission now.
  5. BACKLOG 51's fix merges stances across a short dip (`steps.mergeGapMs` ≤ 150 ms, value from the replay).
  6. The My feet check uses the S8D-2 UI (8-site Temperature tab), not the old site cards. The 30-minute run uses the fixed step detector.
  7. **Hardware for the S9-2 checkpoint:** both simulator boards on 8 + 8 (left on the laptop for `t` / `p` commands, right on a USB charger; the by-id CP2102 port only), the Note 10 on USB, installed with `adb install -r` only.
  8. **Notification permission (BACKLOG 73, decided 2026-11-02):** also asked once the first time both insoles connect; the "ตรวจเท้า" and reminder asks stay; never during a research capture. Done in S9-1 (PR #35).
  9. **Baselines (BACKLOG 74, decided 2026-11-02): both, with one code path.** Training and evaluation use capture trial 00 (the 30 s standing calibration, proposal doc 03); live use in the app uses the Researcher "บันทึกค่ายืนนิ่ง 30 วินาที" recording. Both go through the same baseline function (median, same window, same rejection rules) in Dart and in `tools/model/preprocess.py`; a test feeds a trial-00 fixture through both paths and gets identical baselines. Written into DATA-CONTRACT §7 and STUDY-CAPTURE. **Done in S9-2** (report 040; decisions 2026-11-02: the window is the first `baselineSeconds` × 50 samples, a sample marked invalid fails, training uses the newest valid trial-00 attempt that passes, and the capture Saved screen shows trial 00's result right after it is saved).
- **First, before anything else in S9: one step per stance (BACKLOG 51, user decision 2026-10-25, must be done before SR).**
  - **Problem:** the app's `StepDetector` (`mobile/lib/rules/step_detector.dart`) must not split one stance when the summed kPa dips briefly below `steps.contactKpa`.
  - **Fix:** add hysteresis, or merge stances separated by a short dip.
  - **Keys:** the fix uses new provisional keys in the `steps` block of `thresholds.json`.
    - Keep both copies byte-identical.
    - Add the keys to the DATA-CONTRACT §8 addendum, next to the step definition.
    - `version` stays 1.
  - **Tests replay the pre-fix simulator walk:** `synth.cpp` before `2e2a326`, which has midfoot channel `{0.40, 0.40, 860}` and a midfoot peak of about 18 kPa. Each walk is replayed at TARE offsets 12 and 19, the two boards' offsets. The tests expect:
    - one step per stance;
    - every stance between `minStanceMs` and `maxStanceMs`;
    - the two feet's mean-stance PAI below `gait.stanceAsymmetryPct` / 2, so the rules read that walk as normal, not antalgic.
  - **Must not change:**
    - the current simulator walk, the existing step-detector tests and the alert rules that use steps;
    - two real steps separated by a genuine swing must still count as two steps.
  - If merging delays a step's end, the delay is at most the merge window; state it in the contract addendum.
  - Do this before the 30-minute run, so the run uses the fixed detector.
- **Do:** integration checklist; 30 minutes with 2 boards on the phone (simulator boards; real boards are SR); battery and smoothness; reduce-motion; release APK. **User checkpoint** also covers: press sensors and watch the right dots change, warm one temperature sensor and watch ΔT, connect both insoles unaided.
- **DEVICE_LOST check (added in S6B):** with both boards streaming, power off one board for more than 5 minutes (`alerts.deviceLostAfterMin`). `DEVICE_LOST` is raised for that foot, appears on the Alerts list, and its card opens the right detail (`เรื่องอุปกรณ์`, "เชื่อมต่อได้ครั้งล่าสุด", "เชื่อมต่ออีกครั้ง" → Connection).
- **Auto-reconnect check (added after S6B, BACKLOG 45, before SR):** keep both serial loggers running. While both boards stream, reset one board (EN button) twice: once with the phone screen on, and once with the screen off and the app in the background. Each time, record the time from the reset to streaming again, from the board's log and Researcher › Diagnostics (its Reconnects card and event log, S8B). Expected: it reconnects well within `alerts.deviceLostAfterMin` and raises no DEVICE_LOST. If it does not reconnect, find why (BACKLOG 45) and fix it before SR.
- **My feet check (added in S6B part 2, user request 2026-10-25):** with both simulator boards streaming over real BLE, open My feet › "แรงกด" and › "อุณหภูมิ", then send `p` (pressure) and `t` (temperature) on the boards' serial consoles. Confirm that the banner, the detail figures (peak while walking, PTI, single point), the site cards and the chart behave as in the S6B part 2 mock run (report 033): Be careful with "ดูสิ่งที่ควรทำ" opening the newest alert, Rest only after 2 readings above the threshold, the chart's line and end dot. Then power off one board for a few minutes: the chart shows "ขาดข้อมูล / ตั้งแต่ HH:mm" with no line after it, the Temperature banner turns to "เทียบความอุ่นไม่ได้", and the line goes on (with a closed gap) once the board streams again.
- **Done when:** the APK works for 30 minutes with no serious issues.

### S10 — Wrap-up
- **Do:** fix leftover bugs; update `mobile/CLAUDE.md`, `docs/PROGRESS.md`, `docs/BACKLOG.md`; screenshots of every screen in `docs/screenshots/`.
- **Done when:** docs match the code.
- **Scope (user decision 2026-11-02, report 041):** only group A before SR (what a volunteer sees or hears, or what affects capture, alerts or the study day): BACKLOG 76 (one sound per cause), 56 (app name, launcher and notification icons), 54 (Home foot tiles at large text), 46/60/69 (Thai line breaks on volunteer-facing text), 62 closed; docs, the SR checklist, release 1.0.0+6. Everything else is marked "after study" in BACKLOG; the screenshots of every screen are after the study (thesis).

### S11 — 6 sites per foot (new, user decision 2026-11-25)
- **Requires:** S10 (#37), SR-1 (#38) and FW-1 step a (#39) merged.
- **Why:** each foot has 6 sites, the v1.6 indexes 0–5 with their meaning (0 hallux, 1 MTH1, 2 MTH2–3, 3 MTH5, 4 lateral midfoot, 5 heel centre); a pressure sensor (a thin-film FSR since 2026-12-02) and an NTC at each, NTC i next to FSR i. The v1.6 medial arch (6) and lateral heel (7) are dropped. The insoles keep their 8 pressure sensors; the firmware reads 6. Matches proposal doc 03's 24 model channels and 6 pressure sensors. Not a revert to before S8D: the S8C–S10 work stays.
- **Contract (DATA-CONTRACT v1.7):** sensor packet 200 bytes at N = 6; temperature v2 generalized to `8 + 3 × count` bytes, count 6 = 26 bytes, checked length (the 12-byte v1 packet first), then count, then quality; calibration JSON exactly 6 channels; Model A `[1, 100, 24]`, `model_input.json` version 3; capture schema 3. Appendix C rewritten for the hardware team (moved into S11-1 from S11-2).
- **Stored data:** no drift schema change (v3). The `site6_*`/`site7_*` columns stay and are no longer written. Old 14-value baselines count as "record again" and are never deleted. The ids `medialArch`/`lateralHeel` stay in `sensor_layout.json` `retired`, only to name v1.6 alerts and days; no map draws them.
- **Split (plan approved 2026-11-25):**
  - **S11-1 — data path** (`work/six-sites`, report 044): contract v1.7, `shared/`, test vectors, app data path, retired names, capture schema 3, `load_capture.py` (schemas 1–3), `preprocess.py`, dummy model; simulator (`left`/`right` at 6, `fsr8` build check) and FW-1 at 6 (mux map still a placeholder; avoid both halves of a bridged pair, report 043); `sim_check.py`, `compare.py`, `cal_trial.py`; goldens; the simulator boards reflashed (with the user's OK) and checked live.
  - **S11-2 — UI, docs, release** (`work/six-sites-ui`, report 045): dot sizes (pressure 8/11/14, ring +7; temperature 10/14 if they fit at 260–400 px, else 8/12), Temperature tab for 6 sites, copy and Thai joiners for the retired names, DESIGN-SPEC, BACKLOG, PROGRESS, `mobile/CLAUDE.md`, SESSIONS status rows; release **1.0.0+7**.
- **Note 10 checkpoint (end of S11-2, user; the S10 phone checks move here):** (1) record Storage counts and `firstInstallTime`, `adb install -r` only, everything still there; (2) both simulator boards: Diagnostics `N 6 · temperature v2, 6 sites · rejects 0`; (3) 5 min with 0 gaps; (4) `t` gives a TEMP_DELTA at a site; (5) old 8-site alerts show retired Thai names, no raw ids, no dot for site 6/7; (6) the old baseline shows "record again", a new 30 s recording is accepted; (7) TEST capture → export → `load_capture.py check` PASS, schema 3, 24 channels; (8) My feet shows 6 dots per foot on the Samsung font; (9) the notification header shows "SmartInsole" with the footprints small icon, and the round header icon is not the Flutter logo after a launcher refresh; (10) a second foot notification for the same foot within 2 min is silent but in the tray; (11) Thai site names and joined phrases are whole, with no boxes, in the Samsung font.
- **Done when:** both feet stream 6 + 6 on the phone with every rule and capture working, and the screens show 6 sites per DESIGN-SPEC.

### S10b — Expert text fixes (after S11)
- **Requires:** S11 merged; the medical expert's feedback on the draft copy (DESIGN-SPEC Appendix A).
- **Do:**
  - apply the reviewed wording to the app's copy and Appendix A; reapply the Thai word joiners to any edited phrase with `keepTogether` (S10, `mobile/CLAUDE.md`) and extend the line-break test to it;
  - **no-battery boards (report 043, contract v1.6 addendum 2):** when `battery_pct` is 255 (`battery_mv` 0, external power), show "USB" instead of a percentage wherever the battery is shown, and refuse to start an `SI-` research capture on such a board (`TEST-` captures stay allowed), with the reason on the pre-check;
  - **BACKLOG 80 (board binding):** the user's decision on how the first connect picks the study's own board (procedure, `device_id` on Connection/readiness, or an expected `device_id` per foot);
  - **from the expert-review recordings (2026-12-02):** BACKLOG 85 (the FOOT_CHECK_FINDING title leaves "ดู" alone), 86 (a finding without photos must not mention photos or offer "ดูรูปที่บันทึกไว้"), 87 (PTI measured value must not display equal to the threshold);
  - **from the S11-2 checkpoint (report 045):** BACKLOG 82 (Safe banner lines through `keepTogether`), BACKLOG 83 (check that a reminder fires on time on the Note 10 when the app has not been opened that day), and the pressure dots at 7 / 10 / 12 with the trigger ring at + 5, every trigger ring painted beneath all dots (DESIGN-SPEC decision 36, user 2026-12-02); the no-data / not-recorded dots and the top-3 row dots scaled in the same proportion, or kept at their current size if that is too small to read on the Note 10 (Claude's call), with before/after Note 10 screenshots in the S10b report;
  - **pressure sensors are now round thin-film FSRs, a generic FSR 402-style part from a local shop, not Interlink (user, 2026-12-02):** replace the "Velostat" wording in the living docs and code comments (DATA-CONTRACT incl. Appendix C, BLE-INTERFACE, FLUTTER-PLAN, DESIGN-SPEC, SESSIONS, BACKLOG, PROGRESS, `shared/sensor_layout.json` together with `mobile/lib/config/foot_layout.dart`, `ble_protocol.dart`, `firmware/insole/` comments, `tools/calibration/cal_trial.py`); reports 043–045 stay as written (history). Keep `appendix_c_test.dart` passing;
  - **FSR range check (report section):** the FSR 402 datasheet is only a first estimate (the part is generic; first estimate 20 N on Ø 12.7 mm ≈ 158 kPa, below `alertKpa` 200). For our circuit (pull-down from the hardware team, 1 kΩ until told otherwise; C3 ADC about 2.45 V usable; option B, report 043 §3) give the voltage and ADC counts at 10, 75, 200 and 400 kPa; compare a smaller-area FSR (e.g. FSR 400) and other pull-down values; say whether DATA-CONTRACT §5.1's `a·R^b` fits an FSR 402 curve. Then the bench result (report 043 §8, FW-1 next steps) replaces the estimate. No threshold change without the user;
  - release **1.0.0+8** (S11 is +7), `tool/check_release_resources.sh`, short Note 10 check.
  - **Changed 2026-12-05 (user):** the expert text is not in S10b and no build after S10b brings it: **the app is frozen at 1.0.0+9** (final decision; the expert's feedback goes into the thesis as future work). The Note 10 checkpoint found BACKLOG 91 (a reconnect scan older than 30 min never finds a board), fixed in S10b as build **1.0.0+9** (+8 was already on the study phone). Battery 255 on the phone moves to the SR checklist (a real board on USB; the simulators never report 255).
- **Done when:** the phone shows the reviewed text, a USB-powered board reads "USB" and cannot start an `SI-` capture, and BACKLOG 80 is closed as decided.

### ML-1 — Model A training pipeline (new, user 2026-12-07)
- **Requires:** nothing in the app (frozen at 1.0.0+9; no app code, build or asset changes). Study data waits for the IRB and the insoles, so everything is tested on synthetic sessions and the TEST- rehearsal captures, which prove only that the pipeline runs.
- **Do (laptop tools in `tools/model/`):** load schema-3 sessions with `load_capture.py`; "ทางเอ" exactly as `shared/model_preprocess.json` (trial-00 baseline, then Min-Max from the training subjects of each fold, no clipping); windows of 100 with 50 % overlap; LOSO with an inner validation subject for early stopping; CNN-LSTM (TensorFlow/Keras, fixed seeds) with input `[1, 100, 24]` and the §7.2 outputs, TFLite builtins only; augmentation on training folds only (jitter, scaling, time warp, window shift; on/off); channel sets both (24) / pressure (12) / IMU (12), only the 24-channel model exported; per-subject accuracy, macro-F1, confusion matrices, comparison tables, and the app's rule-based classifier on the same windows; export `model_a.tflite` + `normalization.json` + `check.json` to `~/smartinsole-data/models/` (never committed), checked against the app's loader; a Thai README for the thesis defense.
- **Decisions (user 2026-12-07):** build fresh (the older `smartinsole-training/` code was not on the laptop); `--rehearsal-baseline` for TEST- sessions only; windows only while both feet walk (the app's condition), with the counts per class per subject reported and a sensitivity run on all windows when a class loses more than about 20 %; the first and last seconds of each trial trimmed; inner validation subject per fold, final model on all subjects for the median best epoch; rules scored on the same windows with "no result" as wrong, plus coverage and a 4-class view; rules port checked by a Python selftest from the Dart tests; 1 seed by default, 3 for the thesis tables if time allows; synthetic and rehearsal results labelled as such everywhere.
- **Done when:** the pipeline runs end to end on synthetic data (12 subjects, 5 × 3 min) and on the TEST- captures, a seed reproduces a run exactly, the export passes the loader check, a full LOSO run is timed, and the Thai README exists. Report 047.

### S12 — Battery manual check (new, user 2026-12-09; freeze reopened once)
- **Requires:** S10b merged (PR #43). The hardware team's insoles (firmware `insole_ble_v17`) report `battery_pct` 255 / 0 mV: they have no battery measurement, and +9 refuses every `SI-` capture on them.
- **Do:** capture pre-check: a foot reporting 255 reads "battery not measured (USB/255)" with a per-foot researcher confirmation, "I charged this insole's battery fully or measured it at ≥ 3.9 V just now."; with it an `SI-` capture may start, without it `SI-` stays refused; `TEST-` unchanged (tick optional, recorded if ticked); never remembered between sessions; a real 0–100 value keeps ≥ 80 % or refused. Sidecar keeps `batteryStartPct`/`batteryEndPct` as reported and adds per foot `batteryManualCheck` (true/false) + `batteryManualCheckUnixMs`; `session.json` notes it too. Home / Connection keep "USB"; BATTERY_LOW never fires for 255. `load_capture.py check`: INFO "battery checked manually (L/R)", never a FAIL; new fixture `shared/capture_fixture/schema3_manual_battery/`. STUDY-CAPTURE: charge fully or measure ≥ 3.9 V before each participant, a battery log outside the app, and the tick must match a log line. Release **1.0.0+10**, then re-frozen.
- **Decisions (user 2026-12-09):** branch from `main` after PR #43; tick optional and recorded for `TEST-`; `batteryManualCheck: false` written explicitly; Note 10 check with an `SI-` code only up to Start becoming enabled (never pressed), the real capture check with `TEST-`; battery log columns: subject code, time, method, left/right voltage if measured, who checked.
- **Done when:** the tests above pass, `load_capture.py --selftest` passes, +10 is installed on the Note 10 and its checkpoint passes. Report 048.

### ML-2 — Model A on the study data, interim N=10 (new, user 2026-12-10)
- **Requires:** ML-1. The RAW export and the QC'd copy of the first ten study sessions (app 1.0.0+10), extracted read-only under `~/smartinsole-data/`. No app, phone or board actions.
- **Do:** Step 0 verification of both exports; clean_v2 (`make_clean_v2.py`: whole-trial masks over the approved ranges, fsr5 ceiling restored from RAW with a clipped flag); per-subject baseline (`baseline_v2.py`: the app's rule first, the approved fallback when it refuses); windows with per-window channel masks (`dataset_v2.py`); frozen-config LOSO (`train_ml2.py`): primary 12 FSR + masks, left-IMU ablation, masks-only shortcut check, sensitivity runs (R fsr0 masked, in-toeing excluded, ≤ 2-packet interpolation, no gate); export with a fixed IMU-zeroing first layer and an IMU-invariance check; temperature descriptives; hardware fault list.
- **Decisions (user 2026-12-10):** decisions 1–9 of the brief; amendments 1–4 (mask ranges, rotated_foot in/out split and in-toeing sensitivity run, neutral fill after augmentation, masks = 1 in the deployable wrapper); G0 fallback baseline rule; G1: every baseline accepted, R fsr0 kept with a masked sensitivity run; sensitivity runs reported separately with no choice made from them. Interim numbers stay in `~/smartinsole-data/ml2/`; the repo carries code, checks, decisions and the frozen-config hash only.
- **Done when:** gates G0–G2 passed or ruled on, every variant × seed run from the frozen config, the export passes `verify_export.py --imu-invariant`, the local report is labelled interim N=10 throughout, and report 049 is written. At final N: re-run unchanged (BACKLOG 99).
- **v2 (user 2026-12-10, report 050):** walking gate dropped (failed its pre-registered 80 % criterion; no-gate results had been seen); one dev round on the first ten (`v2_base` vs `v2_rel`, 2-point rule) chose `v2_rel`, frozen with fixed epochs; primary = train on the first ten, test on participants 11+; secondary = LOSO on all N (disclosed); in-toeing trials excluded, out-toeing only from participant 11. The export is checked against the training pipeline on real windows (`verify_ml2_real.py`); the final run is `final_ml2.py final`, against pinned config and lock hashes.

---

## 4. If a session fails
- Do not start any session whose "Requires" depends on it.
- Open `S<ID>-fix` and do all 4 steps.
- If stuck for more than a day, the user brings it back to Claude chat to re-plan.

### S13 — Frozen ML-2 v2 model in the app (new, user 2026-12-10; freeze reopened)
- **Requires:** PR #45 and #46 merged (main a4cc1d5), the tag `ml2-v2-frozen`. App +10 could not take a baseline on the study insoles (BACKLOG 97) and fed masks = 1 (BACKLOG 97), and its step detector misses real walking (BACKLOG 96).
- **Do:** baseline = training's fallback rule (IMU gate only for a foot with a working IMU); live per-window FSR validity masks as training (`fsr_validity.dart`, `app_s13.py`), > 3 masked on a foot → "เซนเซอร์ใช้งานได้ไม่พอ"; a mask-aware re-export of the frozen core weights in new files (`model_input_v4.json`, `export_ml2_masked.py`); relative-pressure wrapper and normalisation unchanged; a Dart harness on the dev RAW sessions checked by `verify_ml2_real.py`; build **1.0.1+11**; deviation line in STUDY-CAPTURE.
- **Constraints:** recording unchanged; no file hashed by the frozen v2 config edited; no subject codes or study numbers in the repo.
- **Decisions (user 2026-12-10):** re-export (option 2) for app deployment only, thesis results from the tag; trigger = any window with both feet touched (any sample above `contactKpa`); live dead-channel rule (option 1), reported with toe walking separately, not tuned.
- **Done when:** app inputs equal training's and outputs within 1e-5 with the same class on every dev window whose masks agree (all-valid and masked separately); app baseline accepted 10/10 and equal to training; capture schema unchanged; `final_ml2.py check` passes at the tag; the Note 10 checklist (report 051 §7) passes. Report 051.

### S14 — Pressure map by load share, display only (new, user 2026-12-14; freeze reopened)
- **Requires:** S13 (PR #47's branch).
- **Do:** map colours = each site's share of its foot's load (stops 20 % and 40 %); red only for a site with an active pressure alert; kPa table labelled approximate and not calibrated; banner, caption, list and map agree; saved-alert maps recoloured from the stored kPa; new "no result" wording; build **1.0.1+12**.
- **Constraints:** no change to model inputs, baseline, live mask rule, capture/export, step detection or alert rules; no frozen file edited.
- **Done when:** model input tensors and alerts are identical to 1.0.1+11's on the recorded sessions (`test/regression/display_only_test.dart`). Report 052. No install without the user's approval.
