# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3", "scipy<1.17", "matplotlib<3.11"]
# ///
"""Model A on clean_v2 (ML-2): frozen-config LOSO with validity masks.

Every setting comes from a FROZEN CONFIG (JSON; see `config_template`). The
config pins the SHA-256 of every code and shared file the run depends on;
`prep` and `run` refuse to start when any of them differs, so a re-run at
the final N is the same recipe or nothing.

  uv run tools/model/train_ml2.py freeze --data DATA.json --out CONFIG.json
  uv run tools/model/train_ml2.py prep --config CONFIG.json --label "interim N=10"
  uv run tools/model/train_ml2.py run --run-root RUN --variant primary --seed 1
  uv run tools/model/train_ml2.py summarize --run-root RUN
  uv run tools/model/train_ml2.py holdout --config CONFIG.json --label ... \\
        --train-codes A,B --test-codes C,D --epochs-from RUN

prep    loads the data once, writes the window/exclusion tables, the gate
        pass rates (and whether the no-gate sensitivity variant runs, by
        the config's rule), step 2c (with vs without the ceiling restore),
        the interpolation counts, and run.json with the variant list.
run     one variant x one seed, LOSO: held-out h; inner validation = next
        subject (early stopping); Min-Max and neutral values on every
        subject but h; training on the rest, augmentation on training
        windows only (window shift + augment.py), the neutral fill after
        augmentation. Writes predictions.npz, folds.json, summary.json.
summarize  per-variant tables (per fold, mean +- SD over folds per seed,
        per-class recall, pooled confusion matrices), the paired per-class
        differences against the primary, the shortcut check (G2), and the
        rotated_foot recall by rotation.
holdout train on --train-codes for the median best LOSO epoch of
        --epochs-from, test on --test-codes (the final-N step 2).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[1]
DEFAULT_OUT = Path.home() / "smartinsole-data" / "models"

FROZEN_FILES = [
    "tools/model/train_ml2.py", "tools/model/dataset_v2.py", "tools/model/dataset.py",
    "tools/model/model_a.py", "tools/model/augment.py", "tools/model/preprocess.py",
    "tools/model/rules_baseline.py", "tools/model/baseline_v2.py", "tools/model/make_clean_v2.py",
    "tools/capture/load_capture.py", "shared/model_input.json", "shared/model_preprocess.json",
    "shared/thresholds.json", "shared/sensor_layout.json",
]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def file_hashes() -> dict:
    return {f: sha256_bytes((ROOT / f).read_bytes()) for f in FROZEN_FILES}


def canonical(cfg: dict) -> bytes:
    return json.dumps(cfg, sort_keys=True, separators=(",", ":")).encode()


def git_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def config_template() -> dict:
    """The ML-2 recipe (user decisions 2026-12-10). Data paths are given
    separately (--data) and recorded, so the same recipe re-runs on the
    final-N data."""
    return {
        "name": "ml2-model-a",
        "version": 1,
        "window": {"samples": 100, "stride": 50, "trim_s": 3.0, "gate": "walking",
                   "max_masked_fsr_per_foot": 3, "interp_packets": 0},
        "baseline": "baseline_v2.py: the app's function, else the fallback (trial-00 rows of clean_v2 "
                    "after masking with valid=1, calibrating=0, summed valid-FSR load > contactKpa; "
                    "IMU gate only for a foot with a working IMU; per-channel median)",
        "normalisation": "per fold: baseline-subtracted, nan-min/max over every row of every subject "
                         "but the held-out one; neutral = median of their normalised valid values",
        "mask_rule": "a channel with any NaN in a window is masked for the window: neutral value, "
                     "validity input 0; a window with more than max_masked_fsr_per_foot FSR channels "
                     "masked on either foot is dropped",
        "model": {"arch": "model_a.build (Conv1D 32, Conv1D 64, LSTM 64 unrolled, Dense 32, Dense 5)",
                  "learning_rate": 1e-3, "batch": 64, "max_epochs": 60, "patience": 8,
                  "inner_validation": "next subject", "augment": True},
        "seeds": [1, 2, 3],
        "threads": 4,
        "variants": {
            "primary": {"data": "fsr12", "gate": True},
            "ablation_l_imu": {"data": "fsr12+l_imu6", "gate": True},
            "shortcut_masks_only": {"data": "fsr12", "zero_data": True, "gate": True},
            "sens_r_fsr0_masked": {"data": "fsr12", "force_masked": ["R_fsr0_kpa"], "gate": True},
            "sens_no_in_toeing": {"data": "fsr12", "gate": True, "drop_rotation": "in_toeing"},
            "sens_interp2": {"data": "fsr12", "gate": True, "interp_packets": 2},
            "sens_no_gate": {"data": "fsr12", "gate": False, "conditional": "gate_rule"},
            "shortcut_masks_only_no_gate": {"data": "fsr12", "zero_data": True, "gate": False,
                                            "conditional": "gate_rule"},
        },
        "gate_rule": {"min_pass_pct": 80.0, "max_below_normal_pts": 15.0,
                      "about": "if any gait's pooled gate pass rate is below min_pass_pct, or more than "
                               "max_below_normal_pts below normal's, the conditional no-gate variants run "
                               "as a sensitivity analysis; the primary stays gated"},
        "g2": {"variant": "shortcut_masks_only", "stop_if_macro_f1_at_least": 0.30,
               "about": "stop before reporting if the masks-only model's macro-F1 (mean over seeds of "
                        "the fold mean) is at or above this; chance is about 0.20"},
        "paired": {"against": "primary", "variants": ["ablation_l_imu", "sens_r_fsr0_masked"]},
        "export": {"variant": "primary", "seed": 1, "epochs": "median best epoch of the primary's LOSO "
                   "folds over all seeds", "wrapper": "[1,100,24] app order; FSR (0-5, 12-17) kept, the 12 "
                   "IMU inputs multiplied by 0, validity masks constant 1"},
    }


def freeze(data: dict, out: Path) -> dict:
    cfg = config_template()
    cfg["data"] = data
    cfg["code_sha256"] = file_hashes()
    cfg["git"] = git_commit()
    out.write_text(json.dumps(cfg, indent=2) + "\n")
    digest = sha256_bytes(canonical(cfg))
    out.with_suffix(".sha256").write_text(f"{digest}  {out.name} (canonical JSON)\n")
    return {"sha256": digest, **cfg}


def load_config(path: Path) -> tuple[dict, str]:
    cfg = json.loads(path.read_text())
    now = file_hashes()
    bad = [f for f, h in cfg["code_sha256"].items() if now.get(f) != h]
    if bad:
        raise SystemExit("frozen config refused: these files changed since the freeze: " + ", ".join(bad))
    return cfg, sha256_bytes(canonical(cfg))


# --- Data ----------------------------------------------------------------------------

def _dv2():
    import dataset_v2
    return dataset_v2


def macro_f1(y: np.ndarray, p: np.ndarray) -> float:
    f1s = []
    for c in np.unique(y):
        tp = np.sum((y == c) & (p == c))
        fp = np.sum((y != c) & (p == c))
        fn = np.sum((y == c) & (p != c))
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s)) if f1s else float("nan")


def recalls(y: np.ndarray, p: np.ndarray, classes: int = 5) -> list[float | None]:
    return [float(np.mean(p[y == c] == c)) if np.any(y == c) else None for c in range(classes)]


def session_dirs(root: Path) -> list[Path]:
    return sorted(p for p in Path(root).expanduser().iterdir() if (p / "session.json").exists())


def load(cfg: dict, interp: int | None = None, restore: bool = True, codes: list[str] | None = None):
    dv2 = _dv2()
    d = cfg["data"]
    dirs = session_dirs(d["clean_v2"])
    if codes is not None:
        dirs = [p for p in dirs if p.name.split("_")[0] in codes]
    return dv2.load_subjects(dirs, Path(d["baselines"]).expanduser(),
                             Path(d["index"]).expanduser() if d.get("index") else None,
                             trim_s=cfg["window"]["trim_s"], restore=restore,
                             interp_packets=cfg["window"]["interp_packets"] if interp is None else interp)


def input_spec(cfg: dict, variant: str):
    dv2 = _dv2()
    v = cfg["variants"][variant]
    data = {"fsr12": dv2.FSR_IDX, "fsr12+l_imu6": dv2.FSR_IDX + dv2.L_IMU_IDX}[v["data"]]
    forced = tuple(dv2.CHANNELS.index(c) for c in v.get("force_masked", []))
    return dv2.InputSpec(tuple(data), bool(v.get("zero_data")), forced)


def keep_trial_fn(cfg: dict, variant: str):
    drop = cfg["variants"][variant].get("drop_rotation")
    if not drop:
        return None
    return lambda s, tr: not (tr.label == "rotated_foot" and tr.rotation == drop)


# --- prep ------------------------------------------------------------------------------

def gate_rule_triggered(cfg: dict, counts: dict, gaits: list[str], codes: list[str]) -> tuple[bool, dict]:
    rates = {}
    for g in gaits:
        m = sum(counts[(c, g)]["masked"] for c in codes)
        p = sum(counts[(c, g)]["gate"] for c in codes)
        rates[g] = 100.0 * p / m if m else float("nan")
    r = cfg["gate_rule"]
    trig = any(v < r["min_pass_pct"] or rates["normal"] - v > r["max_below_normal_pts"]
               for v in rates.values())
    return trig, rates


def write_tables(run_root: Path, label: str, subjects, counts: dict, counts_no_b: dict,
                 interp_counts: dict | None, rates: dict, triggered: bool):
    dv2 = _dv2()
    G = dv2.GAITS
    codes = [s.code for s in subjects]
    L = [f"# Windows and exclusions [{label}]", "",
         "2 s windows (100 rows at 50 Hz), stride 50, gap-free on both feet, never across trials, "
         "trial 00 excluded, attempts with completed_walk = 1 only.", "",
         "## Pooled per gait: windows left after each stage", "",
         "| gait | incomplete attempts (nominal) | nominal | after trim (3 s each end) | after gaps / reconnects / "
         "unpaired | after > 3 masked FSR on a foot | after walking gate (PRIMARY) | gate pass % |",
         "|---|---|---|---|---|---|---|---|"]
    for g in G:
        t = {k: sum(counts[(c, g)][k] for c in codes) for k in dv2.STAGES + ("incomplete_nominal",)}
        L.append(f"| {g} | {t['incomplete_nominal']} | {t['nominal']} | {t['trim']} | {t['gaps']} | "
                 f"{t['masked']} | {t['gate']} | {rates[g]:.1f} |")
    L += ["", "Losses per stage (windows): trim = nominal − after trim; gaps = after trim − after gaps; "
          "masked = after gaps − after masked; gate = after masked − after gate.", ""]
    L += ["| gait | lost: trim | lost: gaps | lost: >3 masked | lost: gate |", "|---|---|---|---|---|"]
    for g in G:
        t = {k: sum(counts[(c, g)][k] for c in codes) for k in dv2.STAGES}
        L.append(f"| {g} | {t['nominal'] - t['trim']} | {t['trim'] - t['gaps']} | {t['gaps'] - t['masked']} | "
                 f"{t['masked'] - t['gate']} |")
    L += ["", "## Per subject: gated / gap-free windows (gate pass %)", "",
          "| subject | baseline | " + " | ".join(G) + " |", "|---|---|" + "---|" * len(G)]
    for s in subjects:
        cells = []
        for g in G:
            c = counts[(s.code, g)]
            pct = 100 * c["gate"] / c["masked"] if c["masked"] else float("nan")
            cells.append(f"{c['gate']} / {c['masked']} ({pct:.0f} %)")
        L.append(f"| {s.code} | {s.baseline_label.removeprefix('baseline: ')} | " + " | ".join(cells) + " |")
    L += ["", f"Gate rule: any gait below {80:.0f} % or more than 15 points below normal → "
          f"**{'TRIGGERED: the no-gate variants run as a sensitivity analysis' if triggered else 'not triggered'}**. "
          "The primary stays gated.", ""]
    L += ["## Masked window-channel fraction (windows after the > 3 rule, before the gate), per gait", "",
          "| gait | " + " | ".join(dv2.CHANNELS[i].removesuffix("_kpa") for i in dv2.FSR_IDX + dv2.L_IMU_IDX) + " |",
          "|---|" + "---|" * (len(dv2.FSR_IDX) + len(dv2.L_IMU_IDX))]
    for g in G:
        n = sum(counts[(c, g)]["masked"] for c in codes)
        cells = sum(counts[(c, g)]["masked_cells"] for c in codes)
        L.append(f"| {g} | " + " | ".join(f"{100 * cells[i] / n:.1f}" if n else "–"
                                           for i in dv2.FSR_IDX + dv2.L_IMU_IDX) + " |")
    L += ["", "(%; the right IMU is absent: 100 % in every window, never a model input.)", ""]
    L += ["## Step 2c: windows with vs without restoring the fsr5 ceiling cells (clean_v2 step b)", "",
          "| gait | gap-free, with b | without b | after > 3 masked, with b | without b | gated, with b | without b |",
          "|---|---|---|---|---|---|---|"]
    for g in G:
        a = {k: sum(counts[(c, g)][k] for c in codes) for k in dv2.STAGES}
        b = {k: sum(counts_no_b[(c, g)][k] for c in codes) for k in dv2.STAGES}
        L.append(f"| {g} | {a['gaps']} | {b['gaps']} | {a['masked']} | {b['masked']} | {a['gate']} | {b['gate']} |")
    L += ["", "Without step b a window containing any blanked ceiling cell has fsr5 masked; windows are only "
          "dropped through the > 3 rule or a changed gate (the gate sums only valid channels).", ""]
    if interp_counts is not None:
        L += ["## Optional ≤ 2-packet interpolation (OFF in the primary; reported separately)", "",
              "| gait | gated windows, off | gated windows, on | gap-free, off | gap-free, on |", "|---|---|---|---|---|"]
        for g in G:
            a = {k: sum(counts[(c, g)][k] for c in codes) for k in dv2.STAGES}
            b = {k: sum(interp_counts[(c, g)][k] for c in codes) for k in dv2.STAGES}
            L.append(f"| {g} | {a['gate']} | {b['gate']} | {a['gaps']} | {b['gaps']} |")
    (run_root / "windows.md").write_text("\n".join(L) + "\n")
    with (run_root / "windows.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["subject", "gait", "incomplete_nominal"] + list(dv2.STAGES))
        for (c, g), v in counts.items():
            w.writerow([c, g, v["incomplete_nominal"]] + [v[k] for k in dv2.STAGES])


def cmd_prep(a) -> int:
    cfg, digest = load_config(a.config)
    dv2 = _dv2()
    t0 = time.time()
    subjects, kind = load(cfg)
    if kind == "STUDY" and not a.label:
        raise SystemExit("--label is required for study data (e.g. 'interim N=10')")
    label = f"{kind} {a.label}".strip() if a.label else kind
    out_root = a.out_root.expanduser().resolve()
    if out_root == ROOT or ROOT in out_root.parents:
        raise SystemExit("results never go inside the repo")
    tag = label.replace(" ", "-").replace("=", "")
    run_root = out_root / f"{tag}-ml2-loso-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    run_root.mkdir(parents=True)
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    counts = dv2.exclusion_counts(subjects, max_m)
    no_b, _ = load(cfg, restore=False)
    counts_no_b = dv2.exclusion_counts(no_b, max_m)
    interp_subjects = None
    if any(v.get("interp_packets") for v in cfg["variants"].values()):
        interp_subjects, _ = load(cfg, interp=2)
    counts_interp = dv2.exclusion_counts(interp_subjects, max_m) if interp_subjects else None
    codes = [s.code for s in subjects]
    triggered, rates = gate_rule_triggered(cfg, counts, dv2.GAITS, codes)
    write_tables(run_root, label, subjects, counts, counts_no_b, counts_interp, rates, triggered)
    variants = [k for k, v in cfg["variants"].items()
                if v.get("conditional") != "gate_rule" or triggered]
    run = {"label": label, "kind": kind, "config": str(a.config.resolve()), "config_sha256": digest,
           "git": git_commit(), "subjects": [{"code": s.code, "baseline": s.baseline_label,
                                               "trials": len(s.trials), "excluded": s.excluded}
                                              for s in subjects],
           "gate_pass_pct": rates, "gate_rule_triggered": triggered, "variants": variants,
           "seeds": cfg["seeds"], "interpolated_rows": sum(t.interpolated_rows for s in (interp_subjects or [])
                                                            for t in s.trials),
           "prep_seconds": round(time.time() - t0, 1)}
    (run_root / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    print(run_root)
    print(json.dumps({k: run[k] for k in ("gate_pass_pct", "gate_rule_triggered", "variants")}, indent=2))
    return 0


# --- run ---------------------------------------------------------------------------------

def _tf(threads: int):
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
    os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")
    import tensorflow as tf
    tf.config.threading.set_intra_op_parallelism_threads(threads)
    tf.config.threading.set_inter_op_parallelism_threads(1)
    return tf


def predict(model, x: np.ndarray, batch: int = 512) -> np.ndarray:
    if len(x) == 0:
        return np.zeros((0, 5), dtype=np.float32)
    return np.concatenate([model(x[i:i + batch], training=False)["gait_probs"].numpy()
                           for i in range(0, len(x), batch)])


def train_model(cfg, subjects, train, val, spec, gate, keep, seed_key, epochs=None, log=print):
    """Trains on [train] subjects; early stopping on [val] (None: exactly
    [epochs]). Returns (model, history, best_epoch, fold arrays)."""
    import augment as aug_mod
    import model_a
    dv2 = _dv2()
    m = cfg["model"]
    W, stride = dv2.W, dv2.STRIDE
    fit_idx = sorted(set(train) | ({val} if val is not None else set()))
    mins, maxs, empty = dv2.fit_minmax(subjects, fit_idx)
    normed = {(si, ti): dv2.normalize(tr.rows, mins, maxs)
              for si, s in enumerate(subjects) for ti, tr in enumerate(s.trials)}
    neutral = dv2.neutral_values(normed, fit_idx)
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    wv = dv2.windows(subjects, [val], gate, max_m, keep_trial=keep) if val is not None else None
    xv = dv2.gather(wv, normed, neutral, spec) if wv is not None else None
    model_a.seed_everything(seed_key[0] * 1000 + seed_key[1])
    rng = np.random.default_rng(seed_key)
    model = model_a.build(W, spec.width)
    tm = model_a.trainable(model, m["learning_rate"])
    best, best_epoch, best_w, wait, hist = float("inf"), 0, None, 0, []
    n_epochs = epochs or m["max_epochs"]
    for epoch in range(1, n_epochs + 1):
        offsets = None
        if m["augment"]:
            offsets = {(si, ti, int(r)): int(rng.integers(0, stride))
                       for si in train for ti, tr in enumerate(subjects[si].trials)
                       for r in np.unique(tr.run[tr.run >= 0])}
        w = dv2.windows(subjects, train, gate, max_m, offsets, keep_trial=keep)
        x = dv2.gather(w, normed, neutral, spec, rng, aug_mod.augment if m["augment"] else None)
        perm = rng.permutation(len(w))
        r = tm.fit(x[perm], w.y[perm], batch_size=m["batch"], epochs=1, verbose=0, shuffle=False)
        if xv is not None and len(wv):
            vl, va = tm.evaluate(xv, wv.y, batch_size=256, verbose=0)
        else:
            vl, va = float("nan"), float("nan")
        hist.append({"epoch": epoch, "loss": r.history["loss"][0], "acc": r.history["accuracy"][0],
                     "val_loss": vl, "val_acc": va, "train_windows": int(len(w))})
        if val is None:
            best_epoch = epoch
        elif vl < best - 1e-4:
            best, best_epoch, best_w, wait = vl, epoch, model.get_weights(), 0
        else:
            wait += 1
            if wait >= m["patience"]:
                break
    if best_w is not None:
        model.set_weights(best_w)
    return model, hist, best_epoch, {"mins": mins, "maxs": maxs, "neutral": neutral, "normed": normed,
                                     "empty_channels": empty}


def cmd_run(a) -> int:
    run = json.loads((a.run_root / "run.json").read_text())
    cfg, digest = load_config(Path(run["config"]))
    if digest != run["config_sha256"]:
        raise SystemExit("config changed since prep")
    if a.variant not in run["variants"]:
        raise SystemExit(f"{a.variant} is not in this run's variants {run['variants']}")
    if a.seed not in cfg["seeds"]:
        raise SystemExit(f"seed {a.seed} is not one of the config's {cfg['seeds']}")
    _tf(cfg["threads"])
    dv2 = _dv2()
    v = cfg["variants"][a.variant]
    subjects, kind = load(cfg, interp=v.get("interp_packets"))
    spec = input_spec(cfg, a.variant)
    keep = keep_trial_fn(cfg, a.variant)
    gate = v["gate"]
    out = a.run_root / f"{a.variant}_seed-{a.seed}"
    out.mkdir()
    S = len(subjects)
    log_f = (out / "log.txt").open("w")

    def log(msg):
        print(msg, flush=True)
        log_f.write(msg + "\n")
        log_f.flush()
    log(f"[{run['label']}] {a.variant} seed {a.seed}: {S} subjects, input width {spec.width}")
    folds, preds = [], {k: [] for k in ("subject", "trial", "start", "y", "rules", "probs", "rotation")}
    t_all = time.time()
    folds_n = S if a.max_folds is None else min(S, a.max_folds)
    for h in range(folds_n):
        t0 = time.time()
        val = (h + 1) % S
        train = [i for i in range(S) if i not in (h, val)]
        assert h not in train and val not in train
        model, hist, best_epoch, nrm = train_model(cfg, subjects, train, val, spec, gate, keep,
                                                   [a.seed, h])
        wt = dv2.windows(subjects, [h], gate, cfg["window"]["max_masked_fsr_per_foot"], keep_trial=keep)
        xt = dv2.gather(wt, nrm["normed"], nrm["neutral"], spec)
        probs = predict(model, xt)
        pred = probs.argmax(axis=1)
        rot = np.asarray([subjects[h].trials[t].rotation for t in wt.trial], dtype=object)
        fold = {"subject": subjects[h].code, "val_subject": subjects[val].code,
                "train_subjects": [subjects[i].code for i in train], "windows": int(len(wt)),
                "best_epoch": best_epoch, "epochs_run": len(hist), "seconds": round(time.time() - t0, 1),
                "acc": float(np.mean(pred == wt.y)) if len(wt) else None,
                "macro_f1": macro_f1(wt.y, pred) if len(wt) else None,
                "recall": recalls(wt.y, pred), "class_windows": np.bincount(wt.y, minlength=5).tolist(),
                "rules_acc": float(np.mean(wt.rules == wt.y)) if len(wt) else None,
                "empty_channels": nrm["empty_channels"], "history": hist}
        folds.append(fold)
        for k, val_ in (("subject", wt.subject), ("trial", wt.trial), ("start", wt.start), ("y", wt.y),
                        ("rules", wt.rules), ("probs", probs), ("rotation", rot)):
            preds[k].append(val_)
        log(f"  fold {h + 1}/{S} {subjects[h].code}: acc {fold['acc']}, F1 {fold['macro_f1']}, "
            f"{fold['windows']} windows, best epoch {best_epoch}, {fold['seconds']} s")
    cat = {k: np.concatenate(v_) for k, v_ in preds.items()}
    np.savez_compressed(out / "predictions.npz", **{k: (v_.astype(str) if k == "rotation" else v_)
                                                    for k, v_ in cat.items()})
    (out / "folds.json").write_text(json.dumps(folds, indent=2) + "\n")
    summary = {"label": run["label"], "variant": a.variant, "seed": a.seed, "folds": len(folds),
               "seconds": round(time.time() - t_all, 1), "config_sha256": digest}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    log(f"done in {summary['seconds']} s")
    return 0


# --- summarize (report_ml2.py, not frozen: formatting may change without changing the recipe) ---

def cmd_summarize(a) -> int:
    import report_ml2
    print(report_ml2.summarize(a.run_root))
    return 0


# --- holdout ---------------------------------------------------------------------------

def cmd_holdout(a) -> int:
    cfg, digest = load_config(a.config)
    _tf(cfg["threads"])
    dv2 = _dv2()
    train_codes, test_codes = a.train_codes.split(","), a.test_codes.split(",")
    if set(train_codes) & set(test_codes):
        raise SystemExit("train and test subjects overlap")
    subjects, kind = load(cfg, codes=train_codes + test_codes)
    idx = {s.code: i for i, s in enumerate(subjects)}
    missing = [c for c in train_codes + test_codes if c not in idx]
    if missing:
        raise SystemExit(f"subjects not found: {missing}")
    best = []
    for s in cfg["seeds"]:
        best += [f["best_epoch"] for f in json.loads((a.epochs_from / f"primary_seed-{s}" / "folds.json").read_text())]
    epochs = max(1, int(round(float(np.median(best)))))
    spec = input_spec(cfg, "primary")
    label = f"{kind} {a.label}".strip()
    out = a.out_root.expanduser().resolve() / f"{label.replace(' ', '-').replace('=', '')}-ml2-holdout-" \
        f"{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    if ROOT in out.parents:
        raise SystemExit("results never go inside the repo")
    out.mkdir(parents=True)
    rows = []
    for seed in cfg["seeds"]:
        train = [idx[c] for c in train_codes]
        model, hist, _, nrm = train_model(cfg, subjects, train, None, spec, True, None, [seed, 999], epochs)
        # min-max/neutral from the training subjects only (train_model fits on train)
        for c in test_codes:
            wt = dv2.windows(subjects, [idx[c]], True, cfg["window"]["max_masked_fsr_per_foot"])
            p = predict(model, dv2.gather(wt, nrm["normed"], nrm["neutral"], spec)).argmax(1)
            rows.append({"seed": seed, "subject": c, "windows": int(len(wt)),
                         "acc": float(np.mean(p == wt.y)) if len(wt) else None,
                         "macro_f1": macro_f1(wt.y, p) if len(wt) else None, "recall": recalls(wt.y, p)})
    (out / "holdout.json").write_text(json.dumps({"label": label, "config_sha256": digest, "epochs": epochs,
                                                  "train": train_codes, "test": test_codes, "rows": rows},
                                                 indent=2) + "\n")
    print(out)
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--data", type=Path, required=True, help="JSON: clean_v2, baselines, index paths")
    f.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("prep")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--label", default="")
    p.add_argument("--out-root", type=Path, default=DEFAULT_OUT)
    r = sub.add_parser("run")
    r.add_argument("--run-root", type=Path, required=True)
    r.add_argument("--variant", required=True)
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--max-folds", type=int, default=None, help="pipeline tests only")
    s = sub.add_parser("summarize")
    s.add_argument("--run-root", type=Path, required=True)
    h = sub.add_parser("holdout")
    h.add_argument("--config", type=Path, required=True)
    h.add_argument("--label", default="")
    h.add_argument("--train-codes", required=True)
    h.add_argument("--test-codes", required=True)
    h.add_argument("--epochs-from", type=Path, required=True)
    h.add_argument("--out-root", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        out = a.out.expanduser().resolve()
        if ROOT in out.parents:
            raise SystemExit("the frozen config lives with the data, not in the repo")
        res = freeze(json.loads(a.data.read_text()), out)
        print(res["sha256"])
        return 0
    return {"prep": cmd_prep, "run": cmd_run, "summarize": cmd_summarize, "holdout": cmd_holdout}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
