# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Re-export the frozen ML-2 v2 model with a mask-aware wrapper, for app
1.0.1+ only (S13, user decision 2026-12-10). Thesis results still come from
the tag ml2-v2-frozen; this changes no frozen file.

  uv run --offline tools/model/export_ml2_masked.py --frozen-export DIR

Run it in a worktree at the tag ml2-v2-frozen with this file and
shared/model_input_v4.json copied in (untracked): the frozen config refuses
any later load_capture.py, so the core can only be reproduced at the frozen
code. export.json records this script's and the contract's SHA-256.

1. Reproduces the frozen core exactly as export_ml2.py made it (the frozen
   config, checked by train_ml2.load_config; its export variant, seed key
   and fixed_epochs), wraps it with export_ml2.wrapper and refuses unless
   the TFLite is byte-identical to the frozen export's model_a.tflite. So
   the core weights below are the frozen ones; their SHA-256 is recorded.
2. Wraps the same core for shared/model_input_v4.json: input [1, 100, 36]
   = the 24 version-3 channels, then 12 FSR validity masks (1 valid). In
   the graph, with builtin ops only:
     x      the 12 FSR inputs (the 12 IMU inputs are never read)
     m      the 12 masks
     x_f    = x * m + neutral * (1 - m)            (training's neutral fill)
     rel    = relative pressure of x over each foot's VALID channels
              (kPa = x * (max - min) + min, floored at 0, times m; per foot
              sum; / max(sum, 1 kPa); 0 below 1 kPa), as dataset_v2
     rel_f  = rel * m + neutral_rel * (1 - m)
     core([x_f, rel_f, m])
   neutral / neutral_rel are the reproduced pipeline's, and must equal the
   frozen export.json's.
3. Checks: the v4 loader mirror (shapes, builtin ops, normalization v4 with
   the frozen min/max, check.json reproduced), IMU invariance, all masks = 1
   equals the frozen TFLite, and masked inputs ignored (any finite value at a
   masked channel gives the same output).

Writes <out-root>/STUDY-v2-dev-N10-ml2-masked-export-<time>/ (outside the
repo): model_a.tflite, normalization.json (v4), check.json, export.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_ml2  # noqa: E402

ROOT = HERE.parents[1]
MODEL_INPUT_V4 = ROOT / "shared" / "model_input_v4.json"


def _mask_fill_class():
    import tensorflow as tf

    class _MaskFill(tf.keras.layers.Layer):
        """[v, m] -> v * m + fill * (1 - m) (builtin MUL, SUB, ADD)."""

        def __init__(self, fill, **kw):
            super().__init__(**kw)
            self.fill = [float(f) for f in fill]

        def call(self, inputs):
            v, m = inputs
            f = tf.constant(self.fill, dtype=v.dtype)
            return v * m + f * (1.0 - m)

        def get_config(self):
            return {**super().get_config(), "fill": self.fill}
    return _MaskFill


def masked_wrapper(core, tf, dv2, mins, maxs, neutral_fsr, neutral_rel):
    import export_ml2
    n_ch, n_f = len(dv2.CHANNELS), len(dv2.FSR_IDX)
    width = n_ch + n_f
    inp = tf.keras.Input(shape=(dv2.W, width), batch_size=1, name="window")
    kx = np.zeros((width, n_f), np.float32)
    km = np.zeros((width, n_f), np.float32)
    for j, i in enumerate(dv2.FSR_IDX):
        kx[i, j] = 1.0
        km[n_ch + j, j] = 1.0
    take_x, w_x = export_ml2._fixed_conv(tf, "fsr", kx)
    take_m, w_m = export_ml2._fixed_conv(tf, "masks", km)
    x, m = take_x(inp), take_m(inp)
    MaskFill = _mask_fill_class()
    x_f = MaskFill(neutral_fsr, name="fsr_filled")([x, m])
    lo = np.asarray(mins, np.float32)[dv2.FSR_IDX]
    hi = np.asarray(maxs, np.float32)[dv2.FSR_IDX]
    kd = np.diag(hi - lo).astype(np.float32)
    den, w_den = export_ml2._fixed_conv(tf, "kpa", kd, lo)
    pos = tf.keras.layers.Multiply(name="kpa_valid")([tf.keras.layers.ReLU(name="kpa_pos")(den(x)), m])
    ks = np.zeros((n_f, 2), np.float32)
    ke = np.zeros((2, n_f), np.float32)
    for f, side in enumerate(("L", "R")):
        for i in dv2.FOOT_FSR[side]:
            ks[dv2.FSR_IDX.index(i), f] = 1.0
            ke[f, dv2.FSR_IDX.index(i)] = 1.0
    fsum, w_sum = export_ml2._fixed_conv(tf, "foot_sum", ks)
    fexp, w_exp = export_ml2._fixed_conv(tf, "foot_expand", ke)
    rel = export_ml2.RelDivide(dv2.REL_EPS_KPA, name="relative")([pos, fexp(fsum(pos))])
    rel_f = MaskFill(neutral_rel, name="relative_filled")([rel, m])
    model = tf.keras.Model(inp, core(tf.keras.layers.Concatenate(axis=2, name="core_input")([x_f, rel_f, m])),
                           name="model_a_ml2_masked")
    for layer, w in ((take_x, w_x), (take_m, w_m), (den, w_den), (fsum, w_sum), (fexp, w_exp)):
        layer.set_weights(w)
    return model


def weights_sha256(model) -> str:
    h = hashlib.sha256()
    for w in model.get_weights():
        h.update(np.ascontiguousarray(w, dtype=np.float32).tobytes())
    return h.hexdigest()


def reproduce(frozen_export: Path):
    """(cfg, digest, run, subjects, spec, nrm, core1, tf, dv2) with the
    frozen core reproduced and proven byte-identical."""
    ex = json.loads((frozen_export / "export.json").read_text())
    run = json.loads((Path(ex["run_root"]) / "run.json").read_text())
    cfg, digest = train_ml2.load_config(Path(run["config"]))
    if digest != ex["config_sha256"] or cfg.get("stage") != "final":
        raise SystemExit("the frozen export was not made with the final config")
    data = train_ml2.check_data(run)
    tf = train_ml2._tf(cfg["threads"])
    import export_ml2
    import model_a
    dv2 = train_ml2._dv2()
    exc = cfg["export"]
    subjects, _ = train_ml2.load(cfg, data)
    every = list(range(len(subjects)))
    spec = train_ml2.input_spec(cfg, exc["variant"])
    keep = train_ml2.keep_trial_fn(cfg, exc["variant"])
    core, _, _, nrm = train_ml2.train_model(cfg, subjects, every, None, spec, cfg["variants"][exc["variant"]]["gate"],
                                            keep, [exc["seed"], 999], int(cfg["fixed_epochs"]))
    core1 = model_a.build(dv2.W, spec.width, batch_size=1)
    core1.set_weights(core.get_weights())
    frozen_tfl = export_ml2.to_tflite(export_ml2.wrapper(core1, tf, dv2, spec.rel, nrm["mins"], nrm["maxs"]), tf)
    shipped = (frozen_export / "model_a.tflite").read_bytes()
    if frozen_tfl != shipped:
        raise SystemExit("the reproduced frozen TFLite differs from the frozen export: weights not proven")
    if (nrm["neutral"].tolist() != ex["neutral"] or nrm["neutral_rel"].tolist() != ex["neutral_rel"]):
        raise SystemExit("the reproduced neutral values differ from the frozen export.json")
    return cfg, digest, run, ex, subjects, spec, keep, nrm, core1, shipped, tf, dv2


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frozen-export", type=Path, required=True)
    ap.add_argument("--out-root", type=Path, default=train_ml2.DEFAULT_OUT)
    a = ap.parse_args(argv)
    out_root = train_ml2.paths.outside_repo(a.out_root, "exported models")
    cfg, digest, run, ex, subjects, spec, keep, nrm, core1, shipped, tf, dv2 = reproduce(a.frozen_export)
    import export_ml2
    import export_model_a
    import preprocess
    import verify_export
    v4 = json.loads(MODEL_INPUT_V4.read_text())
    if v4["channels"] != list(dv2.CHANNELS):
        raise SystemExit("model_input_v4.json channels differ from the pipeline's")
    fsr = dv2.FSR_IDX
    model = masked_wrapper(core1, tf, dv2, nrm["mins"], nrm["maxs"], nrm["neutral"][fsr], nrm["neutral_rel"])
    tfl = export_ml2.to_tflite(model, tf)
    problems = []
    names36 = v4["channels"] + v4["validityChannels"]
    p, interp = verify_export.check_tflite(tfl, {"windowSamples": v4["windowSamples"], "channels": names36})
    problems += p
    frozen = tf.lite.Interpreter(model_content=shipped)
    frozen.allocate_tensors()
    rng = np.random.default_rng(4)
    # masks = 1 equals the frozen model; masked values are ignored
    d_frozen, d_ignored = 0.0, 0.0
    for _ in range(40):
        x24 = rng.uniform(-0.2, 1.1, (dv2.W, len(dv2.CHANNELS))).astype(np.float32)
        ones = np.concatenate([x24, np.ones((dv2.W, len(fsr)), np.float32)], 1)
        a_p, a_e = verify_export.run(interp, ones)
        f_p, f_e = verify_export.run(frozen, x24)
        d_frozen = max(d_frozen, float(np.abs(a_p - f_p).max()), float(np.abs(a_e - f_e).max()))
        m = (rng.uniform(0, 1, len(fsr)) > 0.3).astype(np.float32)
        x1 = np.concatenate([x24, np.tile(m, (dv2.W, 1))], 1)
        x2 = x1.copy()
        for j, i in enumerate(fsr):
            if m[j] == 0:
                x2[:, i] = rng.uniform(-50, 50, dv2.W)
        p1, e1 = verify_export.run(interp, x1)
        p2, e2 = verify_export.run(interp, x2)
        d_ignored = max(d_ignored, float(np.abs(p1 - p2).max()), float(np.abs(e1 - e2).max()))
    if d_frozen > 1e-5:
        problems.append(f"masks = 1 differs from the frozen TFLite by {d_frozen}")
    if d_ignored > 1e-5:
        problems.append(f"a masked channel's value changes the output by {d_ignored}")
    inv, inv_worst = verify_export.imu_invariance(tfl, {"windowSamples": v4["windowSamples"], "channels": names36})
    problems += inv

    tag = run["label"].replace(" ", "-").replace("=", "")
    out = out_root / f"{tag}-ml2-masked-export-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    (out / "model_a.tflite").write_bytes(tfl)
    norm = preprocess.normalization_json(nrm["mins"].tolist(), nrm["maxs"].tolist(), v4,
                                         f"[{run['label']}] The frozen ML-2 v2 normalization (same min/max as "
                                         f"{a.frozen_export.name}), version 4 for the mask-aware re-export. "
                                         "Made by tools/model/export_ml2_masked.py.")
    frozen_norm = json.loads((a.frozen_export / "normalization.json").read_text())
    if norm["min"] != frozen_norm["min"] or norm["max"] != frozen_norm["max"]:
        problems.append("normalization min/max differ from the frozen export's")
    (out / "normalization.json").write_text(json.dumps(norm, indent=2) + "\n")
    rows, baseline = export_model_a.fixture_check({**v4, "channels": v4["channels"]})
    window24 = np.asarray(preprocess.apply(rows, baseline, norm["min"], norm["max"]), np.float32)
    masks = [1.0] * len(fsr)
    masks[2] = 0.0                                   # L fsr2 masked: the check exercises the mask path
    window = np.concatenate([window24, np.tile(np.asarray(masks, np.float32), (dv2.W, 1))], 1)
    window[:, fsr[2]] = 0.0                          # the app writes 0 at a masked channel
    probs, emb = verify_export.run(interp, window)
    (out / "check.json").write_text(json.dumps({
        "version": v4["version"],
        "about": f"[{run['label']}] The capture fixture's first rows (TEST- data), its calibration baseline, the "
                 "masks below (L_fsr2 masked), the [100, 36] window (24 preprocessed with normalization.json, the "
                 "masked channel written as 0, then the masks), and this model's outputs from Python TFLite. The "
                 "app's model check must reproduce them.",
        "rows": rows, "baseline": baseline, "masks": masks, "window": [[float(v) for v in r] for r in window],
        "gait_probs": [float(v) for v in probs], "gait_embedding": [float(v) for v in emb]}) + "\n")
    export = {
        "label": run["label"], "what": "mask-aware re-export of the frozen ML-2 v2 core for app 1.0.1+ only; "
                                      "thesis results come from the tag ml2-v2-frozen",
        "config_sha256": digest, "git": train_ml2.git_commit(), "frozen_export": str(a.frozen_export.resolve()),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "model_input_v4_sha256": hashlib.sha256(MODEL_INPUT_V4.read_bytes()).hexdigest(),
        "frozen_tflite_sha256": hashlib.sha256(shipped).hexdigest(),
        "reproduced_frozen_tflite_identical": True,
        "core_weights_sha256": weights_sha256(core1),
        "tflite_sha256": hashlib.sha256(tfl).hexdigest(), "tflite_bytes": len(tfl),
        "model_input": "shared/model_input_v4.json", "input": [1, dv2.W, len(names36)],
        "neutral_fsr": nrm["neutral"][fsr].tolist(), "neutral_rel": nrm["neutral_rel"].tolist(),
        "masks_one_vs_frozen_max_diff": d_frozen, "masked_value_ignored_max_diff": d_ignored,
        "imu_invariance_max_diff": inv_worst, "ops": verify_export.model_ops(tfl), "problems": problems}
    (out / "export.json").write_text(json.dumps(export, indent=2) + "\n")
    print(out)
    for k in ("core_weights_sha256", "masks_one_vs_frozen_max_diff", "masked_value_ignored_max_diff",
              "imu_invariance_max_diff"):
        print(f"  {k}: {export[k]}")
    for p_ in problems:
        print(f"  FAIL  {p_}")
    print("  PASS" if not problems else f"  FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
