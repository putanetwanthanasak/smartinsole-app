# 047 — ML-1: Model A training pipeline (laptop tools)

Session ML-1, branch `work/ml1-model-a-training`, stacked on
`work/s10b-study-fixes` (PR #43 not merged yet). Plan approved by the user
on 2026-12-07 with decisions 1a–7a and three additions (window counts and
a sensitivity run, trimming, labelling; see §2).

## 0. Read this first

- **The frozen app (1.0.0+9) does not run the trained model during the
  study.** Its model slot is empty, so the Gait tab classifies with the
  rules. Nothing in this session changes the app, its assets or its build.
- **Model A is evaluated offline**, on the laptop, with leave-one-subject-out
  (LOSO) cross-validation on the recorded captures.
- **A phone demo of the model would need a separate post-study build.**
  That build has not been decided. The export below passes a Python mirror
  of the app's loader checks, but it was never installed on a phone.
- **No result in this report is a study result.** There is no study data
  yet: it waits on the IRB and the insoles. Every number below comes from
  SYNTHETIC sessions or REHEARSAL (TEST-) captures. These numbers prove
  only that the pipeline runs, not how accurate the model is. Every
  results folder, table and figure carries the same label.

## 1. What was built (`tools/model/`)

| File | What it does |
|---|---|
| `make_synthetic.py` | Writes SYNTHETIC capture-schema-3 sessions (`SYN-001`…): a 30 s calibration that passes the app's baseline rules, then the 5 gaits as hand-made patterns that differ by class, with a manifest. `session.json` carries `"synthetic": true`. It only writes into a folder named `*synthetic*`. |
| `rules_baseline.py` | A Python port of the app's walking gate, step detector, per-foot resets (`_FootRules`), walk list and stride condition (`GaitEstimator`), and `RuleBasedClassifier`, using `thresholds.json` as shipped. `--selftest` holds 22 cases transcribed from the Dart tests. |
| `dataset.py` | Loads sessions and labels the data kind (SYNTHETIC / REHEARSAL / STUDY; mixed kinds are refused). Takes each subject's baseline (`session_baseline`, or `--rehearsal-baseline` for TEST- codes only). Builds baseline-subtracted paired rows, trims the ends, splits gap-free runs (the `ModelWindowBuilder` rule), and applies the walking filter and the rules at each row. Also holds the per-fold Min-Max and the normalisation. |
| `model_a.py` | The CNN-LSTM (Conv1D 32 → pool → Conv1D 64 → pool → LSTM 64, unrolled → dropout → Dense 32 `gait_embedding` → Dense 5 `gait_probs`), fixed seeds with deterministic ops and oneDNN off, and the TFLite conversion (builtin ops only, batch 1). |
| `augment.py` | Jitter, scaling and time warp, each applied with probability 0.5, on training windows only. Window shift is in `train_loso.py`. |
| `train_loso.py` | LOSO over the channel sets × augmentation on/off × seeds. Each fold uses an inner validation subject for early stopping (patience 8, max 60 epochs). Writes per-fold metrics, training curves, confusion matrices (CSV and PNG) and `windows.md`, then calls `compare_runs.py`. |
| `compare_runs.py` | Writes `summary.md` / `comparison.csv`: all configurations, Model A vs rules per subject, augmentation on vs off, the channel-set ablation, and walking vs all windows. Paired Wilcoxon signed-rank tests on per-subject values; no p-value under 6 subjects. |
| `export_model_a.py` | Trains the final 24-channel model on all subjects, for the median best LOSO epoch (`--from-run`). Writes `model_a.tflite`, `normalization.json`, `check.json` (from the committed TEST-010 fixture, never participant data) and `export.json`, then verifies them. |
| `verify_export.py` | A Python mirror of `Normalization.parse`, `_checkShapes` and the on-device check (tolerances 1e-6 / 1e-4), plus builtin-ops-only and the 10 MB limit. `--selftest`: the S8A dummy passes and 6 tampered copies fail. |
| `README-TH.md` | Every step in plain Thai, for the thesis defense, including §0's three statements and likely examiner questions. |

Docs: `docs/SESSIONS.md` (ML-1 status row and §3 entry),
`mobile/CLAUDE.md` (one command row), `docs/BACKLOG.md` 92–94.

Exported models and results are written only to `~/smartinsole-data/models/`.
Both scripts refuse an output folder inside the repo. `git status` showed
no data files at any commit.

**Older code (decision 1a):** no `smartinsole-training/` folder,
`model_size.py`, `onnx_convert.py` or LSTM code exists anywhere on this
laptop. The pipeline was built fresh on the repo's own pieces:
`preprocess.py`, `load_capture.py`, and the conversion recipe from
`make_dummy_model.py`. ONNX is not needed, because the app loads TFLite
only.

## 2. Decisions as implemented

| # | Decision | How |
|---|---|---|
| 1a | Build fresh | See above |
| 2a | `--rehearsal-baseline` | TEST- codes only, otherwise refused. Takes the per-foot median of the valid calibration rows without the rules. Recorded as `rehearsal-median` in `run.json` and `export.json`. |
| 3a | Walking-only windows | A window is kept when both feet are `walkingRecently` at its last row (a walking step ended ≤ `steps.maxStanceMs` ago), the app's condition for classifying. |
| 3a+ | Counts and sensitivity | `windows.md` / `windows.csv` give windows per class per subject before and after the filter. When any class's **pooled** loss is over 20 %, the `all` filter runs too, and summary §5 compares the two. Cells over 20 % are flagged **!**. `--sensitivity-scope subject` also triggers on single cells. See §6, item 1. |
| 3a+ | Trim | **3 s at each end of every trial** (`--trim-s 3`), measured from the trial's sidecar start and end: 174 of 180 s are kept (3.3 % removed). The Min-Max still uses every row, untrimmed, so `normalization.json` equals `preprocess.py fit`. |
| 3a+ | Labelling | Results folders are named `<KIND>-ml1-loso-<time>` / `<KIND>-ml1-export-<time>`. Every `summary.md` section, `windows.md`, every PNG title, `log.txt`, `run.json`, `export.json` and the `about` text of `normalization.json` / `check.json` carry the kind and its warning. |
| 4a | Inner validation; final model | Validation subject = the next code after the held-out one. The Min-Max covers every subject except the held-out one. The final model trains on all subjects for the median best epoch. With 2 subjects (rehearsal) there is no validation subject: fixed `--epochs`, stated in the summary. |
| 5a | Rules on the same windows | "No result" counts as wrong. Also reported: coverage, rules macro-F1, a 4-class view without `rotated_foot`, and the hybrid (model at confidence ≥ `model.minConfidence`, else the rules: what a post-study build would show). |
| 6a | Rules port check | Python selftest only; nothing under `mobile/` changed. |
| 7a | Seeds | 1 by default (`--seeds 1,2,3` for the thesis). See §4. |

## 3. Checks

| Check | Result |
|---|---|
| Synthetic sessions pass `load_capture.py check` (12 × [30 s calibration + 5 × 180 s]) | **pass**: 12/12 PASS, baseline 1500/1500 samples per foot |
| `rules_baseline.py --selftest` (Dart test cases) | **pass**: 22/22 |
| Per-fold Min-Max = `preprocess.loso()`; normalisation = `preprocess.apply` | **pass**: equal bit for bit (float32 bits compared) |
| The held-out subject never reaches the Min-Max, training or augmentation | **pass**: asserts in every fold and every epoch; `folds.json` lists `minmax_subjects` / `train_subjects` / `val_subject` per fold |
| Same seed → same run | **pass**: two runs gave identical `folds.json` (seconds excepted) and `history.json`. Two exports from the same LOSO run gave byte-identical `model_a.tflite` (SHA-256 `7571c8ef…6570`) |
| Full LOSO on synthetic data, 6 configurations | **pass**: §4 |
| TEST- captures end to end | **pass**: TEST-001 and TEST-014 (the only schema-3 TEST sessions; TEST-003/004/012 are schema 1/2 and are refused, as the contract says) with `--rehearsal-baseline`. Both fail the strict baseline (`moved`; `notLoaded`), as found in the plan. |
| Export passes the loader checks | **pass**: `verify_export.py` PASS. 268 660 bytes, 49 445 parameters, ops `ADD CONV_2D EXPAND_DIMS FILL FULLY_CONNECTED LOGISTIC MAX_POOL_2D MUL PACK RESHAPE SHAPE SOFTMAX SPLIT STRIDED_SLICE TANH TRANSPOSE UNPACK` (no Flex), window and output differences 0.0 |
| `verify_export.py --selftest` | **pass**: 8/8 (the dummy passes; version, method, channel swap, max ≤ min, other min/max, short `check.json`, missing file all fail) |
| spec-reviewer | 0 blockers, 0 majors, 2 minors (§5) |
| Phone inference time of the trained model | **not testable**: the app is frozen. Laptop TFLite: median 0.09 ms, max 0.16 ms. The S8A dummy (same op family, 193 KB) took 3.1 ms median on the Note 10. |

## 4. Results and timing

### SYNTHETIC: `~/smartinsole-data/models/SYNTHETIC-ml1-loso-20261207-094344`

> **SYNTHETIC DATA: a pipeline test only, NOT study results.** The
> patterns were made to be separable. High accuracy here says nothing
> about real gait.

Windows after the 3 s trim: 2076 per class (12 × 173). The walking filter
keeps 10 160 of 10 380 windows. Pooled loss per class: normal 1.8 %,
antalgic 5.0 %, toe 0.6 %, heel 1.6 %, rotated 1.7 %, all under 20 %, so
no sensitivity run. Two single cells are over 20 % (SYN-010 antalgic
30.6 %, SYN-012 antalgic 20.2 %); see §6, item 1.

| channels | aug | Model A acc | Model A F1 | rules acc | rules cov. | hybrid | time |
|---|---|---|---|---|---|---|---|
| both (24) | on | 99.7 ± 0.8 | 99.7 ± 1.0 | 73.7 ± 7.6 | 97.0 | 99.7 | 10.6 min |
| both (24) | off | 99.4 ± 1.8 | 99.3 ± 2.0 | 73.7 ± 7.6 | 97.0 | 99.6 | 7.3 min |
| pressure (12) | on | 100.0 ± 0.0 | 100.0 ± 0.0 | 73.7 | 97.0 | 100.0 | 8.5 min |
| pressure (12) | off | 100.0 ± 0.1 | 100.0 ± 0.1 | 73.7 | 97.0 | 100.0 | 6.0 min |
| IMU (12) | on | 75.7 ± 11.7 | 72.9 ± 11.8 | 73.7 | 97.0 | 94.4 | 10.3 min |
| IMU (12) | off | 60.6 ± 24.2 | 54.4 ± 29.0 | 73.7 | 97.0 | 89.5 | 7.6 min |

The comparison machinery works: Model A minus rules was +25.9 ± 7.6
accuracy points (Wilcoxon p = 0.0005, n = 12). The rules put 83 % of the
rotated-foot windows in `normal`, as they must, since they cannot say
`rotated_foot`. Augmentation helped only the IMU-only model (+15.1, p =
0.043). These are properties of the synthetic generator, not findings.

### REHEARSAL: `~/smartinsole-data/models/REHEARSAL-ml1-loso-20261207-103426`

> **REHEARSAL DATA (TEST- captures, simulator boards): NOT study results.**

2 subjects, 30 s trials, about 45 windows per class, no windows lost to
the filter, no inner validation (fixed 20 epochs). Model A was 17–34 % and
the rules 20 %, i.e. chance. This is expected: the simulator streams the
same pattern whatever gait the trial is labelled with. The run proves
only that real app exports load and flow through every step.

### Timing (laptop: i7-1260P, 16 threads, no GPU, 30 GB)

Measured on synthetic data of the expected study size (12 subjects × 5
gaits × 3 min, about 10 000 windows):

| Step | Time |
|---|---|
| Load + baseline + rules replay, 12 subjects | 14 s |
| One fold | 30–65 s (early stopping at epoch 8–49) |
| **Full 12-fold LOSO, one configuration** | **6.0–10.6 min** (augmentation on ≈ +40 %) |
| **The 6-configuration grid (1 seed)** | **51 min** |
| Grid with `--seeds 1,2,3` | ≈ 2.5 h (estimate: 3 × 51 min) |
| Grid + sensitivity run (filter `all`) | ≈ ×2 |
| Final export (train on all, 20 epochs) | 57 s |

Real data may stop earlier or later than the synthetic data did, so treat
these as ±50 %.

## 5. Spec-reviewer findings

| # | Severity | Finding (as returned) | Resolution |
|---|---|---|---|
| 1 | minor | `verify_export.py:154, 158-159`: NumPy subtraction broadcasts, so a `check.json` window or output of the wrong length could pass or raise instead of failing (the app's `_maxDiff` gives infinity) | **Fixed** (3ca3112): a shape mismatch is an infinite difference; new selftest case |
| 2 | minor | SESSIONS.md:42, :504 and mobile/CLAUDE.md:85 point to report 047, which did not exist yet | **Resolved** by this report |
| gap | — | The Min-Max fit includes the inner validation subject (§7.1 says "training subjects" without defining it) | As planned (4a): the validation subject is not held out from the model's point of view. BACKLOG 93 |
| gap | — | `--rehearsal-baseline` skips the baseline function | TEST- only, labelled REHEARSAL; never applies to SI- data |
| gap | — | 10 MB is checked as 10 × 1024 × 1024 bytes | The model is 0.27 MB, so the distinction cannot matter. BACKLOG 93 |
| gap | — | The rules replay does not model the app's snapshot `usable`/stale check | Gap-free runs and the per-trial restart cover the capture case. BACKLOG 93 |

## 6. Decisions needed

1. **Sensitivity trigger scope.** I read "any class loses more than about
   20 %" as the class pooled over all subjects. A single subject's class
   can exceed it (SYN-010 antalgic, 30.6 %); such cells are flagged
   **!**. Keep pooled, or use `--sensitivity-scope subject` (doubles the
   run time whenever any one cell is over)?
2. **Seeds for the thesis tables:** 3 seeds cost about 2.5 h per grid,
   which is affordable. Recommendation: `--seeds 1,2,3` for the study run.
3. **The duplicate synthetic export:** two identical export folders exist
   (`SYNTHETIC-ml1-export-20261207-103611` and `-103709`, the second
   made for the reproducibility check). Delete one? I have not touched
   either.

## 7. Leftovers

- BACKLOG 92: the study run, when data arrives.
- BACKLOG 93: spec gaps from the review, written down.
- BACKLOG 94: the phone timing and drop-in of a trained model need the
  post-study build (not decided).

## 8. Next

When SI- sessions exist: `load_capture.py check`, then
`train_loso.py ~/smartinsole-data/<study folder> --seeds 1,2,3`, read
`windows.md` first (the walking-filter losses), then `summary.md`, then
`export_model_a.py --from-run`. The summary will say STUDY.
