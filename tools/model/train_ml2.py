# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3", "scipy<1.17", "matplotlib<3.11"]
# ///
"""Model A on clean_v2 (ML-2): frozen-config LOSO with validity masks.

Version 2 (user decisions 2026-12-10, after the interim N=10 run): no
walking gate, in-toeing rotated_foot trials excluded, one development round
on the first ten subjects (two candidates, a selection rule fixed before
the round), then a frozen final config.

  freeze --stage dev   --out DEV.json
  prep   --config DEV.json --data DATA.json --label "dev N=10"
  run    --run-root RUN --variant v2_base --seed 1        (every variant x seed)
  freeze --stage final --dev-run RUN --out FINAL.json     (applies the rule)
  prep / run with FINAL.json                              (secondary: LOSO on all N)
  holdout --config FINAL.json --data DATA.json --train-codes A,B --test-codes C,D
                                                          (PRIMARY at final N)
  summarize --run-root RUN

Freeze checks (all refuse on a mismatch):
- the config's canonical digest equals its CONFIG.sha256 file;
- every file in FROZEN_FILES (training, data, export and verify code and
  the shared contract files) has the hash written in the config;
- the data are NOT in the config: DATA.json (clean_v2 folder, baseline
  JSON, index.csv) is given to prep/holdout, and the SHA-256 of its files
  (the baseline JSON, index.csv, clean_v2's CHANGES.csv, spec.json and
  provenance.json) is recorded in run.json and re-checked by run and export;
- no output goes inside the repo.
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
import paths  # noqa: E402
ROOT = HERE.parents[1]
DEFAULT_OUT = Path.home() / "smartinsole-data" / "models"

FROZEN_FILES = [
    "tools/model/train_ml2.py", "tools/model/dataset_v2.py", "tools/model/dataset.py",
    "tools/model/model_a.py", "tools/model/augment.py", "tools/model/preprocess.py",
    "tools/model/rules_baseline.py", "tools/model/baseline_v2.py", "tools/model/make_clean_v2.py",
    "tools/capture/load_capture.py", "shared/model_input.json", "shared/model_preprocess.json",
    "shared/thresholds.json", "shared/sensor_layout.json",
    "tools/model/paths.py", "tools/model/export_ml2.py", "tools/model/export_model_a.py",
    "tools/model/verify_export.py",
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


COMMON = {
    "name": "ml2-model-a",
    "version": 2,
    "window": {"samples": 100, "stride": 50, "trim_s": 3.0, "gate": "none",
               "max_masked_fsr_per_foot": 3, "interp_packets": 0},
    "baseline": "baseline_v2.py: the app's function, else the fallback (trial-00 rows of clean_v2 "
                "after masking with valid=1, calibrating=0, summed valid-FSR load > contactKpa; "
                "IMU gate only for a foot with a working IMU; per-channel median)",
    "normalisation": "per fold: baseline-subtracted, nan-min/max over every row of the fitted subjects "
                     "(training + inner validation, never the held-out one); neutral = median of their "
                     "normalised valid values",
    "mask_rule": "a channel with any NaN in a window is masked for the window: neutral value, "
                 "validity input 0; a window with more than max_masked_fsr_per_foot FSR channels "
                 "masked on either foot is dropped",
    "relative_pressure": "v2_rel only: per sample and foot, max(baseline-subtracted kPa, 0) of each valid "
                         "FSR channel over the foot's valid sum; sum < 1 kPa gives 0; computed after "
                         "augmentation from the normalised values (inverse min-max), as the export wrapper "
                         "does; masked channels get their neutral value; masks unchanged",
    "gate_decision": "walking gate removed (user 2026-12-10): it failed its own pre-specified validity "
                     "criterion on these insoles (interim pass rates far below the 80 % line, some subject x "
                     "gait cells empty); decided on pass rates; the interim no-gate F1 had been seen",
    "rotation": "rotated_foot trials recorded as in_toeing are excluded (user 2026-12-10, before final data)",
    "model": {"arch": "model_a.build (Conv1D 32, Conv1D 64, LSTM 64 unrolled, Dense 32, Dense 5)",
              "learning_rate": 1e-3, "batch": 64, "max_epochs": 60, "patience": 8,
              "inner_validation": "next subject", "augment": True},
    "seeds": [1, 2, 3],
    "threads": 4,
    "g2": {"variants": ["shortcut_masks_only"], "stop_if_macro_f1_at_least": 0.30,
           "about": "stop before reporting if a masks-only model's macro-F1 (mean over seeds of the fold "
                    "mean) is at or above this; chance is about 0.20"},
}

CANDIDATES = {
    "v2_base": {"data": "fsr12", "gate": False, "drop_rotation": "in_toeing"},
    "v2_rel": {"data": "fsr12", "rel": True, "gate": False, "drop_rotation": "in_toeing"},
}
SHORTCUT = {"data": "fsr12", "zero_data": True, "gate": False, "drop_rotation": "in_toeing"}
SELECTION = {"baseline": "v2_base", "challenger": "v2_rel", "min_gain_macro_f1_pts": 2.0,
             "metric": "mean over seeds 1-3 of the fold-mean macro-F1, LOSO on the dev subjects",
             "rule": "choose the challenger only if its metric beats the baseline's by at least "
                     "min_gain_macro_f1_pts percentage points; otherwise the baseline (user 2026-12-10)"}


def config_template(stage: str, chosen: str | None = None, selection: dict | None = None) -> dict:
    """stage dev: the two candidates + the shortcut check and the selection
    rule. stage final: the chosen candidate as `primary`, the shortcut check,
    the selection record, and the fixed epoch count for holdout and export."""
    cfg = json.loads(json.dumps(COMMON))
    if stage == "dev":
        cfg["stage"] = "dev"
        cfg["variants"] = {**CANDIDATES, "shortcut_masks_only": dict(SHORTCUT)}
        cfg["selection"] = SELECTION
        cfg["export"] = None
        return cfg
    cfg["stage"] = "final"
    cfg["variants"] = {"primary": dict(CANDIDATES[chosen]), "shortcut_masks_only": dict(SHORTCUT)}
    cfg["selection"] = selection
    cfg["fixed_epochs"] = selection["fixed_epochs"]
    cfg["final_reporting"] = {
        "primary": "holdout: train on the ten development subjects, test on subjects 11+ (never used in "
                   "development), fixed_epochs, seeds 1-3",
        "secondary": "LOSO on all N with this config; it includes the ten development subjects (disclosed)"}
    cfg["export"] = {"variant": "primary", "seed": 1, "epochs": "fixed_epochs",
                     "wrapper": "[1,100,24] app order; FSR (0-5, 12-17) kept, the 12 IMU inputs multiplied "
                                "by 0" + ("; relative pressure computed in the wrapper with builtin ops"
                                          if CANDIDATES[chosen].get("rel") else "")
                                + "; validity masks constant 1"}
    return cfg


def fold_means(run_root: Path, variant: str, seeds: list[int]) -> tuple[list[float], list[int]]:
    """Per seed: the mean over folds of macro-F1; and every fold's best epoch."""
    per_seed, best = [], []
    for sd in seeds:
        folds = json.loads((run_root / f"{variant}_seed-{sd}" / "folds.json").read_text())
        per_seed.append(float(np.mean([f["macro_f1"] for f in folds if f["macro_f1"] is not None])))
        best += [f["best_epoch"] for f in folds]
    return per_seed, best


def select(dev_run: Path) -> tuple[str, dict]:
    run = json.loads((dev_run / "run.json").read_text())
    dev_cfg, digest = load_config(Path(run["config"]))
    if digest != run["config_sha256"] or dev_cfg.get("stage") != "dev":
        raise SystemExit("the dev run was not made with this dev config")
    rule = dev_cfg["selection"]
    res = {}
    for v in (rule["baseline"], rule["challenger"]):
        per_seed, best = fold_means(dev_run, v, dev_cfg["seeds"])
        res[v] = {"macro_f1_per_seed": per_seed, "macro_f1_mean": float(np.mean(per_seed)), "best_epochs": best}
    gain = 100.0 * (res[rule["challenger"]]["macro_f1_mean"] - res[rule["baseline"]]["macro_f1_mean"])
    chosen = rule["challenger"] if gain >= rule["min_gain_macro_f1_pts"] else rule["baseline"]
    fixed = max(1, int(round(float(np.median(res[chosen]["best_epochs"])))))
    return chosen, {**rule, "dev_run": str(dev_run), "dev_config_sha256": digest, "dev_label": run["label"],
                    "results": {k: {kk: vv for kk, vv in v.items() if kk != "best_epochs"} for k, v in res.items()},
                    "gain_pts": gain, "chosen": chosen, "fixed_epochs": fixed,
                    "fixed_epochs_from": f"median best epoch of {chosen}'s {len(res[chosen]['best_epochs'])} "
                                         f"dev LOSO folds (all seeds)"}


def freeze(stage: str, out: Path, dev_run: Path | None = None) -> dict:
    out = paths.new_file(out, "the frozen config")
    if stage == "dev":
        cfg = config_template("dev")
    else:
        chosen, sel = select(dev_run)
        cfg = config_template("final", chosen, sel)
    cfg["code_sha256"] = file_hashes()
    cfg["git"] = git_commit()
    out.write_text(json.dumps(cfg, indent=2) + "\n")
    digest = sha256_bytes(canonical(cfg))
    out.with_suffix(".sha256").write_text(f"{digest}  {out.name} (canonical JSON)\n")
    return {"sha256": digest, **cfg}


def load_config(path: Path) -> tuple[dict, str]:
    path = Path(path)
    cfg = json.loads(path.read_text())
    digest = sha256_bytes(canonical(cfg))
    side = path.with_suffix(".sha256")
    if not side.exists() or side.read_text().split()[0] != digest:
        raise SystemExit(f"frozen config refused: its digest {digest[:12]}... does not match {side.name}")
    now = file_hashes()
    if set(cfg["code_sha256"]) != set(FROZEN_FILES):
        raise SystemExit("frozen config refused: it does not hash the current FROZEN_FILES list")
    bad = [f for f, h in cfg["code_sha256"].items() if now.get(f) != h]
    if bad:
        raise SystemExit("frozen config refused: these files changed since the freeze: " + ", ".join(bad))
    return cfg, digest


DATA_FILES = {"baselines": None, "index": None,
              "clean_v2": ["CHANGES.csv", "spec.json", "provenance.json"]}


def data_hashes(data: dict) -> dict:
    """SHA-256 of the data files a run depends on (paths from DATA.json)."""
    out = {}
    for key, files in DATA_FILES.items():
        if data.get(key) is None:          # e.g. no index.csv for synthetic data
            continue
        base = Path(data[key]).expanduser()
        for f in ([base] if files is None else [base / n for n in files]):
            out[str(f)] = sha256_bytes(f.read_bytes())
    return out


def check_data(run: dict) -> dict:
    data = run["data"]
    now = data_hashes(data)
    if now != run["data_sha256"]:
        raise SystemExit("data files changed since prep: " + ", ".join(
            k for k in set(now) | set(run["data_sha256"]) if now.get(k) != run["data_sha256"].get(k)))
    return data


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


def load(cfg: dict, data: dict, interp: int | None = None, restore: bool = True,
         codes: list[str] | None = None):
    dv2 = _dv2()
    d = data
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
    return dv2.InputSpec(tuple(data), bool(v.get("zero_data")), forced, bool(v.get("rel")))


def gather_fold(w, nrm: dict, spec, rng=None, augment_fn=None) -> np.ndarray:
    dv2 = _dv2()
    return dv2.gather(w, nrm["normed"], nrm["neutral"], spec, rng, augment_fn,
                      minmax=(nrm["mins"], nrm["maxs"]), neutral_rel=nrm.get("neutral_rel"))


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
    r = cfg.get("gate_rule")
    if r is None:
        return False, rates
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
    L += ["", "The walking gate is NOT applied in ML-2 v2 (removed 2026-12-10); the gated counts above are "
          "for reference only.", ""]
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
    data = json.loads(a.data.read_text())
    data_sha = data_hashes(data)
    dv2 = _dv2()
    t0 = time.time()
    subjects, kind = load(cfg, data)
    if kind == "STUDY" and not a.label:
        raise SystemExit("--label is required for study data (e.g. 'interim N=10')")
    label = f"{kind} {a.label}".strip() if a.label else kind
    out_root = paths.outside_repo(a.out_root, "results")
    tag = label.replace(" ", "-").replace("=", "")
    run_root = out_root / f"{tag}-ml2-loso-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    run_root.mkdir(parents=True)
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    counts = dv2.exclusion_counts(subjects, max_m)
    no_b, _ = load(cfg, data, restore=False)
    counts_no_b = dv2.exclusion_counts(no_b, max_m)
    interp_subjects = None
    if any(v.get("interp_packets") for v in cfg["variants"].values()):
        interp_subjects, _ = load(cfg, data, interp=2)
    counts_interp = dv2.exclusion_counts(interp_subjects, max_m) if interp_subjects else None
    codes = [s.code for s in subjects]
    triggered, rates = gate_rule_triggered(cfg, counts, dv2.GAITS, codes)
    write_tables(run_root, label, subjects, counts, counts_no_b, counts_interp, rates, triggered)
    variants = [k for k, v in cfg["variants"].items()
                if v.get("conditional") != "gate_rule" or triggered]
    run = {"label": label, "kind": kind, "config": str(a.config.resolve()), "config_sha256": digest,
           "stage": cfg.get("stage"), "data": data, "data_sha256": data_sha,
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
    neutral_rel = dv2.rel_neutral(normed, fit_idx, mins, maxs) if spec.rel else None
    nrm = {"mins": mins, "maxs": maxs, "neutral": neutral, "normed": normed, "empty_channels": empty,
           "neutral_rel": neutral_rel}
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    wv = dv2.windows(subjects, [val], gate, max_m, keep_trial=keep) if val is not None else None
    xv = gather_fold(wv, nrm, spec) if wv is not None else None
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
        x = gather_fold(w, nrm, spec, rng, aug_mod.augment if m["augment"] else None)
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
    return model, hist, best_epoch, nrm


def cmd_run(a) -> int:
    run = json.loads((a.run_root / "run.json").read_text())
    cfg, digest = load_config(Path(run["config"]))
    if digest != run["config_sha256"]:
        raise SystemExit("config changed since prep")
    data = check_data(run)
    if a.variant not in run["variants"]:
        raise SystemExit(f"{a.variant} is not in this run's variants {run['variants']}")
    if a.seed not in cfg["seeds"]:
        raise SystemExit(f"seed {a.seed} is not one of the config's {cfg['seeds']}")
    _tf(cfg["threads"])
    dv2 = _dv2()
    v = cfg["variants"][a.variant]
    subjects, kind = load(cfg, data, interp=v.get("interp_packets"))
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
        xt = gather_fold(wt, nrm, spec)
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
    """PRIMARY at final N: the final config's `primary` trained on
    --train-codes for its fixed_epochs, tested on --test-codes (Min-Max and
    neutral values from the training subjects only)."""
    cfg, digest = load_config(a.config)
    if cfg.get("stage") != "final":
        raise SystemExit("holdout needs the final (stage 'final') config")
    data = json.loads(a.data.read_text())
    data_sha = data_hashes(data)
    _tf(cfg["threads"])
    dv2 = _dv2()
    train_codes, test_codes = a.train_codes.split(","), a.test_codes.split(",")
    if set(train_codes) & set(test_codes):
        raise SystemExit("train and test subjects overlap")
    subjects, kind = load(cfg, data, codes=train_codes + test_codes)
    idx = {s.code: i for i, s in enumerate(subjects)}
    missing = [c for c in train_codes + test_codes if c not in idx]
    if missing:
        raise SystemExit(f"subjects not found: {missing}")
    epochs = int(cfg["fixed_epochs"])
    spec = input_spec(cfg, "primary")
    gate = cfg["variants"]["primary"]["gate"]
    keep = keep_trial_fn(cfg, "primary")
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    label = f"{kind} {a.label}".strip()
    out = paths.outside_repo(a.out_root, "results") / \
        f"{label.replace(' ', '-').replace('=', '')}-ml2-holdout-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    rows, preds = [], []
    for seed in cfg["seeds"]:
        train = [idx[c] for c in train_codes]
        model, hist, _, nrm = train_model(cfg, subjects, train, None, spec, gate, keep, [seed, 999], epochs)
        for c in test_codes:
            wt = dv2.windows(subjects, [idx[c]], gate, max_m, keep_trial=keep)
            probs = predict(model, gather_fold(wt, nrm, spec))
            p = probs.argmax(1)
            rows.append({"seed": seed, "subject": c, "windows": int(len(wt)),
                         "acc": float(np.mean(p == wt.y)) if len(wt) else None,
                         "macro_f1": macro_f1(wt.y, p) if len(wt) else None, "recall": recalls(wt.y, p),
                         "class_windows": np.bincount(wt.y, minlength=5).tolist()})
            preds.append({"seed": seed, "subject": c, "y": wt.y.tolist(), "pred": p.tolist()})
    (out / "holdout.json").write_text(json.dumps({
        "label": label, "config_sha256": digest, "data": data, "data_sha256": data_sha, "epochs": epochs,
        "train": train_codes, "test": test_codes, "rows": rows, "predictions": preds}, indent=2) + "\n")
    print(out)
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--stage", choices=["dev", "final"], required=True)
    f.add_argument("--dev-run", type=Path, help="final: the dev LOSO run the selection rule reads")
    f.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("prep")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True, help="JSON: clean_v2, baselines, index paths")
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
    h.add_argument("--data", type=Path, required=True)
    h.add_argument("--train-codes", required=True)
    h.add_argument("--test-codes", required=True)
    h.add_argument("--out-root", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args(argv)
    if a.cmd == "freeze":
        if a.stage == "final" and not a.dev_run:
            ap.error("--stage final needs --dev-run")
        res = freeze(a.stage, a.out, a.dev_run)
        if a.stage == "final":
            sel = res["selection"]
            print(json.dumps({k: sel[k] for k in ("results", "gain_pts", "chosen", "fixed_epochs")}, indent=2))
        print(res["sha256"])
        return 0
    return {"prep": cmd_prep, "run": cmd_run, "summarize": cmd_summarize, "holdout": cmd_holdout}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
