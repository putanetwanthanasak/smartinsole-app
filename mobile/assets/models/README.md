# assets/models/ — the Model A slot

Put these files here (DATA-CONTRACT v1.7 §7 and its S13 v4 addendum,
`lib/gait/README.md`): `model_a.tflite`, `normalization.json` and
optionally `check.json` (the on-device check). Since 1.0.1+11 (S13) they
are the masked re-export of the frozen ML-2 v2 weights (report 051).
**They are never committed** (user decision 2026-11-09): they are derived
from the participants' data, and this repo is public. `.gitignore` lists
both; the app builds with them locally until the consent form and IRB have
been checked (`mobile/CLAUDE.md`, "Study data and the public repo").

- `model_a.tflite` — input `[1, 100, 36]` float32: the 24 channels of
  `shared/model_input_v4.json` (6 FSR + 6 IMU per foot, its order and
  units) followed by the 12 FSR validity masks (1 = valid); outputs `[1, 5]` (`gait_probs`, softmax in
  the class order of contract §7.2) and `[1, 32]` (`gait_embedding`).
  TFLite builtin ops only.
- `normalization.json` — `{"version": 4, "method": "baseline-minmax",
  "channels": [24 names, same order as shared/model_input_v4.json],
  "min": [24], "max": [24]}` (S9, preprocessing "ทางเอ", contract §7.1):
  the training subjects' per-channel min/max after each subject's
  quiet-standing baseline was subtracted. `"version"` must equal
  `model_input_v4.json`'s (4); an older file, or a z-score file
  (`mean` / `std`), is refused.

The model is only used once both connected insoles have a quiet-standing
baseline (Researcher › "บันทึกค่ายืนนิ่ง 30 วินาที"); without one the Gait
tab says "ประเมินด้วยกฎพื้นฐาน เพราะยังไม่ได้บันทึกค่ายืนนิ่ง". A foot with
more than 3 invalid FSR in a window shows "เซนเซอร์ใช้งานได้ไม่พอ" (S13).

With neither file the app classifies gait with its rules ("โมเดล AI ยัง
ไม่พร้อม"). With one file missing or wrong, it does the same and the BLE
debug screen's "Gait model" section says why. Nothing else changes.
