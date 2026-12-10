# 052 — ML-3: Model A v3, a pre-registered secondary model (random FSR masking, window length, trial-level votes)

Session ML-3, branch `work/ml3-v3-augment` from main `a4cc1d5`.

**No study numbers here**, as in reports 049–051. That covers macro-F1,
recall, window counts and subject codes. They are in
`~/smartinsole-data/ml3/` and the run folders under
`~/smartinsole-data/models/`. Hashes and tolerances are not study results
and are given.

## 1. Pre-registration (written and pushed before the development run)

This section was committed and pushed to `work/ml3-v3-augment` **before**
any v3 model was trained on study data. Git and GitHub hold its date. No
model has been run on any participant beyond the ten development subjects
(as listed in the v2 lock), and none is run before v3 is frozen. The
participants after the first ten are not on the analysis laptop at the time
of writing.

### 1.1 Roles

- **v2 is the primary result,** whatever v3 does. That is ML-2 v2: tag
  `ml2-v2-frozen`, `final_ml2.py`, config `1857ae8d…`. Nothing in this pass
  changes v2's files, tag, lock, ledger or final runner.
- **v3 is a secondary, exploratory model.** It is developed on the ten
  development subjects only, frozen with the same lock mechanism (tag
  `ml3-v3-frozen`), and **run on the new participants as a secondary result
  whatever its development score**, so it cannot be cherry-picked.
- **Nothing is tuned on any participant beyond the first ten.**

### 1.2 What v3 is

- **Base:** v2_rel exactly, as in v2's config:
  - FSR inputs with relative pressure and validity masks;
  - baseline_v2;
  - per-fold min-max with neutral fill;
  - at most 3 masked FSR per foot;
  - in-toeing trials excluded;
  - `model_a.build`;
  - learning rate 1e-3, batch 64;
  - LOSO with early stopping (max 60, patience 8), inner validation = next subject;
  - seeds 1–3.
- **v2's augmentation unchanged** (`augment.py`):
  - noise σ 0.03;
  - gain N(1, 0.1) per window and channel;
  - time warp, speed N(1, 0.2) over 4 knots;
  - each with probability 0.5;
  - a random window shift each epoch.

  (v2 already augmented its training windows. Only the masking below is
  new; user decision 2026-12-10.)
- **New: random FSR masking of training windows** (`augment_v3.py`).
  - Per training window and foot, with probability 0.5: k is drawn
    uniformly from 1 … (3 − channels already masked on that foot), and k of
    the foot's valid FSR channels, chosen uniformly, are masked.
  - A random mask is handled exactly like a real one: validity input 0,
    the training neutral value, left out of the foot's relative-pressure
    sum.
  - It is applied after v2's augmentation and before relative pressure.
  - It is never applied to inner-validation, held-out or holdout-test
    windows. No window is added, so synthetic windows are never counted as
    participants.
- **No left/right mirroring** (rotated foot is asymmetric). **No mixup.**

### 1.3 Development round (ten development subjects only)

- **Variants, × seeds 1–3, LOSO 10 folds:**
  - `v3_w2`, `v3_w4`, `v3_w5`: v3 with 2 s, 4 s and 5 s windows (100, 200,
    250 samples; stride half the window).
  - `shortcut_masks_only_w2/_w4/_w5`: the masks-only shortcut check (FSR
    zeroed, the same random masking). G2 stops before reporting if its
    macro-F1 is ≥ 0.30, as in v2.
  - `v2_rel_ref`: v2_rel through the v3 code with masking off. It must
    equal the v2 development run's folds; this checks the code and the
    data path. It is not a candidate. If it differs, the round stops.
- **Choice of window length,** the only choice the round makes.
  - Metric: mean over seeds 1–3 of the fold-mean window-level macro-F1.
  - Start with `v3_w2`.
  - `v3_w4`, then `v3_w5`, replaces the current choice only if it beats
    it by ≥ 2.0 percentage points, the same margin as v2's rule.
- **Fixed epochs:** the median best epoch of the chosen variant's 30 dev
  folds, as in v2.
- **Reported, never used to choose:**
  - v3 vs v2 dev LOSO macro-F1 (mean ± SD over the three seeds' fold
    means);
  - per-class recall at window level and at trial level. Trial level is
    one completed attempt, using:
    - a **majority vote** over its windows (a tie goes to the tied class
      with the higher mean probability);
    - a **mean-probability vote**.
  - The target of interest is per-class recall ≥ 80 %. v2's trial level
    comes from the v2 development run's saved predictions.

### 1.3a Frozen development config

`~/smartinsole-data/models/frozen/ml3v3-dev-config.json`, canonical
SHA-256 `57c797c5743b491f610141477319fffa790eeaa5095fad3616ceb718e02c09c9`,
made at commit `493a289` (code hashes of v2's frozen files plus the three
v3 files inside). The development run uses this config and the same data
manifest as the v2 development run (interim `clean_v2`, `baseline_v2.json`,
`clean_v1/index.csv`).

### 1.4 Final run of v3 (after the freeze; secondary)

`final_ml3.py final`, a separate runner with its own pins, lock
(`ml3v3-final-lock.json`) and ledger (`final-runs-v3.jsonl`). It cannot
change the v2 run.

1. v3 holdout: train on the ten development subjects, test on every new
   participant; fixed epochs; seeds 1–3; window and trial level.
2. v3 LOSO on all N, disclosed as including the development subjects.

Both are reported next to v2 whatever they show.

### 1.5 Deployability

A 4 s or 5 s v3 does not fit the app's model contract (100 samples,
`model_input_v4.json`). Only `v3_w2` could be deployed with the existing
masked-export path. This does not affect the choice.

## 2. Code (new files only)

| file | role |
|---|---|
| `tools/model/augment_v3.py` | random FSR masking, with a selftest |
| `tools/model/dataset_v3.py` | `dataset_v2` windows and inputs with the window length as a parameter and the masking hook |
| `tools/model/train_ml3.py` | v3 config, freeze and loader (v2's frozen files plus these three), prep / run / summarize / holdout. A dev-stage guard refuses any study session outside the v2 lock's development subjects before loading |
| `tools/model/final_ml3.py` | v3 final runner, a copy of `final_ml2.py`'s mechanism with v3 pins |
| `tools/model/ml3_selftest.py` | synthetic-data checks (below) |

**Checks on synthetic data only** (`ml3_selftest.py`, all PASS):
- With 2 s windows and masking off, v3's windows, its inputs (with v2's
  augmentation) and a 2-epoch training run equal v2's **bit for bit**:
  weights and validation history.
- The 4 s and 5 s shapes are right.
- Training inputs never have more than 3 masked FSR per foot.
- Masked channels and their relative pressure hold the neutral values.
- Validation and test inputs carry only the windows' own masks.
- Trial votes, including the tie rule, are right.
- The dev-stage guard refuses a synthetic session recoded with a study-style code outside the ten.

## 3. Development round and freeze (after the pre-registration)

All on the ten development subjects only, with the frozen dev config
`57c797c5…` at commit `541bf9e` (pushed before the run). 21 runs:
3 v3 window lengths, 3 shortcut checks and the v2 reference, each × seeds
1–3. Numbers are in `~/smartinsole-data/ml3/dev-summary.md` and
`dev-summary.json`.

| check | outcome |
|---|---|
| `v2_rel_ref` equals the v2 development run's `v2_rel` | **bit-identical**: every fold and every window probability, all 3 seeds |
| G2 shortcut check (masks only) at 2, 4 and 5 s | not triggered at any length |
| selection rule (longer window only if ≥ 2.0 points better) | neither 4 s nor 5 s beat 2 s by the margin: **v3 = 2 s windows** (`v3_w2`) |
| fixed epochs | median best epoch of `v3_w2`'s 30 dev folds, in the frozen final config |
| v3 vs v2, per-class recall ≥ 80 % | reported outside the repo; not used to choose |
| v2's frozen config, lock, ledger, `final_ml2.py` and tag | same SHA-256 before and after; the 18 v2 frozen files differ from the tag only in main's known `load_capture.py` |

The development comparison of v3 and v2 is descriptive only. It used the
same ten subjects that defined both models, so it is not evidence that v3
is better. The pre-registered comparison is the final run on the new
participants (§1.4).

**Frozen** (outside the repo, `~/smartinsole-data/models/frozen/`):

| file | SHA-256 |
|---|---|
| `ml3v3-dev-config.json` (canonical) | `57c797c5743b491f610141477319fffa790eeaa5095fad3616ceb718e02c09c9` |
| `ml3v3-final-config.json` (canonical) | `59139bf6397d7b29552e58714abdd6a7fe25b60a350134ea233ab0a65615cb98` |
| `ml3v3-final-lock.json` | `71b635d68ef9a6fd3bd3629142675d2ea2d7034b7e728c73b5b71cd53ad83e31` |

Both final hashes are pinned in `final_ml3.py`. The commit carrying the
pins is tagged **`ml3-v3-frozen`**. Run the v3 final from that tag, in a
worktree, with the same final data manifest as v2's final run (BACKLOG 99,
101): `final_ml3.py check --data …`, then `final_ml3.py final --data …`.

Because v3 uses 2 s windows, it fits the app's model contract
(`model_input_v4.json`). Deploying it is not part of this pass and would
need its own decision after the final results.
