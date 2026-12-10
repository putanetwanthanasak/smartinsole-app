# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Checks an ML-2 export against the training pipeline on the real windows.

  uv run --offline tools/model/verify_ml2_real.py --export EXPORT_DIR --out OUT.md

export_ml2.py's own "wrapper vs core" check builds the core's input itself
(NaN -> 0, masks 1) on 64 windows. This tool compares the SHIPPED
model_a.tflite with what training actually feeds the model
(train_ml2.gather_fold, i.e. dataset_v2.gather), on every window of the
run's subjects:

1. Reproducibility: retrains the export exactly as export_ml2.py does
   (frozen config, same seed key, fixed_epochs) and compares the wrapped
   TFLite bytes, and its outputs, with the shipped file.
2. Contract: input [1, 100, 24] float32; outputs gait_probs [1, 5] and
   gait_embedding [1, 32]; normalization.json min/max = the training
   pipeline's fit over the same subjects.
3. App preprocessing on real rows: preprocess.apply(raw rows, the subject's
   baseline, normalization.json) gives the training pipeline's normalised
   FSR values (tolerance 1e-6, the app's window tolerance).
4. Outputs: the shipped TFLite on the app-style window vs the retrained
   Keras core on gather_fold's input.
   A. windows with no masked FSR channel: must match (<= 1e-4, the app's
      output tolerance) with the same argmax;
   B. windows with masked FSR channels: the masked channel is given its
      neutral value (exactly what training put there), so the only
      difference is the app's constant mask = 1 and the relative pressure
      including that channel. Reported, not a pass criterion: it measures
      the documented limitation (export.json "limitation").

Writes OUT.md and OUT.json (outside the repo, never overwritten). Numbers
stay out of the repo. Exits 1 if 1-3 or 4A fail.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_ml2  # noqa: E402

OUTPUT_TOL = 1e-4
WINDOW_TOL = 1e-6


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", type=Path, required=True, help="the export folder (export.json etc.)")
    ap.add_argument("--out", type=Path, required=True, help="OUT.md (OUT.json next to it)")
    a = ap.parse_args(argv)
    out_md = train_ml2.paths.new_file(a.out, "the check report")
    out_json = train_ml2.paths.new_file(out_md.with_suffix(".json"), "the check JSON")

    ex = json.loads((a.export / "export.json").read_text())
    run_root = Path(ex["run_root"])
    run = json.loads((run_root / "run.json").read_text())
    cfg, digest = train_ml2.load_config(Path(run["config"]))      # code hashes + .sha256
    problems, facts = [], {"export": str(a.export.resolve()), "config_sha256": digest}
    if digest != run["config_sha256"] or digest != ex["config_sha256"]:
        raise SystemExit("the export, its run and the config disagree on the config digest")
    data = train_ml2.check_data(run)
    tf = train_ml2._tf(cfg["threads"])
    import export_ml2
    import model_a
    import preprocess
    import verify_export
    dv2 = train_ml2._dv2()

    # 1. Retrain exactly as export_ml2.py does.
    exc = cfg["export"]
    variant, seed, epochs = exc["variant"], exc["seed"], int(cfg["fixed_epochs"])
    subjects, _ = train_ml2.load(cfg, data)
    if [s.code for s in subjects] != [s["code"] for s in ex["subjects"]]:
        raise SystemExit("the export's subjects differ from the data's")
    every = list(range(len(subjects)))
    spec = train_ml2.input_spec(cfg, variant)
    gate = cfg["variants"][variant]["gate"]
    keep = train_ml2.keep_trial_fn(cfg, variant)
    core, hist, _, nrm = train_ml2.train_model(cfg, subjects, every, None, spec, gate, keep, [seed, 999], epochs)
    core1 = model_a.build(dv2.W, spec.width, batch_size=1)
    core1.set_weights(core.get_weights())
    again = export_ml2.to_tflite(export_ml2.wrapper(core1, tf, dv2, spec.rel, nrm["mins"], nrm["maxs"]), tf)
    shipped = (a.export / "model_a.tflite").read_bytes()
    facts["tflite_sha256_shipped"] = hashlib.sha256(shipped).hexdigest()
    facts["tflite_sha256_retrained"] = hashlib.sha256(again).hexdigest()
    facts["tflite_bytes_identical"] = shipped == again
    facts["train_windows_last_epoch"] = hist[-1]["train_windows"]
    if hist[-1]["train_windows"] != ex["train_windows_last_epoch"]:
        problems.append(f"retraining saw {hist[-1]['train_windows']} windows, the export "
                        f"{ex['train_windows_last_epoch']}")

    # 2. Contract.
    interp = tf.lite.Interpreter(model_content=shipped)
    interp.allocate_tensors()
    i0 = interp.get_input_details()[0]
    outs = sorted((list(map(int, d["shape"])), np.dtype(d["dtype"]).name) for d in interp.get_output_details())
    facts["input"] = [list(map(int, i0["shape"])), np.dtype(i0["dtype"]).name]
    facts["outputs"] = outs
    if facts["input"] != [[1, dv2.W, len(dv2.CHANNELS)], "float32"]:
        problems.append(f"input is {facts['input']}, not [[1, {dv2.W}, {len(dv2.CHANNELS)}], float32]")
    if outs != [([1, 5], "float32"), ([1, 32], "float32")]:
        problems.append(f"outputs are {outs}")
    norm = json.loads((a.export / "normalization.json").read_text())
    dmin = float(np.max(np.abs(np.asarray(norm["min"]) - nrm["mins"])))
    dmax = float(np.max(np.abs(np.asarray(norm["max"]) - nrm["maxs"])))
    facts["normalization_vs_pipeline"] = max(dmin, dmax)
    if max(dmin, dmax) > 1e-9:
        problems.append(f"normalization.json differs from the pipeline's min/max by {max(dmin, dmax)}")
    if norm["channels"] != list(dv2.CHANNELS):
        problems.append("normalization.json channel order differs from the pipeline's")

    retr = tf.lite.Interpreter(model_content=again)
    retr.allocate_tensors()

    # 3 + 4. Every window of every subject (no augmentation).
    w = dv2.windows(subjects, every, gate, cfg["window"]["max_masked_fsr_per_foot"], keep_trial=keep)
    x_train = train_ml2.gather_fold(w, nrm, spec)                     # what training feeds the core
    ref_p = np.concatenate([core(x_train[i:i + 512], training=False)["gait_probs"].numpy()
                            for i in range(0, len(x_train), 512)])
    ref_e = np.concatenate([core(x_train[i:i + 512], training=False)["gait_embedding"].numpy()
                            for i in range(0, len(x_train), 512)])
    fsr = dv2.FSR_IDX
    neutral = nrm["neutral"]
    win_diff, groups = 0.0, {"A": [], "B": []}
    retr_diff, rot_seen = 0.0, {}
    for k in range(len(w)):
        si, ti, st = int(w.subject[k]), int(w.trial[k]), int(w.start[k])
        s, tr = subjects[si], subjects[si].trials[ti]
        rot_seen.setdefault((s.code, tr.label, tr.rotation), 0)
        rot_seen[(s.code, tr.label, tr.rotation)] += 1
        raw = tr.rows[st:st + dv2.W] + s.baseline                      # the app's raw kPa / g / dps
        base = np.nan_to_num(s.baseline, nan=0.0)
        raw = np.where(np.isnan(raw), 0.0, raw)                         # IMU gaps; FSR checked below
        app = np.asarray(preprocess.apply(raw.tolist(), base.tolist(), norm["min"], norm["max"]),
                         dtype=np.float32)
        m = w.masked[k]
        ok_ch = [i for i in fsr if not m[i]]
        pipe = nrm["normed"][(si, ti)][st:st + dv2.W]
        if ok_ch:
            win_diff = max(win_diff, float(np.max(np.abs(app[:, ok_ch] - pipe[:, ok_ch]))))
        masked_fsr = [i for i in fsr if m[i]]
        for i in masked_fsr:                                            # what training put there
            app[:, i] = neutral[i]
        got_p, got_e = verify_export.run(interp, app)
        d = max(float(np.max(np.abs(got_p - ref_p[k]))), float(np.max(np.abs(got_e - ref_e[k]))))
        groups["B" if masked_fsr else "A"].append((d, int(got_p.argmax() == ref_p[k].argmax()),
                                                   float(np.max(np.abs(got_p - ref_p[k])))))
        if k % 7 == 0:                                                  # shipped vs retrained TFLite
            r_p, r_e = verify_export.run(retr, app)
            retr_diff = max(retr_diff, float(np.max(np.abs(r_p - got_p))), float(np.max(np.abs(r_e - got_e))))
    facts["windows"] = int(len(w))
    facts["app_window_vs_pipeline_fsr"] = win_diff
    facts["shipped_vs_retrained_tflite_outputs"] = retr_diff
    if win_diff > WINDOW_TOL:
        problems.append(f"app preprocessing differs from the pipeline's normalised FSR by {win_diff}")
    if retr_diff > OUTPUT_TOL:
        problems.append(f"the shipped TFLite differs from the retrained one by {retr_diff}")
    for g in ("A", "B"):
        v = groups[g]
        facts[f"group_{g}"] = {"windows": len(v),
                               "max_diff": max((x[0] for x in v), default=0.0),
                               "max_prob_diff": max((x[2] for x in v), default=0.0),
                               "argmax_agree_pct": 100.0 * sum(x[1] for x in v) / len(v) if v else None}
    A = facts["group_A"]
    if A["windows"] == 0:
        problems.append("no window without a masked FSR channel")
    elif A["max_diff"] > OUTPUT_TOL or A["argmax_agree_pct"] != 100.0:
        problems.append(f"unmasked windows: TFLite vs pipeline max diff {A['max_diff']}, "
                        f"argmax agreement {A['argmax_agree_pct']} %")
    in_toe = [k for k in rot_seen if k[1] == "rotated_foot" and k[2] == "in_toeing"]
    facts["in_toeing_windows_used"] = len(in_toe)
    if in_toe:
        problems.append(f"in-toeing trials reached the windows: {in_toe}")
    facts["rotated_foot_rotations_used"] = sorted({k[2] for k in rot_seen if k[1] == "rotated_foot"})
    facts["problems"] = problems

    out_json.write_text(json.dumps(facts, indent=2) + "\n")
    B = facts["group_B"]
    L = [f"# ML-2 export vs training pipeline, real windows [{ex['label']}]", "",
         f"Export `{facts['export']}`; frozen config `{digest}`; run `{run_root}`.", "",
         "| check | result |", "|---|---|",
         f"| retrained TFLite bytes identical to the shipped file | {facts['tflite_bytes_identical']} |",
         f"| shipped vs retrained TFLite outputs, max diff (every 7th window) | {retr_diff:.2e} |",
         f"| input | {facts['input']} |", f"| outputs | {outs} |",
         f"| normalization.json vs pipeline min/max, max diff | {facts['normalization_vs_pipeline']:.2e} |",
         f"| app preprocess.apply vs pipeline normalised FSR (unmasked channels), max diff | {win_diff:.2e} |",
         f"| windows (all subjects, no gate, in-toeing excluded) | {facts['windows']} |",
         f"| in-toeing trials reaching the windows | {facts['in_toeing_windows_used']} |",
         f"| rotated_foot rotations used | {facts['rotated_foot_rotations_used']} |",
         f"| A: windows with no masked FSR: count / max diff / argmax agreement | {A['windows']} / "
         f"{A['max_diff']:.2e} / {A['argmax_agree_pct']} % |",
         f"| B: windows with masked FSR (app mask = 1, neutral value): count / max prob diff / argmax agreement "
         f"| {B['windows']} / {B['max_prob_diff']:.3f} / "
         + (f"{B['argmax_agree_pct']:.1f} % |" if B["argmax_agree_pct"] is not None else "– |"),
         "", "B is not a pass criterion: it measures the documented limitation that the app sets every "
         "validity mask to 1 (a sensor masked in training is read as data in the app).", "",
         "**PASS**" if not problems else "**FAIL**: " + "; ".join(problems), ""]
    out_md.write_text("\n".join(L))
    print("\n".join(L))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
