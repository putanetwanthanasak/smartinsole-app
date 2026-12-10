# lib/gait/

Gait classification (DATA-CONTRACT §7) and the Gait tab's figures (S8A).
Nothing here sets a level: the gait result is never a risk level (rule 11).

- `gait_class.dart` — the 5 classes in contract §7.2 index order;
  `GaitResult` (class, confidence and probabilities for the model, source,
  why the rules were used, sample time).
- `gait_classifier.dart` — `GaitClassifier`, `ModelRunner` interfaces.
- `rule_based_classifier.dart` — the provisional rules (§7.5): toe / heel
  share of step PTI, stance-time PAI; every boundary from `gait.*` in
  `thresholds.json`; never `rotated_foot`.
- `model_spec.dart` — `model_input_v4.json` (S13: window, stride, the 24
  channels plus 12 validity masks, tensor width 36, the `validity` rule
  parameters) and `normalization.json` (validated against it; a v3
  model is refused).
- `fsr_validity.dart` (S13) — the live FSR validity rules (ceiling,
  saturated kPa, near a fault, excursion, dead channel, no baseline
  value), mirrored by `tools/model/app_s13.py` and matched on
  `shared/test_vectors/fsr_validity/`; `footWindowMask` per foot and
  window.
- `model_window.dart` — the 50 Hz path → `pairFeet` → the 100 rows ending
  `lookaheadSamples` before the newest, with each foot's mask,
  `touched` (any sample above `contactKpa`) and `tooManyMasked`.
- `preprocess.dart` (S9) — preprocessing "ทางเอ" (contract §7.1,
  `shared/model_preprocess_v2.json` since S13): per-foot median baseline,
  then `((x − baseline) − min) / (max − min)` plus the 12 masks →
  `[1,100,36]` `Float32List`; a masked channel or one with no baseline
  value is written as 0 (the model fills it with the training neutral
  value). Unmasked values are the same float32 bits as
  `tools/model/preprocess.py` (`shared/test_vectors/model_preprocess/`);
  `modelBaselineOf` finds the connected insoles' stored baselines.
- `baseline_window.dart` (S9-2, BACKLOG 74; rule replaced in S13) —
  `FootBaselineWindow`, the one baseline function, now training's
  fallback rule (`baseline_v2.fallback_foot`), decided at `end()`: rows
  dropped when invalid, calibrating, moving (only if the foot's IMU
  works: any non-zero accel) or with summed valid load ≤ `contactKpa`;
  per channel the median of valid values (none if there are none);
  accepted with ≥ `baselineMinRows` kept rows, else `tooFewRows`
  (also `wrongInsole`, `stopped`). Capture trial 00
  (`capture/trial_baseline.dart`) and the recorder below both use it;
  `tools/model/app_s13.py` is its port (`trialCsvs` in
  `shared/test_vectors/fsr_validity/`).
- `baseline_recorder.dart` (S9) — the researcher's 30 s quiet-standing
  recording on the 50 Hz path, each sample through `FootBaselineWindow`;
  stored by `storage/baseline_repository.dart`.
- `model_classifier.dart` — the model slot: `assets/models/` (release,
  empty until after data collection, late Nov) or `assets/models_dummy/`
  (debug/profile with `--dart-define=GAIT_MODEL=dummy`); `ModelMissing` / `ModelInvalid` /
  `ModelReady`; queued runs, inference timing; `runModelCheck` against a
  slot's optional `check.json`.
- `tflite_classifier.dart` — the only file that imports `tflite_flutter`:
  a long-lived isolate owning the interpreter (not `IsolateInterpreter`,
  which crashed in the S8A spike); checks the tensor shapes.
- `demo_model_runner.dart` — debug-only `GAIT_MODEL=demo-toe` stand-in.
- `gait_estimator.dart` — every stride of sample time: the model when
  ready, both connected insoles have a baseline (S9; otherwise the rules
  with `RulesBecause.noBaseline`), a window exists with both feet touched
  (S13: not gated on walking) and it is confident (≥ `model.minConfidence`);
  a foot with more than `maxMaskedFsrPerFoot` masked FSR gives
  `GaitUnavailable.notEnoughSensors`; the rules otherwise (while walking); current and last result; `modelEstimateFor(side)` for the
  alert engine's gait note (fresh model results only).
- `step_counter.dart` — "ก้าววันนี้", stored in `daily_summary.steps`.
- `cop.dart`, `pti_asymmetry.dart` — the Gait tab's details.
- `gait_timing.dart` — technical constants (not thresholds); skipped by
  the no-literal test, as is the demo runner.
- `gait_providers.dart` — providers; `StorageHost` keeps the estimator and
  step counter alive.

To drop in Model A, put `model_a.tflite` and `normalization.json` in
`mobile/assets/models/` (see its README.md). No code changes. The
researcher records each insole pair's baseline once (Researcher ›
"บันทึกค่ายืนนิ่ง 30 วินาที"); until then the rules classify.
