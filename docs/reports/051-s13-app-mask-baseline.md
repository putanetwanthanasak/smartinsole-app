# 051 — S13: the frozen ML-2 v2 model in the app (masks, baseline, trigger)

Session S13, branch `work/s13-app-mask-baseline` from main `a4cc1d5`
(PRs #45 and #46 merged). App **1.0.1+11**, for app deployment only: all study data (participants 1–20) was collected with 1.0.0+10 (user, 2026-12-10).
The user reopened the app freeze for this session only.

**No study numbers here**, as in reports 049 and 050. That covers window
counts, agreement rates, per-channel counts and subject codes. They are in
`~/smartinsole-data/ml2/s13/s13-results.md` and the `app-check-*/`
folders next to it. Hashes and tolerances are not study results and are
given.

## 1. What this is, and what it is not

- **A re-export of the same frozen weights, for app deployment only.**
  `tools/model/export_ml2_masked.py` retrains the frozen core:
  - from the pinned config (`load_config`: config sha `1857ae8d…`, every
    frozen-file hash checked);
  - with the same seed key and fixed epochs as `export_ml2.py`.

  It then wraps the core in a mask-aware input layer. The core weights
  are byte-identical to the frozen export's (sha below).
- **Thesis results still come from the tag `ml2-v2-frozen`** (d06fccb),
  with the frozen export and `final_ml2.py`. Nothing in this pass changes
  what the final run trains, tests or reports.
- **Recording is unchanged.** No change to the capture file format,
  columns, sampling, trial flow, rotation, export, manifest or checksums
  (§5). A capture made with +11 stays compatible with +10's.
- **No frozen file is touched.** The new contract, export and scripts are
  new files. `git diff ml2-v2-frozen -- <FROZEN_FILES>` shows only main's
  known S12 change to `load_capture.py`, and `final_ml2.py check` passes
  at the tag (§5).

## 2. Decisions (user, 2026-12-10)

1. **Masks: re-export (option 2).**
   - Every frozen file stays as it is; the new export, contract and script
     are new files.
   - Prove that the core weights are byte-identical, and that the new
     tflite matches training on all dev windows, with all-valid and masked
     windows reported separately.
   - A masked channel is filled with the training neutral value.
   - A foot with more than 3 masked FSR shows "not enough sensors".
2. **Run trigger: any clean window with both feet loaded.** The step
   detector no longer decides when the model runs.
   - Follow-up (same day): "loaded" means at least one sample in the window
     whose summed valid kPa on that foot is above `steps.contactKpa`.
   - The dead-channel rule keeps the median definition.
3. **Dead channels: option 1.**
   - A live rule, with agreement reported and toe walking reported
     separately.
   - Measure how often it masks the heel when clean_v2 did not.
   - The rule is not tuned.
4. **Plan approval additions.**
   - Report how the app baseline differs from `baseline_v2.json` (§4.2).
   - Note the posture limitation (§6).
   - Confirm the ADC ≥ 3900 rule catches the stuck left channel (§4.3).

## 3. What changed

### 3.1 Contract and export (new files)

- **`shared/model_input_v4.json`** (sha `ecd6baed…`).
  - The 24 version-3 channels in the same order, then 12 validity masks:
    tensor `[1, 100, 36]`.
  - The `validity` block holds every mask-rule parameter; no number is
    inlined in Dart.
  - `shared/model_input.json` (v3) is frozen and unchanged. The app's
    asset copy is `mobile/assets/config/model_input_v4.json`; a test keeps
    it byte-identical.
- **`shared/model_preprocess_v2.json`.**
  - `baselineRule` `"training-fallback"`, `baselineMinRows` 500,
    `baselineSeconds` 30.
  - The v1 file stays for the frozen Python reference.
- **`tools/model/export_ml2_masked.py`.** The wrapper uses builtin ops
  only:
  - `x_f = x·m + neutral·(1−m)`;
  - relative pressure from valid channels only;
  - `rel_f` filled the same way.

  It reads no IMU input. Output:
  `~/smartinsole-data/models/STUDY-v2-dev-N10-ml2-masked-export-20261210-104926/`.

| item | SHA-256 |
|---|---|
| frozen export `model_a.tflite` (reproduced byte-identical) | `618d7c4c312fe743d30d2509b29163369ab3afd8ae43fbfb0587bc94511dd8c6` |
| core weights (frozen = re-export) | `0ede23dd3a8221789c264edff299a7f1eee7d7f2569f3c31087a2a8b1e4e4552` |
| masked `model_a.tflite` | `85568dda1f58e6bd85391263b86a7490b4ad44bc24525a5a50e28c31e4d86900` |
| `export_ml2_masked.py` at export time | `c04dc1b56289e6171a2cdd20682e5ae4f5a3b3e4fa9e7300678de05a6d7e1117` |
| `model_input_v4.json` at export time | `ecd6baed5ad049aab13897d052495775a9af23a05cc8272df05bc5278c5a943d` |

### 3.2 App

- **Validity masks.** New file `lib/gait/fsr_validity.dart`; its Python
  mirror is `tools/model/app_s13.py`. Rules:
  - `ceiling`: left ADC ≥ 3900, right heel ≥ 3895; clean_v2 restores the
    fsr5 cells as data.
  - `saturatedKpa`.
  - `nearFault`: ±17 samples.
  - `excursion`.
  - `deadChannel`.
  - `noBaseline`: a channel whose baseline has no value.

  A channel is masked for a window if any of its samples is flagged. The
  window ends 17 paired rows (the lookahead) before the newest row, so it
  sees the same neighbours as offline.
  `shared/test_vectors/fsr_validity/` is matched by both languages.
- **Baseline.** `lib/gait/baseline_window.dart` now uses the training
  fallback rule (`baseline_v2.fallback_foot`), decided at the end of the
  recording.
  - The IMU counts as working if any accel value is non-zero; only then
    are moving rows dropped. The right insole has no IMU.
  - Rows dropped: invalid, calibrating, and summed valid load ≤
    `contactKpa`.
  - Per channel: the median of the valid values, or none.
  - Accepted with ≥ 500 kept rows; otherwise `tooFewRows`.

  The old `moved`, `notLoaded`, `tooShort`, `reconnected` and
  `lostPackets` failures are gone. Trial 00 uses the same function and
  stays display-only.
- **Preprocess.** `normalizeWindow` writes 36 floats per row. A masked
  channel, or one with no baseline value, is written as 0; the wrapper
  replaces it.
- **Run trigger** (`gait_estimator.dart`). The model runs each stride when
  all of these hold:
  - a model is ready;
  - both baselines exist and both feet are usable;
  - a window exists;
  - each foot touched (any sample above `contactKpa`).

  A window with more than 3 masked FSR on a foot gives
  `GaitUnavailable.notEnoughSensors`, never a guess. The rules still need
  `walkingNow`. Low confidence still falls back to the rules.
- **UI.** The Gait tab shows "เซนเซอร์ใช้งานได้ไม่พอ" / "บางจุดของแผ่นรองเท้า
  อ่านค่าไม่ได้ จึงยังไม่ประเมินท่าเดิน · Not enough sensors" (key
  `gait-not-enough-sensors`, pause icon). Golden:
  `gait_not_enough_sensors_{100,200}`. "อ่านค่าไม่ได้" and "ท่าเดิน" are
  kept together (`thaiWords` and the line-break test).
- **Baseline failure copy.** "ยืนนิ่งบนแผ่นรองเท้าได้ไม่พอ · Too few samples
  standing on the insole" on Researcher. On capture: "fewer than 500
  samples standing on it". The goldens `baseline_failed_100`,
  `capture_baseline_failed` and `capture_baseline_ok` were regenerated and
  reviewed.
- **Storage.** `baseline_repository.dart` stores a nullable value per
  channel (JSON `null`). This is the app's own baseline table, not a
  capture file.
- **Version.** `pubspec.yaml` is at 1.0.1+11. The dummy model
  (`make_dummy_model.py`) is now 36 wide.

### 3.3 Verification tools

- **`tools/model/verify_ml2_real.py`** gains three modes:
  - `--dump-windows` lists every training window position;
  - `--app-inputs` and `--masked-export` compare the app's inputs and the
    new tflite with training on every window. The tolerance is `APP_TOL`
    1e-5.

  This file is not frozen.
- **`mobile/tool/s13_dump_test.dart`** is the harness. It feeds RAW dev
  sessions through the app's own Dart classes (`pairFeet`, validity,
  `FootBaselineWindow`, `normalizeWindow`, the window builder). It is run
  with `--dart-define=S13_DIR/S13_RAW/S13_EXPORT`, and its output goes
  only to `~/smartinsole-data/ml2/s13/`.

## 4. Results (numbers local)

### 4.1 App versus training on all dev windows

`app-check-final/check.md`: **PASS**.

- The retrained core weights equal the masked export's.
- Normalised values equal the pipeline's exactly on unmasked channels.
- Where the app's masks equal training's, outputs are within 1e-5 and
  give the same class on 100 % of windows. This holds for all-valid and
  masked windows separately; max diff 1.91e-6 and 1.19e-6.
- Some windows have app masks that differ from training's. There the
  input differs by design, and class agreement is lower (count and rate
  are local). Two causes account for every differing cell:
  - Masks only training has:
    - whole-trial masks clean_v2 took from ranges the user approved after
      seeing whole trials (not reproducible live);
    - channels with no baseline value in training.
  - Masks only the app has: the live dead-channel rule.
  - QC-derived masks agree cell for cell; there are no QC-only
    differences.
- Without the dead-channel rule, both the differing windows and the
  disagreement are larger (`app-check-nodead/`). The rule stays, untuned.

### 4.2 Baseline

- The app rule accepts all 10 dev sessions from trial 00.
- It equals `baseline_v2.json` exactly on every channel where training
  has a value.
- **Difference:** a few channels have no value in training but one in
  the app. Training removed them as whole-trial masked in trial 00; the
  app cannot know about whole-trial masks. In use, those channels are
  masked by the dead-channel or other rules when they misbehave, and the
  model never reads a masked channel.

### 4.3 Stuck left channel

The ceiling rule (left ADC ≥ 3900) flags every sample of the stuck left
mid-forefoot channel in the sessions where it sat at the ceiling.

### 4.4 Toe walking and the heel

- During toe walking the heel can read 0 kPa under load, so the
  dead-channel rule sometimes masks the heel when clean_v2 did not.
- The rate is reported separately in the local file, as decided. It is a
  minority of toe-walking foot-windows, and training itself masked the
  heel in more toe-walking windows.
- Not tuned (decision 3).

### 4.5 Trigger

- Almost all training-kept windows pass the any-sample trigger.
- Those the app would not run are either too masked (> 3 on a foot) or a
  foot that never touched.
- The median definition would have skipped more walking windows. The
  mock walk in the widget tests is loaded only about half the time, which
  is why decision 2's follow-up chose any-sample.

### 4.6 On-device

On the emulator (Pixel 7 image, debug build, mock insoles, masked export
in `assets/models/`), Researcher › Diagnostics › "Gait model" reads:

- `ready (assets/models)`;
- check **PASSED**: window 0.0e+0, probs 6.0e-8, embedding 3.6e-7.

Emulator inference time is not a phone figure. The Note 10 checks are in
§7.

## 5. Verification

| check | result |
|---|---|
| `flutter analyze` | no issues |
| `flutter test` (all, incl. goldens, literal scanners, channel order, Thai breaks) | 1210 passed |
| `app_s13.py --selftest` / `--check-vectors` | PASS / PASS |
| `verify_ml2_real.py --app-inputs … --masked-export …` | PASS (§4.1) |
| `load_capture.py --selftest` | PASS |
| `capture_fixture_test.dart` (real capture code vs committed schema-3 fixtures) | unchanged, passes |
| Capture schema vs a 1.0.0+10 study capture: trial CSV headers, `session.json` keys, sidecar keys, manifest layout | identical (the only extra sidecar keys, `gait.*`, are in the +10 file because the fixture has no gait block) |
| `git diff a4cc1d5 -- mobile/lib/capture mobile/lib/storage mobile/lib/ble` | only `trial_baseline.dart` (display) and `baseline_repository.dart` (the app's baseline table) |
| `git diff ml2-v2-frozen -- <18 FROZEN_FILES>` | only `tools/capture/load_capture.py`, main's S12 change, already in the base commit |
| `final_ml2.py check` in a clean worktree at `ml2-v2-frozen` | **checks PASS** (git d06fccb, config `1857ae8d…`) |
| Release APK + `tool/check_release_resources.sh` | built, resources present |

**Release APK:**

- `smartinsole` **1.0.1+11** (versionCode 11), built with the masked
  export in `mobile/assets/models/`. Those files are gitignored, and
  `check.json` is now ignored too.
- **SHA-256 `c672ce9fad19ae166bf3a4729897455f498b64d2677b06032fd982a1355d84dd`**.
- A copy is in `~/smartinsole-data/ml2/s13/`.

Note: local `main` was stale (ebc42c6), so an early diff against it also
showed S12's `capture_session.dart`. Against the real base, a4cc1d5, that
file is unchanged.

An emulator capture end to end was not run. Two checks above stand in for
it:

- the capture fixture test runs the real capture code and compares the
  files byte for byte;
- the schema diff against a +10 study capture.

## 6. Limitations and risks (for the thesis)

1. **Posture.** The live baseline is 30 s of quiet standing on Researcher.
   Training used capture trial 00, the protocol's standing calibration.
   Same rule, possibly different stance; not measured (the study data
   has trial 00 only).
2. **Standing gets a gait label.** With the trigger no longer gated on
   walking, quiet standing with both feet loaded runs the model. Training
   saw only walking trials. The Gait tab is advice only and never a risk
   level (rule 11), but the label shown while standing means nothing.
   (New BACKLOG item 100.)
3. **The excursion ratio is inferred.** The QC README says "about 4×". A
   ratio of 5.0 is the value that reproduces the QC'd data exactly, so
   the contract records 5.0 and says so.
4. **Dead-channel masks are an approximation** of clean_v2's whole-trial
   masks (§4.1, §4.4), measured and not tuned.
5. **Stored baselines.** A baseline saved by +10 is not marked with its
   rule. +10 refused the right insole every time, so none should exist
   for the study insoles. Record a new baseline after installing +11
   anyway (checklist item 3).
6. **The frozen `preprocess.py`** still documents the old Dart rule. It is
   frozen (hashed), so it stays as it is. `model_preprocess_v2.json` and
   this report describe the app's rule.

## 7. Note 10 checklist (for the user; not run by me)

1. Install: `adb install -r` the +11 APK. Check its SHA-256 against §5
   first. Settings › About shows `1.0.1+11`.
2. Connect both study insoles; Diagnostics shows "N 6 · temperature v2,
   6 sites · rejects 0" for each foot.
3. Researcher › Diagnostics › "Gait model": `ready (assets/models)`,
   check PASSED.
4. Researcher › "บันทึกค่ายืนนิ่ง 30 วินาที": stand still on both insoles.
   Both feet are accepted, the right foot included.
5. Walk: My feet › การเดิน shows a model result with a confidence. It
   does not show "กฎพื้นฐาน" with "ยังไม่ได้บันทึกค่ายืนนิ่ง". Diagnostics'
   "now:" line says `model`.
6. Masked-sensor message: unplug or cover enough FSR on one foot that
   more than 3 read invalid (or hold one foot's FSR leads off). Walk, and
   the Gait tab shows "เซนเซอร์ใช้งานได้ไม่พอ".
7. A `TEST-` capture records and exports as before. `load_capture.py
   check` passes on it, and `session.json` shows `appVersion`
   `1.0.1+11`.

Never force-stop the app during these checks.

### 7.1 Run without insoles (2026-12-10, user request)

No insoles were available. The checklist was run over adb on two
devices; screenshots and the summary are in
`~/smartinsole-data/ml2/s13/note10/`.

- **Note 10:** the release APK (SHA-256 verified) installed with
  `install -r` over 1.0.0+10. Same signing key, so app data was kept.
- **Emulator:** a debug build of the same tree with the same model
  files. Mock insoles exist only in debug builds.

| item | result |
|---|---|
| 1 install, version | PASS on the Note 10: 1.0.1+11 |
| 3 model ready, check | PASS on the Note 10: check PASSED, 7.84 ms per inference (§7.5 asks ≤ 100 ms) |
| 4 baseline | PASS on the emulator: both mock feet accepted |
| 5 model on a walk | PARTIAL: the model ran on every stride, but on the mock walks its top probability stayed below `minConfidence`, so the tab showed the rules ("โมเดล AI ยังไม่มั่นใจพอ"). The app does not log model results to logcat; Diagnostics' run count and "now:" line are the evidence |
| 6 "not enough sensors" | NOT RUN: no mock preset has more than 3 invalid FSR on a foot. Covered by the widget test and golden only |
| 7 capture | PASS on the emulator: TEST- capture, 6/6 trials, out-toeing, `export_capture.py` PASS, schema identical to a 1.0.0+10 study capture apart from trial order (random) and empty gap lists |
| replay | N/A: the app has no CSV replay source |

Still needs real insoles: items 2, 4, 5 and 6 above.

## 8. Deviation log

`docs/STUDY-CAPTURE.md` § "Protocol deviations" now has:

> All study data (participants 1–20) was collected with app 1.0.0+10.
> App 1.0.1+11 is for app deployment only (baseline rule, validity
> masks, model trigger); its recording is unchanged.

(Corrected 2026-12-10: an earlier draft said +11 was used from
participant 11. Participants 11–20 had already been collected with +10.)

The IRB's own deviation log is the user's to update.

## 9. Docs updated

- SESSIONS: the S13 row and entry.
- BACKLOG:
  - 94: done for deployment;
  - 96 and 97: resolved in +11;
  - new item 100: standing labels.
- DATA-CONTRACT §7.1: the v4 addendum.
- DESIGN-SPEC: the copy row.
- `mobile/CLAUDE.md`: freeze section, now 1.0.1+11.
- `mobile/lib/gait/README.md`.
- `mobile/assets/models/README.md`: was "28 channels".
- STUDY-CAPTURE: the deviation.

## 10. Commands

```
# real-data check (outputs local)
cd mobile && flutter test tool/s13_dump_test.dart \
  --dart-define=S13_DIR=$HOME/smartinsole-data/ml2/s13/<new dir> \
  --dart-define=S13_RAW=$HOME/smartinsole-data/raw/Data \
  --dart-define=S13_EXPORT=<masked export dir>
# in a worktree at ml2-v2-frozen, with verify_ml2_real.py copied in (then restore it)
uv run --offline tools/model/verify_ml2_real.py --export <frozen export> \
  --masked-export <masked export> --app-inputs <dir> --out <dir>/check.md
python3 tools/model/app_s13.py --selftest --check-vectors
```
