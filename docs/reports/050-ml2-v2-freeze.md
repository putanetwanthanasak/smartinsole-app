# 050 — ML-2 v2: decisions, export check on real windows, final-run lock

Session ML-2 (continued), branch `work/ml2-interim-n10`, stacked on
`work/ml1-model-a-training`. This pass picks up after commit d97e2bb
(ML-2 v2: dev round and final freeze). Laptop only: no app, phone or
board actions.

**No study numbers here**, as in report 049. That covers per-subject,
per-fold and aggregate accuracy or F1, window counts, and subject codes.
Every number is under `~/smartinsole-data/ml2/` and
`~/smartinsole-data/models/`. Hashes and tolerances are not study
results and are given.

## 1. Decisions recorded (user, 2026-12-10)

These were made before this pass. They are recorded here because report
049 predates them. They are not revisited.

1. **Walking gate dropped.** It failed its own pre-registered validity
   criterion on these insoles: pass rate ≥ 80 % per gait, with some
   subject × gait cells empty. The decision was made on that criterion,
   not on F1. **The interim no-gate results had been seen before the
   decision.** The final config says so in `gate_decision`. BACKLOG 96
   is resolved.
2. **One development round on the first ten participants, finished.**
   - Two candidates: `v2_base` (12 FSR + 12 masks, no gate) and
     `v2_rel` (`v2_base` + per-foot relative pressure).
   - Selection rule, fixed in the dev config before the round: choose
     the challenger only if its mean macro-F1 (seeds 1–3, LOSO) beats
     the baseline by at least 2 percentage points.
   - 3 seeds; all 9 jobs (2 candidates + masks-only shortcut, × 3)
     exited 0.
   - The shortcut (G2) check stayed below its stop threshold.
   - `v2_rel` passed the rule and was selected. Its margin is in the
     local summary.
3. **v2 frozen.** The selected candidate is `primary`, with
   `fixed_epochs` = the median best epoch of its dev folds. The dev and
   final config files are read-only and are not edited or re-run.
   - final config `ml2v2-final-config.json`, canonical SHA-256
     **`1857ae8d3eceee39b2d8f25b65497efc818bd8b587a8411e8eb8b12dded4fc9e`**
   - dev config `ml2v2-dev-config.json`, canonical SHA-256
     `ef7908bdadb7219ded62cfe6646f02a96131d6b760850f6d98e618d8ff489615`
   - both under `~/smartinsole-data/models/frozen/`, frozen at d97e2bb
4. **Reporting.**
   - **Primary thesis result:** train on the ten development
     participants, test on participants 11+, who were never used in
     development.
   - **Secondary:** LOSO on all N, disclosing that the first ten were
     used for development.
5. **Rotated foot.**
   - For participants 11+, only out-toeing. The researcher picks the
     direction in the app before Start, and it cannot change after the
     practice walk.
   - Every result, dev round included, excludes the in-toeing
     rotated_foot trials of two development participants. This was
     decided before any final data existed.
   - The frozen config does it through `drop_rotation: in_toeing`.
6. **Hardware fault list updated** (local `ml2/hardware_faults.md`,
   BACKLOG 98):
   - the left heel FSR fades across sessions
   - the left DS18B20s are valid in only three sessions
   - the app's baseline refuses the right foot in every session

## 2. Done in this pass

| file | what | check |
|---|---|---|
| `tools/model/hardware_faults.py` | Decision 6. A temperature row now says per side which sessions are valid. New rows: FSR channels that fade across sessions without being masked, and `--baselines`, for feet the app's baseline refused. This code produced the local list at 06:19; it was uncommitted at the start of this pass | output read against RAW summaries |
| `tools/model/verify_ml2_real.py` | **New.** Checks the shipped export against the training pipeline on every real window (§3) | PASS on the v2 export |
| `tools/model/final_ml2.py` | **New.** Final results in one command, against a pinned lock (§4) | 9 gate tests, wiring smoke test |

No file hashed by the frozen config was touched, so the freeze still
loads: `load_config` checks 18 code-file hashes, and they all match.

## 3. The v2 export, verified on real data

The export was finished before this pass:
`models/STUDY-v2-dev-N10-ml2-export-20261210-064157/`. It is the final
config's `primary`, seed 1, trained on all ten development participants
for `fixed_epochs`. It passed `export_ml2.py`'s own checks:
- the loader mirror and on-device check (`verify_export.verify`)
- IMU invariance 0.0
- builtin ops only

That check builds the core's input by hand (NaN → 0, masks = 1) on 64
windows. `verify_ml2_real.py` instead compares the **shipped**
`model_a.tflite` with what training feeds the model,
`dataset_v2.gather`, on every window. Result file:
`~/smartinsole-data/ml2/export_v2_real_check.md` (+ `.json`).

| check | result |
|---|---|
| retraining exactly as the export did (frozen config, seed key, fixed epochs) gives the same TFLite | **byte-identical**; outputs differ by 0 |
| input / outputs | `[1,100,24]` float32 → `gait_probs [1,5]`, `gait_embedding [1,32]` float32 |
| `normalization.json` vs the pipeline's min/max over the same subjects | identical |
| app preprocessing (`preprocess.apply` on raw rows with the subject's baseline) vs the pipeline's normalised FSR | identical (tolerance 1e-6) |
| in-toeing trials reaching the windows | none; rotated_foot windows are out-toeing only |
| **A.** windows with no masked FSR: shipped TFLite on the app window vs the Keras core on the pipeline input | max diff ≤ 1e-5 (tolerance 1e-4), same argmax in every window |
| **B.** windows with ≥ 1 masked FSR, the masked channel fed its training neutral value, mask = 1 as in the app | **the outputs differ materially; the argmax often changes** (numbers in the local file) |

The relative-pressure wrapper, the mask handling and the input shape
are correct, and they match the training pipeline wherever every
sensor is valid.

B is the documented limitation, amendment 4: the app sets every
validity mask to 1. It now has a measured size, and it is large. In
training, a masked channel is left out of the foot's sum for relative
pressure and flagged 0. In the app it counts as data. On these insoles
masked channels are common, because of dead and fading FSRs, so
**the deployed model sees inputs unlike its training data whenever a
sensor has failed**. This is not fixable inside the frozen config: the
app's 24-wide input has no mask channels. BACKLOG 97 is updated.

## 4. Config-lock gaps closed

These gaps were still open after d97e2bb:

1. **Nothing said which final config was the final config.**
   `load_config` compares a config with the `.sha256` file beside it.
   So a second `freeze --stage final`, or an edited config with a
   regenerated `.sha256`, was accepted. The test in §5 shows this.
2. **`holdout` took any `--train-codes` / `--test-codes`.** The test set
   could be chosen or re-chosen.
3. **The development participants' inputs were not pinned.** A rebuilt
   clean_v2, baseline JSON or index for the final N could change them
   without notice. `run.json` hashed only the folder-level files.
4. **Un-hashed code** (`report_ml2.py`, which applies G2) and
   uncommitted edits were not checked.
5. **Nothing recorded how many times final results were produced.**

`final_ml2.py` closes them without touching a frozen file:

- **Pins in the committed script:** `FINAL_CONFIG_SHA256` (above) and
  `LOCK_SHA256` =
  `80a42769d8f590bbd4c584e7dd840dec6a313a91f67f301ff42bf40b726651bf`.
  Changing a pin is a visible commit.
- **The lock** is `models/frozen/ml2v2-final-lock.json`, read-only,
  outside the repo, written once by `final_ml2.py lock`. It holds:
  - the dev run the final config's selection names
  - its data manifest and hashes
  - the development participant list
  - per participant: the SHA-256 of every clean_v2 session file, the
    canonical hash of the `baseline_v2.json` entry, and of each
    `index.csv` row
- **`final_ml2.py final --data FINAL_DATA.json`** refuses unless:
  - `tools/` and `shared/` are clean in git
  - the lock and config hashes match the pins, and `load_config`
    accepts the config
  - the dev data folder still matches the lock
  - every development participant in the final data is byte-identical
    to the lock
  - at least one new participant exists, and every completed
    rotated_foot trial of a new participant records a rotation. An
    in-toeing one is excluded by the frozen config and listed.
- **No subject list, epoch count, variant or seed is an argument.**
  - train = the development participants
  - test = everyone else in the data
- It then runs:
  1. PRIMARY `holdout`
  2. SECONDARY `prep` + `run` (primary and shortcut × seeds 1–3, in
     parallel)
  3. `summarize`
- It reads G2 from the summary, exits 1 if G2 is triggered, and appends
  every run to `models/frozen/final-runs.jsonl`, before and after.
- A second run on the same data needs `--rerun-reason`, which is
  recorded.
- `final_ml2.py check --data …` runs every gate without training.

## 5. Verification

- `verify_ml2_real.py` on the v2 export: PASS (§3).
- **Gate tests.** These used a scratch "final" dataset: the ten dev
  sessions plus one copied session under a new code, with
  `git_dirty` stubbed in-process for everything after the first test.
  9/9 behaved as intended:

  | case | result |
  |---|---|
  | uncommitted change under `tools/` (the real command) | refused |
  | dev data only | refused: no new participant |
  | a dev participant's session file edited | refused |
  | a dev participant's baseline entry edited | refused |
  | a new participant's rotation blank | refused |
  | a new participant in-toeing | accepted, listed as excluded |
  | config pin wrong | refused |
  | lock pin wrong | refused |
  | a second "final" config with its own matching `.sha256` | refused. `train_ml2.load_config` alone accepts it: gap 1, now closed |

- **Wiring.** `final_ml2.uv("prep", …)` against the final config ran
  `train_ml2.py prep` in its own uv environment and returned the run
  folder (scratch output). The full `final` path, holdout plus LOSO, can
  only run once participant 11 exists.
- **Privacy.** There are no subject codes in any committed file. §7 has
  the grep.

## 6. Open, for the user

- **Final-N data at new paths.** `make_clean_v2` refuses an existing
  folder, and `baseline_v2` never overwrites, so build at new paths:
  `clean_v1-final/`, `clean_v2-final/`, `ml2/baseline_v2-final.json`.
  **Do not rename the interim folders.** This replaces report 049 §5
  and the old BACKLOG 99 text. The lock re-hashes the dev folders where
  they are now.
- **Dev participants must rebuild byte-identically.** If the final QC
  copy or the clean_v2 spec changes any file of the first ten
  participants, `final` refuses and lists the files. Whether that is
  acceptable is a user decision. Do not edit the lock.
- **The exported model cannot run in the app as is.** The app's
  baseline refuses the right foot (BACKLOG 97). Masked sensors are read
  as data (§3 B).
- **`train_ml2.py` subcommands can still be run by hand**, and so can
  `run --max-folds`. The ledger and the pins make the official route
  auditable. They do not stop someone running the lower-level tool. The
  thesis should cite only runs listed in `final-runs.jsonl`.
- **Merge order:** ML-1 (`work/ml1-model-a-training`) first, then this
  branch.

## 7. Commands

```bash
uv run --offline tools/model/verify_ml2_real.py --export <export folder> --out ~/smartinsole-data/ml2/<name>.md
uv run --offline tools/model/final_ml2.py check --data <final data manifest>
uv run --offline tools/model/final_ml2.py final --data <final data manifest>
git log -p work/ml1-model-a-training..HEAD | grep -cE 'SI-0[0-9]{2}'   # 0 expected
```
