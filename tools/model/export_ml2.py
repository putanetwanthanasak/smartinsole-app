# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Export ML-2's deployable Model A: the pressure-only model in the app's
[1, 100, 24] slot (user decision 5, 2026-12-10).

  uv run tools/model/export_ml2.py --run-root RUN

Trains the frozen config's export variant (primary: 12 FSR + 12 validity
masks) on EVERY subject of the run, for the median best epoch of that
variant's LOSO folds over all seeds, then wraps it:

  window [1, 100, 24], app channel order (model_input.json v3)
  imu_zero   fixed, non-trainable Conv1D 1x1: outputs 0-11 = the FSR inputs
             (indexes 0-5, 12-17) with weight 1; every IMU input has weight 0;
             outputs 12-23 = bias 1 (every validity mask "valid")
  the trained core -> gait_probs [1, 5], gait_embedding [1, 32]

So the app's 24-channel input loads unchanged and the 12 IMU channels cannot
change the output (verify_export.py --imu-invariant). LIMITATION: every
mask is 1 in the app, so a sensor that fails in the field is read as real
values (zeros), not as masked.

Writes <out-root>/<label>-ml2-export-<time>/: model_a.tflite,
normalization.json (min/max of the training rows; channels with no data,
the absent right IMU, get 0/1), check.json (the committed TEST- capture
fixture, never participant data), export.json; then verifies the folder
as the app's loader would, plus IMU invariance and wrapper == core.
No app change; the files never go into the repo.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_ml2  # noqa: E402

ROOT = HERE.parents[1]


def wrapper(core, tf, dv2):
    """[1, 100, 24] app input -> the core's [FSR 12, masks 12] input."""
    inp = tf.keras.Input(shape=(dv2.W, len(dv2.CHANNELS)), batch_size=1, name="window")
    sel = tf.keras.layers.Conv1D(2 * len(dv2.FSR_IDX), 1, use_bias=True, trainable=False, name="imu_zero")
    x = sel(inp)
    k = np.zeros((1, len(dv2.CHANNELS), 2 * len(dv2.FSR_IDX)), dtype=np.float32)
    for j, i in enumerate(dv2.FSR_IDX):
        k[0, i, j] = 1.0
    b = np.zeros(2 * len(dv2.FSR_IDX), dtype=np.float32)
    b[len(dv2.FSR_IDX):] = 1.0
    sel.set_weights([k, b])
    return tf.keras.Model(inp, core(x), name="model_a_ml2")


def to_tflite(model, tf) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        model.export(tmp, verbose=False)
        conv = tf.lite.TFLiteConverter.from_saved_model(tmp)
        conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
        return conv.convert()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-root", type=Path, required=True)
    ap.add_argument("--out-root", type=Path, default=train_ml2.DEFAULT_OUT)
    a = ap.parse_args(argv)
    run = json.loads((a.run_root / "run.json").read_text())
    cfg, digest = train_ml2.load_config(Path(run["config"]))
    if digest != run["config_sha256"]:
        raise SystemExit("config changed since prep")
    out_root = a.out_root.expanduser().resolve()
    if ROOT in out_root.parents:
        raise SystemExit("exported models never go inside the repo")
    tf = train_ml2._tf(cfg["threads"])
    import export_model_a
    import model_a
    import preprocess
    import verify_export
    dv2 = train_ml2._dv2()
    ex = cfg["export"]
    variant, seed = ex["variant"], ex["seed"]
    best = []
    for s in cfg["seeds"]:
        best += [f["best_epoch"] for f in json.loads((a.run_root / f"{variant}_seed-{s}" / "folds.json").read_text())]
    epochs = max(1, int(round(float(np.median(best)))))
    subjects, kind = train_ml2.load(cfg)
    every = list(range(len(subjects)))
    spec = train_ml2.input_spec(cfg, variant)
    gate = cfg["variants"][variant]["gate"]
    print(f"[{run['label']}] training {variant} on {len(subjects)} subjects for {epochs} epochs "
          f"(median best epoch of {len(best)} LOSO folds)")
    core, hist, _, nrm = train_ml2.train_model(cfg, subjects, every, None, spec, gate, None, [seed, 999], epochs)
    core1 = model_a.build(dv2.W, spec.width, batch_size=1)
    core1.set_weights(core.get_weights())
    wrapped = wrapper(core1, tf, dv2)
    tflite = to_tflite(wrapped, tf)

    tag = run["label"].replace(" ", "-").replace("=", "")
    out = out_root / f"{tag}-ml2-export-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    (out / "model_a.tflite").write_bytes(tflite)
    model_input = preprocess.load_json(preprocess.MODEL_INPUT)
    about = (f"[{run['label']}] Model A (ML-2, pressure only behind a fixed IMU-zeroing layer), trained on "
             f"{len(subjects)} subjects: min/max over their completed gait trials after each subject's "
             f"baseline (baseline_v2). Channels with no data get 0/1. Made by tools/model/export_ml2.py.")
    norm = preprocess.normalization_json(nrm["mins"].tolist(), nrm["maxs"].tolist(), model_input, about)
    (out / "normalization.json").write_text(json.dumps(norm, indent=2) + "\n")
    rows, baseline = export_model_a.fixture_check(model_input)
    window = np.asarray(preprocess.apply(rows, baseline, norm["min"], norm["max"]), dtype=np.float32)
    interp = tf.lite.Interpreter(model_content=tflite)
    interp.allocate_tensors()
    probs, emb = verify_export.run(interp, window)
    (out / "check.json").write_text(json.dumps({
        "version": model_input["version"],
        "about": f"[{run['label']}] The capture fixture's first rows (shared/capture_fixture/schema3, TEST- "
                 "data), its calibration baseline, the window preprocessed with them and this "
                 "normalization.json, and this model's outputs from Python TFLite "
                 f"(tensorflow {tf.__version__}). The app's model check must reproduce them.",
        "rows": rows, "baseline": baseline, "window": [[float(v) for v in r] for r in window],
        "gait_probs": [float(v) for v in probs], "gait_embedding": [float(v) for v in emb]}) + "\n")

    # The wrapper is exactly the core on [FSR, ones]: real windows, Keras core vs TFLite wrapper.
    w = dv2.windows(subjects, every, gate, cfg["window"]["max_masked_fsr_per_foot"])
    pick = np.linspace(0, len(w) - 1, min(64, len(w))).astype(int)
    diffs = []
    for k in pick:
        si, ti, st = int(w.subject[k]), int(w.trial[k]), int(w.start[k])
        full = nrm["normed"][(si, ti)][st:st + dv2.W]                       # [100, 24], may hold NaN
        app_in = np.nan_to_num(full, nan=0.0).astype(np.float32)           # what an app could send
        core_in = np.concatenate([app_in[:, dv2.FSR_IDX], np.ones((dv2.W, len(dv2.FSR_IDX)), np.float32)], 1)
        want = core1(core_in[None], training=False)
        got_p, got_e = verify_export.run(interp, app_in)
        diffs.append(max(float(np.max(np.abs(got_p - want["gait_probs"].numpy()[0]))),
                         float(np.max(np.abs(got_e - want["gait_embedding"].numpy()[0])))))
    problems, facts = verify_export.verify(out)
    inv, worst = verify_export.imu_invariance(tflite, model_input)
    problems += inv
    if max(diffs) > 1e-4:
        problems.append(f"TFLite wrapper differs from the Keras core on [FSR, ones] by {max(diffs)}")
    (out / "export.json").write_text(json.dumps({
        "label": run["label"], "kind": kind, "config_sha256": digest, "git": train_ml2.git_commit(),
        "run_root": str(a.run_root), "variant": variant, "seed": seed, "epochs": epochs,
        "epochs_from": f"median best epoch of {len(best)} folds ({variant}, seeds {cfg['seeds']})",
        "subjects": [{"code": s.code, "baseline": s.baseline_label} for s in subjects],
        "train_windows_last_epoch": hist[-1]["train_windows"], "parameters": int(wrapped.count_params()),
        "tflite_bytes": len(tflite), "neutral": nrm["neutral"].tolist(),
        "empty_channels": [dv2.CHANNELS[i] for i in nrm["empty_channels"]],
        "imu_invariance_max_diff": worst, "wrapper_vs_core_max_diff": max(diffs),
        "verify_problems": problems, "verify_facts": {k: v for k, v in facts.items() if k != "ops"},
        "ops": facts.get("ops"),
        "limitation": "every validity mask is 1 in the app: a sensor that fails in the field is read as "
                      "real zeros, not masked"}, indent=2) + "\n")
    print(out)
    print(f"  {len(tflite)} bytes; IMU invariance max diff {worst}; wrapper vs core {max(diffs):.2e}")
    for p in problems:
        print(f"  FAIL  {p}")
    print("  verify: PASS" if not problems else f"  verify: FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
