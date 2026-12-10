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

With relative pressure (ML-2 v2 candidate v2_rel) the wrapper also computes,
from the 12 FSR inputs, with fixed non-trainable 1x1 convolutions and builtin
elementwise ops: kPa = x * (max - min) + min (the inverse of the app's
min-max), floored at 0; each foot's sum; relative = kPa / max(sum, 1 kPa),
0 where the sum is below 1 kPa; the core then gets [FSR 12, relative 12,
masks 12].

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


def _fixed_conv(tf, name, kernel, bias=None):
    layer = tf.keras.layers.Conv1D(kernel.shape[1], 1, use_bias=bias is not None, trainable=False, name=name)
    return layer, [kernel[None].astype(np.float32)] + ([bias.astype(np.float32)] if bias is not None else [])


def wrapper(core, tf, dv2, rel: bool = False, mins=None, maxs=None):
    """[1, 100, 24] app input -> the core's [FSR 12, masks 12] input, or with
    [rel] [FSR 12, relative 12, masks 12] (mins/maxs: the exported min-max)."""
    n_ch, n_f = len(dv2.CHANNELS), len(dv2.FSR_IDX)
    inp = tf.keras.Input(shape=(dv2.W, n_ch), batch_size=1, name="window")
    k = np.zeros((n_ch, 2 * n_f), dtype=np.float32)
    for j, i in enumerate(dv2.FSR_IDX):
        k[i, j] = 1.0
    b = np.zeros(2 * n_f, dtype=np.float32)
    b[n_f:] = 1.0
    sel, w_sel = _fixed_conv(tf, "imu_zero", k, b)
    both = sel(inp)                                     # [FSR 12, ones 12]
    pending = [(sel, w_sel)]
    if not rel:
        x = both
    else:
        lo = np.asarray(mins, dtype=np.float32)[dv2.FSR_IDX]
        hi = np.asarray(maxs, dtype=np.float32)[dv2.FSR_IDX]
        kd = np.zeros((2 * n_f, n_f), dtype=np.float32)
        for j in range(n_f):
            kd[j, j] = hi[j] - lo[j]
        den, w_den = _fixed_conv(tf, "kpa", kd, lo)        # FSR -> baseline-subtracted kPa
        pos = tf.keras.layers.ReLU(name="kpa_pos")(den(both))   # kd reads only the FSR half
        ks = np.zeros((n_f, 2), dtype=np.float32)
        ke = np.zeros((2, n_f), dtype=np.float32)
        for f, side in enumerate(("L", "R")):
            for i in dv2.FOOT_FSR[side]:
                ks[dv2.FSR_IDX.index(i), f] = 1.0
                ke[f, dv2.FSR_IDX.index(i)] = 1.0
        fsum, w_sum = _fixed_conv(tf, "foot_sum", ks)
        fexp, w_exp = _fixed_conv(tf, "foot_expand", ke)
        tot = fexp(fsum(pos))
        relv = RelDivide(dv2.REL_EPS_KPA, name="relative")([pos, tot])
        ksel_f = np.zeros((2 * n_f, n_f), dtype=np.float32)
        ksel_o = np.zeros((2 * n_f, n_f), dtype=np.float32)
        for j in range(n_f):
            ksel_f[j, j] = 1.0
            ksel_o[n_f + j, j] = 1.0
        take_f, w_tf = _fixed_conv(tf, "fsr_part", ksel_f)
        take_o, w_to = _fixed_conv(tf, "mask_part", ksel_o)
        x = tf.keras.layers.Concatenate(axis=2, name="core_input")([take_f(both), relv, take_o(both)])
        pending += [(den, w_den), (fsum, w_sum), (fexp, w_exp), (take_f, w_tf), (take_o, w_to)]
    model = tf.keras.Model(inp, core(x), name="model_a_ml2")
    for layer, w in pending:
        layer.set_weights(w)
    return model


def _rel_divide_class():
    import tensorflow as tf

    class _RelDivide(tf.keras.layers.Layer):
        """pos / max(tot, eps), 0 where tot < eps (builtin MAXIMUM, DIV,
        GREATER_EQUAL, CAST, MUL)."""

        def __init__(self, eps, **kw):
            super().__init__(**kw)
            self.eps = float(eps)

        def call(self, inputs):
            pos, tot = inputs
            safe = tf.maximum(tot, self.eps)
            on = tf.cast(tf.greater_equal(tot, self.eps), pos.dtype)
            return pos / safe * on

        def get_config(self):
            return {**super().get_config(), "eps": self.eps}
    return _RelDivide


def RelDivide(eps, name):  # noqa: N802
    return _rel_divide_class()(eps, name=name)


def to_tflite(model, tf) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        model.export(tmp, verbose=False)
        conv = tf.lite.TFLiteConverter.from_saved_model(tmp)
        conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
        return conv.convert()


def selftest() -> bool:
    """No data: a random core behind both wrappers, TFLite vs numpy (the
    training path's dataset_v2.relative_pressure), on random windows that
    include feet with a near-zero and an exactly-zero load; plus IMU
    invariance and builtin ops only."""
    tf = train_ml2._tf(4)
    import model_a
    import preprocess
    import verify_export
    dv2 = train_ml2._dv2()
    model_input = preprocess.load_json(preprocess.MODEL_INPUT)
    rng = np.random.default_rng(0)
    n_ch, n_f = len(dv2.CHANNELS), len(dv2.FSR_IDX)
    mins = rng.uniform(-30, 0, n_ch).astype(np.float32)
    maxs = (mins + rng.uniform(50, 400, n_ch)).astype(np.float32)
    ok = True
    for rel in (False, True):
        model_a.seed_everything(7)
        core = model_a.build(dv2.W, (3 if rel else 2) * n_f, batch_size=1)
        tfl = to_tflite(wrapper(core, tf, dv2, rel, mins, maxs), tf)
        interp = tf.lite.Interpreter(model_content=tfl)
        interp.allocate_tensors()
        worst = 0.0
        for k in range(12):
            x = rng.uniform(-0.2, 1.1, (dv2.W, n_ch)).astype(np.float32)
            if k % 3 == 1:   # left foot at exactly 0 kPa (normalised value of 0 kPa), right near zero
                for i in dv2.FOOT_FSR["L"]:
                    x[:, i] = (0.0 - mins[i]) / (maxs[i] - mins[i])
                for i in dv2.FOOT_FSR["R"]:
                    x[:, i] = (0.1 - mins[i]) / (maxs[i] - mins[i])
            f_in = x[:, dv2.FSR_IDX]
            parts = [f_in]
            if rel:
                r = dv2.relative_pressure(f_in[None], np.ones((1, n_f), bool), mins[dv2.FSR_IDX],
                                          maxs[dv2.FSR_IDX])[0]
                if k % 3 == 1:
                    ok &= bool(np.all(r == 0.0))
                parts.append(r)
            want = core(np.concatenate(parts + [np.ones((dv2.W, n_f), np.float32)], 1)[None], training=False)
            got_p, got_e = verify_export.run(interp, x)
            worst = max(worst, float(np.max(np.abs(got_p - want["gait_probs"].numpy()[0]))),
                        float(np.max(np.abs(got_e - want["gait_embedding"].numpy()[0]))))
        inv, inv_worst = verify_export.imu_invariance(tfl, model_input)
        ops = verify_export.model_ops(tfl)
        odd = [o for o in ops if o.startswith("Flex") or o in ("CUSTOM", "DELEGATE")]
        good = worst <= 1e-4 and not inv and not odd
        ok &= good
        print(f"{'PASS' if good else 'FAIL'} wrapper rel={rel}: TFLite vs numpy+core max diff {worst:.2e}, "
              f"IMU invariance {inv_worst}, non-builtin ops {odd or 'none'}")
    print("PASS a foot at 0 kPa gives relative 0" if ok else "FAIL")
    return ok


def main(argv: list[str]) -> int:
    if argv[:1] == ["--selftest"]:
        return 0 if selftest() else 1
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-root", type=Path, required=True)
    ap.add_argument("--out-root", type=Path, default=train_ml2.DEFAULT_OUT)
    a = ap.parse_args(argv)
    run = json.loads((a.run_root / "run.json").read_text())
    cfg, digest = train_ml2.load_config(Path(run["config"]))
    if digest != run["config_sha256"]:
        raise SystemExit("config changed since prep")
    if cfg.get("stage") != "final":
        raise SystemExit("export needs a run of the final (stage 'final') config")
    data = train_ml2.check_data(run)
    out_root = train_ml2.paths.outside_repo(a.out_root, "exported models")
    tf = train_ml2._tf(cfg["threads"])
    import export_model_a
    import model_a
    import preprocess
    import verify_export
    dv2 = train_ml2._dv2()
    ex = cfg["export"]
    variant, seed = ex["variant"], ex["seed"]
    epochs = int(cfg["fixed_epochs"])
    subjects, kind = train_ml2.load(cfg, data)
    every = list(range(len(subjects)))
    spec = train_ml2.input_spec(cfg, variant)
    gate = cfg["variants"][variant]["gate"]
    keep = train_ml2.keep_trial_fn(cfg, variant)
    print(f"[{run['label']}] training {variant} on {len(subjects)} subjects for {epochs} epochs "
          f"(the frozen fixed_epochs: {cfg['selection']['fixed_epochs_from']})")
    core, hist, _, nrm = train_ml2.train_model(cfg, subjects, every, None, spec, gate, keep, [seed, 999], epochs)
    core1 = model_a.build(dv2.W, spec.width, batch_size=1)
    core1.set_weights(core.get_weights())
    wrapped = wrapper(core1, tf, dv2, spec.rel, nrm["mins"], nrm["maxs"])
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
    w = dv2.windows(subjects, every, gate, cfg["window"]["max_masked_fsr_per_foot"], keep_trial=keep)
    pick = np.linspace(0, len(w) - 1, min(64, len(w))).astype(int)
    diffs = []
    for k in pick:
        si, ti, st = int(w.subject[k]), int(w.trial[k]), int(w.start[k])
        full = nrm["normed"][(si, ti)][st:st + dv2.W]                       # [100, 24], may hold NaN
        app_in = np.nan_to_num(full, nan=0.0).astype(np.float32)           # what an app could send
        f_in = app_in[:, dv2.FSR_IDX]
        parts = [f_in]
        if spec.rel:
            parts.append(dv2.relative_pressure(f_in[None], np.ones((1, len(dv2.FSR_IDX)), bool),
                                               nrm["mins"][dv2.FSR_IDX], nrm["maxs"][dv2.FSR_IDX])[0])
        core_in = np.concatenate(parts + [np.ones((dv2.W, len(dv2.FSR_IDX)), np.float32)], 1)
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
        "epochs_from": cfg["selection"]["fixed_epochs_from"], "relative_pressure": spec.rel,
        "data_sha256": run["data_sha256"],
        "subjects": [{"code": s.code, "baseline": s.baseline_label} for s in subjects],
        "train_windows_last_epoch": hist[-1]["train_windows"], "parameters": int(wrapped.count_params()),
        "tflite_bytes": len(tflite), "neutral": nrm["neutral"].tolist(),
        "empty_channels": [dv2.CHANNELS[i] for i in nrm["empty_channels"]],
        "imu_invariance_max_diff": worst, "neutral_rel": (nrm["neutral_rel"].tolist()
                                                          if nrm.get("neutral_rel") is not None else None), "wrapper_vs_core_max_diff": max(diffs),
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
