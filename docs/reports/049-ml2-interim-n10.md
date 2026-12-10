# 049 — ML-2: Model A on the study data, interim N=10 (laptop tools)

> **Partly superseded by report 050** (user decisions of 2026-12-10 after
> this report: walking gate dropped, dev round, v2 frozen, holdout on
> participants 11+ as the primary result, the final-run lock). §2's gate
> and G2 notes and §5's re-run procedure describe the v1 config.

Session ML-2, branch `work/ml2-interim-n10`. The branch is stacked on
`work/ml1-model-a-training` (ML-1, report 047), which is not merged yet.
The plan was approved by the user on 2026-12-10 with amendments 1–4. The
user then ruled at gates G0 (baseline fallback rule) and G1 (all baselines
accepted, R fsr0 kept plus a sensitivity run). No app, phone or board
actions were taken. Local commits only.

**This report holds no study results.** By the user's decision, while
the results are interim, the repo carries code, checks, decisions and the
frozen-config hash only. It holds no per-subject, per-fold or aggregate
accuracy or F1, and no subject codes. Every number is in
`~/smartinsole-data/ml2/report-interim-N10.md`, labelled "interim N=10"
throughout.

## 1. Done

Every script lives in `tools/model/`, and every output was written under
`~/smartinsole-data/`. Only `make_clean_v2.py`, `train_ml2.py` and
`export_ml2.py` refuse an output path inside the repo. `verify_inputs`,
`baseline_v2`, `report_ml2`, `temperature_descriptive` and
`hardware_faults` write wherever `--out*` / `--run-root` points, and
their outputs hold subject codes, so never point them into the repo
(BACKLOG 99).

| script | what it does | check |
|---|---|---|
| `verify_inputs.py` | Step 0. Compares the QC'd copy (clean_v1) with RAW cell by cell, as text: per-file header, row count, keys; each cell is either equal or blanked. Reconciles the blank counts with `index.csv` and `flagged_ranges.csv`, and checks the sidecars are byte-identical | selftest 4/4 |
| `make_clean_v2.py` | Decision 2, driven by a spec JSON. Builds clean_v2 from clean_v1 and RAW: (a) whole-trial masks over the user's ranges; (b) the fsr5 ceiling cells restored from RAW, with `fsr{n}_clipped` flags; every other blank kept. Writes `CHANGES.csv`, `mask_table.md`, the spec and provenance | selftest 10/10 |
| `baseline_v2.py` | Per-subject baseline. Tries the app's `trial_baseline` on RAW first. If it refuses, uses the G0 fallback: rows with valid=1, calibrating=0 and valid-channel load > contactKpa; the IMU gate only on a foot whose IMU works; then the per-channel median. G1 stops on a foot with < 500 rows, or a channel > 3× / < 1/3 of the others' median when both are > 5 kPa | selftest 10/10 |
| `dataset_v2.py` | clean_v2 windows: 2 s, stride 1 s, gap-free on both feet, never across trials, trial 00 and incomplete attempts excluded. A channel with any blank in a window is masked for that whole window; the window is dropped if > 3 of a foot's 6 FSR are masked. The walking gate is replayed on valid channels only. Also: the exclusion accounting per stage, the step-2c and ≤ 2-packet interpolation variants, NaN-aware fold min-max, and the neutral fill **after** augmentation, asserted | exercised by the synthetic end-to-end run |
| `train_ml2.py` | `freeze` / `prep` / `run` / `holdout`. The config is frozen as canonical JSON, with the SHA-256 of 14 code files written inside it, and its own digest goes in `ml2-config.sha256`. Every subcommand refuses a hashed code file that differs from the hashes **inside the config**. `run` (and `export_ml2.py`) also refuse a config whose digest differs from the one `prep` recorded in `run.json`. **Nothing compares the config with `ml2-config.sha256`, so that check is manual (BACKLOG 99).** `holdout --epochs-from` does not check that run's digest either. The export scripts (`export_ml2.py`, `export_model_a.py`, `verify_export.py`) are not in the hashed set. Runs LOSO per variant × seed with an inner validation subject and early stopping, saving per-window predictions | refusal checked (a stale config refused after a code change) |
| `report_ml2.py` | Not frozen. Builds the summary: G2 check, per-fold and mean ± SD tables, pooled confusion (CSV + PNG), rotated_foot recall by in/out-toeing, paired per-class differences on verified-identical windows | — |
| `export_ml2.py` | Decision 5. Trains the primary on all subjects for the median best epoch and wraps it to the app's `[1,100,24]` input. A fixed, non-trainable 1×1 layer passes the 12 FSR channels, drops the 12 IMU channels and supplies the 12 validity masks as constant 1. Writes `model_a.tflite`, `normalization.json`, `check.json` and `export.json` | wrapper vs core ≤ 1e-4; IMU invariance 0.0 |
| `verify_export.py` | New `--imu-invariant`: replaces the IMU inputs with random, zero, ±1e6 and constant values; the outputs must be bit-identical | selftest PASS, including a dummy model that reads the IMU and must fail |
| `temperature_descriptive.py` | Decision 8: right-foot temperature per site, descriptive only, readings that pass clean_v1, each reading once | — |
| `hardware_faults.py` | Decision 9: the fault list for the hardware team (channel, side, first/last affected trial, symptom, evidence) from RAW, the QC ranges and clean_v2's CHANGES | — |

## 2. Decisions applied

- **Primary:** pressure only. 12 FSR + 12 validity masks, the app's
  24-wide input. The right insole has no IMU.
- **Ablation:** 12 FSR + left IMU (18 data + 18 masks), same frozen config,
  same windows. Paired per-class recall difference, rotated_foot reported
  explicitly.
- **Masks (amendment 1):** L fsr2, R fsr0 and R fsr5 over the user's
  ranges. A weak but non-zero R fsr0 in the first two trials of the
  first affected session is kept.
- **Restore:** fsr5 ceiling cells only, flagged as clipped. The clipped
  flag is a data column, not a model input (the contract has no room for
  it).
- **Gate rule:** the walking gate's pass rate triggered the user's rule
  (< 80 %, or > 15 points below normal), so the no-gate variants run as
  sensitivity analyses. The primary stays gated.
- **G2 (shortcut check):** the model trained on the masks alone, with
  pressure zeroed, stayed below the 0.30 macro-F1 stop threshold on the
  gated windows, which is the variant the tool checks. G2 was not
  triggered. The no-gate shortcut variant is not checked by the tool; its
  macro-F1 was read from the summary and is also below 0.30.
- **Sensitivity runs, reported separately, with no choice made from
  them:**
  - R fsr0 masked for everyone
  - in-toeing trials excluded (amendment 2: a protocol deviation)
  - ≤ 2-packet interpolation
  - no gate
- **Frozen config:**
  `~/smartinsole-data/models/frozen/ml2-config.json`, canonical-JSON
  SHA-256
  **`b23ff18f9978897f98828e6113128003a684d041405bc673be5c2a196d4ba31f`**,
  frozen at commit 5a1c60d. Every LOSO run records this hash in its
  `run.json`. The data manifest is `ml2-data-interim-n10.json` in the
  same folder.

## 3. Findings and limitations (no study numbers)

1. **The app's `session_baseline` refuses these insoles.** All-zero
   accel on the right insole (no IMU) reads as |a| = 0, so the gate says
   "moved" on the first row. Separately, the all-or-nothing notLoaded
   rule refuses normal quiet standing on the left. Every subject
   therefore uses the G0 fallback. In the app this also means **+10
   cannot record a right-foot baseline with these insoles**, and
   `gait_estimator.dart` falls back to the rules (`noBaseline`).
2. **The walking gate (the app's step detector, replayed) rejects most
   real windows,** because the summed load rarely drops to contactKpa
   during swing. It is the largest window filter, and it filters
   differently per gait. See BACKLOG 96.
3. **The deployable wrapper sets every mask to 1** (amendment 4). A
   sensor that fails in the field is read as real zeros, not as masked.
4. **App compatibility (decision 5):** +10 accepts the shape contract
   (`[1,100,24]` in; `gait_probs [1,5]`, `gait_embedding [1,32]` out;
   normalization v3). But it loads the model only from bundled assets,
   so a new APK is needed, and only with both feet's baselines (item 1).
   No app change was made; BACKLOG 94 and 97.
5. **Hardware** (full list in `~/smartinsole-data/ml2/hardware_faults.md`):
   - right IMU absent; left IMU intermittently all-zero
   - left temperature mostly 0.0 in many sessions; right temperature
     degrading in later sessions; every 0.0, 85.0 and negative reading
     carries quality "normal"
   - link loss on **both** feet, not only the left
   - three FSR channels dead for whole trials
   - R fsr0 changes scale between sessions (a sensor or board change,
     which the user is confirming)
   - R fsr2/R fsr3, L fsr1 and the left heel decline over the study
   
   The hardware team must check, replace and recalibrate before
   subject 11; see BACKLOG 98.

## 4. Verification

- **Step 0:** the Data.zip SHA-256 matches. Every session manifest
  passes. clean_v1 differs from RAW only by blanks, and every blank is
  reconciled with the QC index and ranges.
- **Loader check:** the branch's `load_capture.py` and origin/main's
  (app 1.0.0+10, PR #44) give identical `check` output apart from S12's
  INFO line "battery checked manually".
- **Selftests:** `verify_inputs` 4/4, `make_clean_v2` 10/10,
  `baseline_v2` 10/10, `verify_export` PASS (with the IMU-leak case),
  `rules_baseline` PASS, `load_capture --selftest` PASS.
- **Synthetic end-to-end run** of freeze → prep → run → summarize →
  holdout → export, before any study data was touched. The frozen
  config refused a run after a code change.
- **Training:** all 24 study runs (8 variants × 3 seeds) exited 0. The
  export passes `verify_export` (loader mirror, on-device check) and the
  IMU-invariance check.
- **Privacy:** the full branch history was grepped for subject codes
  and MAC-address patterns: 0 matches. No data, model or figure file is
  in git.

## 5. Re-running at final N (decision 7)

The freeze pins the code by hash. Merging main into this branch changes
`tools/capture/load_capture.py`: PR #44 adds the manual battery INFO, and
that file is hashed. **Run the final-N jobs from a worktree at the frozen
commit (5a1c60d or this branch's tip, whose hashed files are identical),
not from a later main.** Otherwise `prep`/`run` refuse, which is correct.

The freeze has known gaps, so the re-run includes these manual steps
(BACKLOG 99):
- Compare the config's canonical digest with `ml2-config.sha256` before
  `prep`.
- The frozen `data` block names fixed paths (`clean_v2/`,
  `ml2/baseline_v2.json`, `clean_v1/index.csv`), and their contents are
  not hashed. `make_clean_v2` refuses an existing folder, and
  `baseline_v2 --out-json` overwrites without asking. So rename the
  interim folders to `*-interim-n10` first, then rebuild at the same
  paths. The config stays unchanged and its digest is the same.

- LOSO on all N: `train_ml2.py prep` then `run` with the frozen config.
- Holdout: `train_ml2.py holdout` (train on the first ten subjects,
  test on the new ones).

The procedure is in BACKLOG 99. Nothing may be tuned against final-N
results.

## 6. Open, for the user

- **The walking gate at final N.** It stays in the frozen config. A
  change would be a decision made on interim data (BACKLOG 96).
- **Protocol:** tell subjects 11+ "out-toeing" for rotated_foot.
- **Hardware before subject 11** (BACKLOG 98).
- **Merge order:** the ML-1 branch `work/ml1-model-a-training` (not pushed, no PR yet), then this branch. BACKLOG 95 exists
  on main, so this branch's entries start at 96; `SESSIONS.md` and
  `BACKLOG.md` will conflict trivially when main is merged in.

## 7. Spec review

The spec-reviewer agent read the ML-2 diff against DATA-CONTRACT §7,
`model_input.json` v3, `model_preprocess.json` and the app's
`Normalization.parse`.

**Confirmed correct:**
- the channel order in the export wrapper
- `normalization.json` v3
- the held-out subject never reaches min-max, neutral, training or
  augmentation
- the neutral fill after augmentation, asserted
- the fallback baseline rule
- no subject codes, MACs or study numbers in the repo

**Found and fixed in the docs only.** The frozen files stay untouched,
because editing them would break the freeze:
1. The config is not compared with `ml2-config.sha256` by any command.
2. The frozen data paths need renaming before a final-N rebuild.
3. Five scripts do not refuse a repo output path.
4. The G2 tool checks only the gated shortcut variant.
5. The export scripts are not in the hashed set.

The manual steps for these are in §5 and BACKLOG 99. A README-TH
example label was also corrected.

**Spec gap:** the contract does not say whether the inner-validation
subject may be part of the fold's min-max and neutral fit. The code
includes it, as ML-1 did (BACKLOG 93a).
