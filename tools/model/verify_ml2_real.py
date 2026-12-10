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

S13 (app 1.0.1+, the mask-aware re-export, tools/model/export_ml2_masked.py)
adds two steps around the app's own code (mobile/tool/s13_dump_test.dart):

  --dump-windows DIR   writes DIR/windows.json: every candidate window of
                       the export's subjects (no gate, no masked-window
                       drop), each with training's FSR masks, where they
                       come from (baseline / clean_v2 whole-trial mask / QC
                       blank), and whether training kept it. No retraining.
  --masked-export DIR --app-inputs DIR
                       reads the app's 36-wide inputs for those windows
                       (app_inputs.f32, app_windows.json, app_baselines.json)
                       and checks, for every window training kept, the
                       app's masks against training's, the app's normalised
                       values against the pipeline's on unmasked channels,
                       and the re-exported TFLite on the app's input against
                       the Keras core on gather_fold (<= 1e-5, same class),
                       all-valid and masked windows reported apart. Also:
                       mask agreement per source, toe-walking heel masks,
                       the run trigger and the > 3 rule on every window, and
                       the app baselines against baseline_v2.json.

Run both from a worktree at the tag ml2-v2-frozen (train_ml2.load_config
checks the frozen file hashes), with this file, export_ml2_masked.py and
shared/model_input_v4.json copied in.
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
    ap.add_argument("--dump-windows", type=Path, help="S13: write the window list here and stop")
    ap.add_argument("--masked-export", type=Path, help="S13: the mask-aware re-export folder")
    ap.add_argument("--app-inputs", type=Path, help="S13: mobile/tool/s13_dump_test.dart's output folder")
    a = ap.parse_args(argv)
    if a.dump_windows:
        return dump_windows(a)
    if a.masked_export or a.app_inputs:
        if not (a.masked_export and a.app_inputs):
            raise SystemExit("--masked-export and --app-inputs go together")
        return check_app(a)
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


# --- S13: the app's own preprocessing on every dev window ------------------------------

APP_TOL = 1e-5          # S13 pass criterion: re-exported TFLite vs Keras core
SOURCES = ("baseline", "whole_trial", "qc")


def _frozen_setup(a):
    ex = json.loads((a.export / "export.json").read_text())
    run_root = Path(ex["run_root"])
    run = json.loads((run_root / "run.json").read_text())
    cfg, digest = train_ml2.load_config(Path(run["config"]))
    if digest != run["config_sha256"] or digest != ex["config_sha256"]:
        raise SystemExit("the export, its run and the config disagree on the config digest")
    data = train_ml2.check_data(run)
    return ex, run, cfg, digest, data


def _whole_trial_masks(dv2, session_dir: Path, trial_name: str) -> np.ndarray:
    """[n_pairs, 12] bool: clean_v2's whole-trial mask cells (fsr{k}_masked)
    on the trial's valid rows, paired exactly as dataset_v2.load_subject."""
    session = dv2.lc.load_session(session_dir, verify=False)
    (trial,) = [t for t in session.trials if t.name == trial_name]
    left = [r for r in trial.rows["L"] if r["valid"] == 1]
    right = [r for r in trial.rows["R"] if r["valid"] == 1]
    pairs = dv2.lc.pair_feet(left, right, float(dv2.MODEL_INPUT["pairing"]["toleranceMs"]))
    return np.asarray([[f.get(f"fsr{k}_masked") == 1 for f in (l, r) for k in range(6)]
                       for l, r in pairs], dtype=bool).reshape(len(pairs), 12)


def dump_windows(a) -> int:
    """Every candidate window (no gate, no masked drop) with training's masks."""
    ex, run, cfg, digest, data = _frozen_setup(a)
    dv2 = train_ml2._dv2()
    subjects, _ = train_ml2.load(cfg, data)
    variant = cfg["export"]["variant"]
    gate = cfg["variants"][variant]["gate"]
    keep = train_ml2.keep_trial_fn(cfg, variant)
    max_masked = cfg["window"]["max_masked_fsr_per_foot"]
    clean = Path(data["clean_v2"]).expanduser()
    sessions = {p.name.split("_")[0]: p for p in train_ml2.session_dirs(data["clean_v2"])}
    fsr = dv2.FSR_IDX
    out = {"about": "S13: training's windows for the app check (verify_ml2_real.py --dump-windows). "
                    "Study data: never in the repo.",
           "config_sha256": digest, "export": str(a.export.resolve()), "clean_v2": str(clean),
           "windowSamples": dv2.W, "maxMaskedFsrPerFoot": max_masked, "gate": gate,
           "subjects": [], "trials": [], "windows": []}
    for si, s in enumerate(subjects):
        sdir = sessions[s.code]
        out["subjects"].append({"code": s.code, "session": sdir.name,
                                "baseline": [None if np.isnan(v) else float(v) for v in s.baseline]})
        for ti, tr in enumerate(s.trials):
            whole = _whole_trial_masks(dv2, sdir, tr.name)
            if len(whole) != len(tr.rows):
                raise SystemExit(f"{sdir.name}/{tr.name}: pairing differs from dataset_v2")
            t_index = len(out["trials"])
            out["trials"].append({"subject": si, "trial": ti, "name": tr.name, "label": tr.label,
                                  "rotation": tr.rotation, "pairs": int(len(tr.rows)),
                                  "kept_trial": bool(keep is None or keep(s, tr))})
            cum = dv2._nan_cum(tr)
            for st in dv2._run_windows(tr, tr.run):
                m = dv2.window_masked(cum, st)
                too = bool(dv2.too_masked(m, max_masked))
                walking = bool(tr.walking[st + dv2.W - 1])
                base_nan = np.isnan(s.baseline[fsr])
                wt = whole[st:st + dv2.W].any(axis=0)
                mk = m[fsr]
                src = ["" if not mk[k] else "baseline" if base_nan[k] else "whole_trial" if wt[k] else "qc"
                       for k in range(12)]
                out["windows"].append({
                    "trial": t_index, "start": int(st), "left_ms": float(tr.left_ms[st]),
                    "masked": [bool(v) for v in mk], "source": src, "too_masked": too,
                    "walking": walking,
                    "kept": bool((keep is None or keep(s, tr)) and not too and (walking or not gate))})
    a.dump_windows.mkdir(parents=True, exist_ok=True)
    path = train_ml2.paths.new_file(a.dump_windows / "windows.json", "the window list")
    path.write_text(json.dumps(out) + "\n")
    kept = sum(w["kept"] for w in out["windows"])
    print(f"{path}: {len(out['windows'])} candidate windows, {kept} kept by training")
    return 0


def check_app(a) -> int:
    ex, run, cfg, digest, data = _frozen_setup(a)
    out_md = train_ml2.paths.new_file(a.out, "the check report")
    out_json = train_ml2.paths.new_file(out_md.with_suffix(".json"), "the check JSON")
    tf = train_ml2._tf(cfg["threads"])
    import verify_export
    dv2 = train_ml2._dv2()
    mex = json.loads((a.masked_export / "export.json").read_text())
    wl = json.loads((a.app_inputs / "windows.json").read_text())
    app = json.loads((a.app_inputs / "app_windows.json").read_text())
    app_base = json.loads((a.app_inputs / "app_baselines.json").read_text())
    if wl["config_sha256"] != digest or mex["config_sha256"] != digest:
        raise SystemExit("the window list, the masked export and the config disagree")
    n_all = len(wl["windows"])
    width = len(dv2.CHANNELS) + 12
    x_app = np.fromfile(a.app_inputs / "app_inputs.f32", dtype="<f4")
    if x_app.size != n_all * dv2.W * width or len(app["windows"]) != n_all:
        raise SystemExit("the app's dump does not match the window list")
    x_app = x_app.reshape(n_all, dv2.W, width)

    # Training's reference: retrain exactly as export_ml2.py does.
    variant = cfg["export"]["variant"]
    seed, epochs = cfg["export"]["seed"], int(cfg["fixed_epochs"])
    subjects, _ = train_ml2.load(cfg, data)
    every = list(range(len(subjects)))
    spec = train_ml2.input_spec(cfg, variant)
    gate = cfg["variants"][variant]["gate"]
    keep = train_ml2.keep_trial_fn(cfg, variant)
    core, hist, _, nrm = train_ml2.train_model(cfg, subjects, every, None, spec, gate, keep, [seed, 999], epochs)
    w = dv2.windows(subjects, every, gate, cfg["window"]["max_masked_fsr_per_foot"], keep_trial=keep)
    key = {(int(w.subject[k]), int(w.trial[k]), int(w.start[k])): k for k in range(len(w))}
    x_train = train_ml2.gather_fold(w, nrm, spec)
    ref_p = np.concatenate([core(x_train[i:i + 512], training=False)["gait_probs"].numpy()
                            for i in range(0, len(x_train), 512)])
    ref_e = np.concatenate([core(x_train[i:i + 512], training=False)["gait_embedding"].numpy()
                            for i in range(0, len(x_train), 512)])
    tfl = (a.masked_export / "model_a.tflite").read_bytes()
    facts = {"config_sha256": digest, "masked_export": str(a.masked_export.resolve()),
             "masked_tflite_sha256": hashlib.sha256(tfl).hexdigest(),
             "core_weights_sha256_export": mex["core_weights_sha256"]}
    h = hashlib.sha256()
    for wt in core.get_weights():
        h.update(np.ascontiguousarray(wt, dtype=np.float32).tobytes())
    facts["core_weights_sha256_retrained"] = h.hexdigest()
    interp = tf.lite.Interpreter(model_content=tfl)
    interp.allocate_tensors()
    problems = []
    if facts["core_weights_sha256_retrained"] != mex["core_weights_sha256"]:
        problems.append("retrained core weights differ from the masked export's")

    fsr = dv2.FSR_IDX
    groups = {"all_valid": [], "masked": []}
    disagree = {"windows": 0, "argmax_agree": 0}
    norm_diff, cells = 0.0, {"agree": 0, "train_only": {s: 0 for s in SOURCES}, "app_only": {},
                             "both_masked": 0}
    heel = {"toe_windows": 0, "heel_masked_app_not_train": 0, "heel_masked_train": 0}
    trig = {"candidates": n_all, "both_loaded": 0, "both_loaded_any": 0, "app_too_masked": 0,
            "train_too_masked": 0, "too_masked_agree": 0,
            "kept_by_training": 0, "kept_and_loaded": 0, "kept_and_loaded_any": 0}
    trials = wl["trials"]
    for i, (tw, aw) in enumerate(zip(wl["windows"], app["windows"])):
        tr = trials[tw["trial"]]
        if abs(aw["left_ms"] - tw["left_ms"]) > 1e-6:
            raise SystemExit(f"window {i}: the app's rows start elsewhere")
        tm, am = np.asarray(tw["masked"]), ~np.asarray(aw["valid"])
        trig["both_loaded"] += aw["loaded"][0] and aw["loaded"][1]
        trig["both_loaded_any"] += aw["loaded_any"][0] and aw["loaded_any"][1]
        trig["app_too_masked"] += aw["too_masked"]
        trig["train_too_masked"] += tw["too_masked"]
        trig["too_masked_agree"] += aw["too_masked"] == tw["too_masked"]
        if tr["label"] == "toe_walking":
            for k in (5, 11):
                heel["toe_windows"] += 1
                heel["heel_masked_train"] += bool(tm[k])
                heel["heel_masked_app_not_train"] += bool(am[k] and not tm[k])
        for k in range(12):
            if tm[k] == am[k]:
                cells["agree"] += 1
                cells["both_masked"] += bool(tm[k])
            elif tm[k]:
                cells["train_only"][tw["source"][k]] += 1
            else:
                why = aw["why"][k]
                cells["app_only"][why] = cells["app_only"].get(why, 0) + 1
        if not tw["kept"]:
            continue
        trig["kept_by_training"] += 1
        trig["kept_and_loaded"] += aw["loaded"][0] and aw["loaded"][1]
        trig["kept_and_loaded_any"] += aw["loaded_any"][0] and aw["loaded_any"][1]
        k = key[(tr["subject"], tr["trial"], tw["start"])]
        got_p, got_e = verify_export.run(interp, x_app[i])
        if not (tm == am).all():
            disagree["windows"] += 1
            disagree["argmax_agree"] += int(got_p.argmax() == ref_p[k].argmax())
            continue
        # Same masks: the app's normalised values on unmasked channels must
        # be the pipeline's (baselines agree there), the outputs the core's.
        pipe = nrm["normed"][(tr["subject"], tr["trial"])][tw["start"]:tw["start"] + dv2.W]
        ok = [fsr[j] for j in range(12) if not tm[j]]
        if ok:
            norm_diff = max(norm_diff, float(np.max(np.abs(x_app[i][:, ok] - pipe[:, ok]))))
        if not np.array_equal(x_app[i][:, len(dv2.CHANNELS):], np.broadcast_to(~tm, (dv2.W, 12)).astype(np.float32)):
            problems.append(f"window {i}: mask inputs are not the masks")
        d = max(float(np.max(np.abs(got_p - ref_p[k]))), float(np.max(np.abs(got_e - ref_e[k]))))
        groups["masked" if tm.any() else "all_valid"].append((d, int(got_p.argmax() == ref_p[k].argmax())))
    if trig["kept_by_training"] != len(w):
        problems.append(f"{trig['kept_by_training']} kept windows in the list, training has {len(w)}")
    facts["normalised_vs_pipeline_unmasked"] = norm_diff
    if norm_diff > WINDOW_TOL:
        problems.append(f"app normalised values differ from the pipeline's by {norm_diff}")
    for g, v in groups.items():
        facts[g] = {"windows": len(v), "max_diff": max((x[0] for x in v), default=0.0),
                    "argmax_agree_pct": 100.0 * sum(x[1] for x in v) / len(v) if v else None}
        if v and (facts[g]["max_diff"] > APP_TOL or facts[g]["argmax_agree_pct"] != 100.0):
            problems.append(f"{g}: max diff {facts[g]['max_diff']}, argmax {facts[g]['argmax_agree_pct']} %")
    facts["mask_disagree_windows"] = disagree
    facts["mask_cells"] = cells
    facts["toe_walking_heel"] = heel
    facts["trigger"] = trig
    # Addition 3: the stuck MTH5 (left fsr3) is caught by the ADC ceiling.
    facts["ceiling_l_fsr3"] = app.get("ceiling_l_fsr3")
    # Addition 2: the app's trial-00 baselines against baseline_v2.json.
    bd, none_train, none_app = 0.0, [], []
    for si, sb in enumerate(wl["subjects"]):
        ab = app_base["subjects"][si]
        if ab["failure"] is not None:
            problems.append(f"subject {si}: the app's baseline failed ({ab['failure']})")
            continue
        for c, (t_v, a_v) in enumerate(zip(sb["baseline"], ab["values"])):
            if t_v is None and a_v is not None:
                none_train.append([si, dv2.CHANNELS[c]])
            elif a_v is None and t_v is not None:
                none_app.append([si, dv2.CHANNELS[c]])
            elif t_v is not None:
                bd = max(bd, abs(t_v - a_v))
    facts["baseline"] = {"accepted": sum(b["failure"] is None for b in app_base["subjects"]),
                         "subjects": len(wl["subjects"]), "max_abs_diff": bd,
                         "training_none_app_value": none_train, "app_none_training_value": none_app}
    if bd > 1e-9:
        problems.append(f"app baselines differ from baseline_v2.json by {bd}")
    facts["problems"] = problems
    out_json.write_text(json.dumps(facts, indent=2) + "\n")
    A, M = facts["all_valid"], facts["masked"]
    L = [f"# S13: the app's preprocessing and the mask-aware re-export on every dev window", "",
         f"Masked export `{facts['masked_export']}`; frozen config `{digest}`.", "",
         "| check | result |", "|---|---|",
         f"| retrained core weights = the masked export's | "
         f"{facts['core_weights_sha256_retrained'] == mex['core_weights_sha256']} |",
         f"| app baselines accepted (trial 00, app rule) | {facts['baseline']['accepted']} / "
         f"{facts['baseline']['subjects']} |",
         f"| app baseline vs baseline_v2.json where both have a value, max abs diff | {bd:.2e} |",
         f"| channels with a training baseline of none but an app value | {len(none_train)} |",
         f"| app normalised vs pipeline (same masks, unmasked channels), max diff | {norm_diff:.2e} |",
         f"| all-valid windows (masks agree): count / max diff / argmax agreement | {A['windows']} / "
         f"{A['max_diff']:.2e} / {A['argmax_agree_pct']} % |",
         f"| masked windows (masks agree): count / max diff / argmax agreement | {M['windows']} / "
         f"{M['max_diff']:.2e} / {M['argmax_agree_pct']} % |",
         f"| training windows whose app masks differ: count / argmax agreement | {disagree['windows']} / "
         + (f"{100.0 * disagree['argmax_agree'] / disagree['windows']:.1f} % |" if disagree["windows"] else "– |"),
         "", "See the JSON for mask cells per source, toe-walking heel masks, the run trigger and the > 3 rule.",
         "", "**PASS**" if not problems else "**FAIL**: " + "; ".join(problems[:10]), ""]
    out_md.write_text("\n".join(L))
    print("\n".join(L))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
