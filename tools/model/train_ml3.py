# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3", "scipy<1.17", "matplotlib<3.11"]
# ///
"""Model A v3 (ML-3): a pre-registered SECONDARY model next to ML-2 v2.

v2 (tag ml2-v2-frozen, final_ml2.py) stays the primary, pre-registered
result whatever v3 does. v3 is developed on the ten development subjects
only (the v2 lock's dev_subjects), frozen before any model sees another
participant, and run on the new participants as a secondary result
whatever its development score (user decisions 2026-12-10, report 052).

v3 = v2_rel exactly (same data, baseline, normalisation, masks, relative
pressure, in-toeing exclusion, model, optimiser, early stopping, v2's
augmentation) plus:
  - random FSR masking of training windows (augment_v3.py);
  - window length 2, 4 or 5 s (stride half the window; dataset_v3.py),
    one chosen by the pre-registered rule in SELECTION;
  - trial-level predictions (majority vote, mean-probability vote) and
    per-class recall at window and trial level, reported (not used to
    choose anything).

  freeze --stage dev --out DEV.json
  prep   --config DEV.json --data DATA.json --label "dev N=10"
  run    --run-root RUN --variant v3_w2 --seed 1        (every variant x seed)
  summarize --run-root RUN [--v2-run V2_DEV_RUN]
  freeze --stage final --dev-run RUN --out FINAL.json  (applies the rule)
  holdout / prep / run with FINAL.json                 (final_ml3.py only)

This file imports the frozen v2 modules and changes none of them.
train_ml2.load_config is never called here (it refuses on main, whose
load_capture.py differs from the v2 hash); v3 hashes its own file list.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paths  # noqa: E402
import train_ml2 as t2  # noqa: E402

ROOT = HERE.parents[1]
DEFAULT_OUT = t2.DEFAULT_OUT
FROZEN_DIR = Path.home() / "smartinsole-data" / "models" / "frozen"
V2_LOCK = FROZEN_DIR / "ml2v2-final-lock.json"

FROZEN_FILES = t2.FROZEN_FILES + [
    "tools/model/train_ml3.py", "tools/model/dataset_v3.py", "tools/model/augment_v3.py",
]

COMMON = json.loads(json.dumps(t2.COMMON))
COMMON.update({
    "name": "ml3-model-a",
    "version": 3,
    "role": "SECONDARY / exploratory, pre-registered. ML-2 v2 (tag ml2-v2-frozen, final_ml2.py) is the "
            "primary result regardless of the v3 outcome. v3 is frozen before any model sees a participant "
            "beyond the ten development subjects and is run on them as a secondary result whatever its "
            "development score (user 2026-12-10).",
    "random_fsr_mask": {
        "where": "training windows only (never inner-validation, held-out or holdout-test windows)",
        "p": 0.5, "max_masked_fsr_per_foot": 3,
        "rule": "per training window and foot: with probability p, k ~ uniform{1 .. 3 - already masked} of the "
                "foot's valid FSR channels, chosen uniformly, are masked: validity input 0, neutral value, "
                "left out of the foot's relative-pressure sum (exactly as a real mask); applied after v2's "
                "augmentation, before relative pressure; no window added or removed"},
    "augmentation_v2": "augment.py unchanged: noise sigma 0.03, gain N(1, 0.1) per window and channel, time warp "
                       "N(1, 0.2) over 4 knots, each with probability 0.5; random window shift each epoch",
    "windows": {"2s": 100, "4s": 200, "5s": 250, "stride": "half the window (50 % overlap)",
                "trim_s": 3.0, "max_masked_fsr_per_foot": 3},
    "trial_level": {
        "unit": "one completed trial attempt of one subject (all of its windows)",
        "majority": "the class predicted for most windows; a tie goes to the tied class with the highest mean "
                    "probability",
        "mean_probability": "argmax of the mean of the window probabilities",
        "reported": "per-class recall and macro-F1, pooled over the held-out trials of all folds, per seed; "
                    "mean and SD over seeds 1-3",
        "target_of_interest": "per-class recall >= 80 % (window and trial level); reported, never used to "
                              "choose"},
    "no_tuning_on_new_participants": "nothing is chosen or tuned on any participant beyond the ten development "
                                     "subjects",
})
COMMON["model"] = dict(COMMON["model"])
COMMON["window"] = dict(COMMON["window"])
COMMON["window"].update({"samples": "per variant (window_samples)", "stride": "half the window"})

BASE = {"data": "fsr12", "rel": True, "gate": False, "drop_rotation": "in_toeing"}
SHORT = {"data": "fsr12", "zero_data": True, "gate": False, "drop_rotation": "in_toeing"}
CANDIDATES = {f"v3_w{k[0]}": {**BASE, "window_samples": W, "random_mask": True}
              for k, W in COMMON["windows"].items() if k.endswith("s")}
SHORTCUTS = {f"shortcut_masks_only_w{k[0]}": {**SHORT, "window_samples": W, "random_mask": True}
             for k, W in COMMON["windows"].items() if k.endswith("s")}
REFERENCE = {"v2_rel_ref": {**BASE, "window_samples": 100, "random_mask": False,
                            "about": "v2_rel through this code with masking off: must equal the v2 dev run's "
                                     "folds (faithfulness and data check); not a candidate"}}
SELECTION = {
    "order": ["v3_w2", "v3_w4", "v3_w5"], "min_gain_macro_f1_pts": 2.0,
    "metric": "mean over seeds 1-3 of the fold-mean window-level macro-F1, LOSO on the ten development subjects",
    "rule": "start with v3_w2; each longer window in order replaces the current choice only if its metric "
            "beats the current choice's by at least min_gain_macro_f1_pts percentage points (user 2026-12-10)",
    "fixed_epochs": "median best epoch of the chosen variant's dev LOSO folds (all seeds), as v2"}


def config_template(stage: str, chosen: str | None = None, selection: dict | None = None) -> dict:
    cfg = json.loads(json.dumps(COMMON))
    if stage == "dev":
        cfg["stage"] = "dev"
        cfg["variants"] = {**CANDIDATES, **SHORTCUTS, **REFERENCE}
        cfg["selection"] = SELECTION
        cfg["g2"] = {**cfg["g2"], "variants": list(SHORTCUTS)}
        return cfg
    W = CANDIDATES[chosen]["window_samples"]
    short = next(k for k, v in SHORTCUTS.items() if v["window_samples"] == W)
    cfg["stage"] = "final"
    cfg["variants"] = {"primary": dict(CANDIDATES[chosen]), "shortcut_masks_only": dict(SHORTCUTS[short])}
    cfg["g2"] = {**cfg["g2"], "variants": ["shortcut_masks_only"]}
    cfg["selection"] = selection
    cfg["fixed_epochs"] = selection["fixed_epochs"]
    cfg["final_reporting"] = {
        "primary_of_v3": "holdout: train on the ten development subjects, test on every other subject, "
                         "fixed_epochs, seeds 1-3; window and trial level",
        "secondary_of_v3": "LOSO on all N (includes the ten development subjects; disclosed)",
        "v2": "unchanged and primary (final_ml2.py at tag ml2-v2-frozen)"}
    return cfg


# --- freeze / load ---------------------------------------------------------------------

def file_hashes() -> dict:
    return {f: t2.sha256_bytes((ROOT / f).read_bytes()) for f in FROZEN_FILES}


def fold_means(run_root: Path, variant: str, seeds: list[int]) -> tuple[list[float], list[int]]:
    return t2.fold_means(run_root, variant, seeds)


def select(dev_run: Path) -> tuple[str, dict]:
    run = json.loads((dev_run / "run.json").read_text())
    dev_cfg, digest = load_config(Path(run["config"]))
    if digest != run["config_sha256"] or dev_cfg.get("stage") != "dev":
        raise SystemExit("the dev run was not made with this dev config")
    rule = dev_cfg["selection"]
    res = {}
    for v in rule["order"]:
        per_seed, best = fold_means(dev_run, v, dev_cfg["seeds"])
        res[v] = {"macro_f1_per_seed": per_seed, "macro_f1_mean": float(np.mean(per_seed)), "best_epochs": best}
    chosen, steps = rule["order"][0], []
    for v in rule["order"][1:]:
        gain = 100.0 * (res[v]["macro_f1_mean"] - res[chosen]["macro_f1_mean"])
        steps.append({"challenger": v, "against": chosen, "gain_pts": gain,
                      "replaces": gain >= rule["min_gain_macro_f1_pts"]})
        if gain >= rule["min_gain_macro_f1_pts"]:
            chosen = v
    fixed = max(1, int(round(float(np.median(res[chosen]["best_epochs"])))))
    return chosen, {**rule, "dev_run": str(dev_run), "dev_config_sha256": digest, "dev_label": run["label"],
                    "results": {k: {kk: vv for kk, vv in v.items() if kk != "best_epochs"} for k, v in res.items()},
                    "steps": steps, "chosen": chosen, "fixed_epochs": fixed,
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
    cfg["git"] = t2.git_commit()
    out.write_text(json.dumps(cfg, indent=2) + "\n")
    digest = t2.sha256_bytes(t2.canonical(cfg))
    out.with_suffix(".sha256").write_text(f"{digest}  {out.name} (canonical JSON)\n")
    return {"sha256": digest, **cfg}


def load_config(path: Path) -> tuple[dict, str]:
    path = Path(path)
    cfg = json.loads(path.read_text())
    digest = t2.sha256_bytes(t2.canonical(cfg))
    side = path.with_suffix(".sha256")
    if not side.exists() or side.read_text().split()[0] != digest:
        raise SystemExit(f"frozen config refused: its digest {digest[:12]}... does not match {side.name}")
    if cfg.get("name") != "ml3-model-a":
        raise SystemExit("frozen config refused: not an ML-3 config")
    now = file_hashes()
    if set(cfg["code_sha256"]) != set(FROZEN_FILES):
        raise SystemExit("frozen config refused: it does not hash the current FROZEN_FILES list")
    bad = [f for f, h in cfg["code_sha256"].items() if now.get(f) != h]
    if bad:
        raise SystemExit("frozen config refused: these files changed since the freeze: " + ", ".join(bad))
    return cfg, digest


# --- guard -------------------------------------------------------------------------------

def dev_codes() -> list[str]:
    """The ten development subjects, as the v2 lock records them (read only)."""
    return json.loads(V2_LOCK.read_text())["dev_subjects"]


def guard_dev(subjects, kind: str):
    """At the dev stage no study participant beyond the development subjects
    may be loaded. Checked on the session codes before any window is made."""
    allowed = set(dev_codes())
    bad = [s.code for s in subjects if s.code.startswith("SI-") and s.code not in allowed]
    if bad or (kind == "STUDY" and any(s.code not in allowed for s in subjects)):
        raise SystemExit(f"dev stage refused: subjects outside the development set: {bad}")


def session_codes(data: dict) -> list[str]:
    """Codes from folder names only (no file is opened)."""
    return [p.name.split("_")[0] for p in t2.session_dirs(data["clean_v2"])]


# --- training ----------------------------------------------------------------------------

def _dv3():
    import dataset_v3
    return dataset_v3


def win(cfg: dict, variant: str) -> tuple[int, int]:
    W = int(cfg["variants"][variant]["window_samples"])
    return W, W // 2


def gather_fold(w, nrm: dict, spec, W: int, rng=None, augment_fn=None, mask_fn=None) -> np.ndarray:
    return _dv3().gather(w, nrm["normed"], nrm["neutral"], spec, W, rng, augment_fn, mask_fn,
                         minmax=(nrm["mins"], nrm["maxs"]), neutral_rel=nrm.get("neutral_rel"))


def train_model(cfg, variant, subjects, train, val, spec, gate, keep, seed_key, epochs=None, log=print):
    """train_ml2.train_model with the variant's window length and, when the
    variant says so, random FSR masking of the training windows. With W 100
    and masking off it consumes the random stream exactly as v2 does."""
    import augment as aug_mod
    import augment_v3
    import model_a
    dv2, dv3 = t2._dv2(), _dv3()
    m = cfg["model"]
    v = cfg["variants"][variant]
    W, stride = win(cfg, variant)
    rm = cfg["random_fsr_mask"]
    cols = dv3.foot_cols(spec)
    mask_fn = ((lambda mk, r: augment_v3.random_fsr_mask(mk, cols, r, rm["p"], rm["max_masked_fsr_per_foot"]))
               if v.get("random_mask") else None)
    fit_idx = sorted(set(train) | ({val} if val is not None else set()))
    mins, maxs, empty = dv2.fit_minmax(subjects, fit_idx)
    normed = {(si, ti): dv2.normalize(tr.rows, mins, maxs)
              for si, s in enumerate(subjects) for ti, tr in enumerate(s.trials)}
    neutral = dv2.neutral_values(normed, fit_idx)
    neutral_rel = dv2.rel_neutral(normed, fit_idx, mins, maxs) if spec.rel else None
    nrm = {"mins": mins, "maxs": maxs, "neutral": neutral, "normed": normed, "empty_channels": empty,
           "neutral_rel": neutral_rel}
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    wv = dv3.windows(subjects, [val], W, stride, gate, max_m, keep_trial=keep) if val is not None else None
    xv = gather_fold(wv, nrm, spec, W) if wv is not None else None          # never augmented or masked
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
        w = dv3.windows(subjects, train, W, stride, gate, max_m, offsets, keep_trial=keep)
        x = gather_fold(w, nrm, spec, W, rng, aug_mod.augment if m["augment"] else None,
                        mask_fn if m["augment"] else None)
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


# --- trial level ---------------------------------------------------------------------------

def trial_votes(subject: np.ndarray, trial: np.ndarray, y: np.ndarray, probs: np.ndarray) -> dict:
    """Per (subject, trial): the true class, the majority vote and the
    mean-probability vote (config trial_level)."""
    out = {"key": [], "y": [], "majority": [], "mean_prob": [], "windows": []}
    keys = sorted({(int(s), int(t)) for s, t in zip(subject, trial)})
    for s, t in keys:
        sel = (subject == s) & (trial == t)
        p = probs[sel]
        votes = np.bincount(p.argmax(1), minlength=probs.shape[1])
        mean = p.mean(0)
        tied = np.flatnonzero(votes == votes.max())
        out["key"].append((s, t))
        out["y"].append(int(y[sel][0]))
        out["majority"].append(int(tied[np.argmax(mean[tied])]))
        out["mean_prob"].append(int(mean.argmax()))
        out["windows"].append(int(sel.sum()))
    return {k: (np.asarray(v) if k != "key" else v) for k, v in out.items()}


# --- prep --------------------------------------------------------------------------------

def cmd_prep(a) -> int:
    cfg, digest = load_config(a.config)
    data = json.loads(a.data.read_text())
    if cfg["stage"] == "dev":
        allowed = set(dev_codes())
        names = session_codes(data)
        bad = [c for c in names if c.startswith("SI-") and c not in allowed]
        if bad:
            raise SystemExit(f"dev stage refused before loading: sessions outside the development set: {bad}")
    data_sha = t2.data_hashes(data)
    dv2, dv3 = t2._dv2(), _dv3()
    t0 = time.time()
    subjects, kind = t2.load(cfg, data)
    if cfg["stage"] == "dev":
        guard_dev(subjects, kind)
    if kind == "STUDY" and not a.label:
        raise SystemExit("--label is required for study data (e.g. 'dev N=10')")
    label = f"{kind} {a.label}".strip() if a.label else kind
    out_root = paths.outside_repo(a.out_root, "results")
    tag = label.replace(" ", "-").replace("=", "")
    run_root = out_root / f"{tag}-ml3-loso-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    run_root.mkdir(parents=True)
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    counts = {}
    for v in cfg["variants"]:
        W, stride = win(cfg, v)
        if W in counts:
            continue
        c = dv3.window_counts(subjects, W, stride, max_m, t2.keep_trial_fn(cfg, v))
        counts[W] = {g: {k: sum(c[(s.code, g)][k] for s in subjects) for k in ("gaps", "masked")}
                     for g in dv2.GAITS}
    run = {"label": label, "kind": kind, "config": str(a.config.resolve()), "config_sha256": digest,
           "stage": cfg.get("stage"), "data": data, "data_sha256": data_sha, "git": t2.git_commit(),
           "subjects": [{"code": s.code, "baseline": s.baseline_label, "trials": len(s.trials),
                         "excluded": s.excluded} for s in subjects],
           "window_counts": {str(k): v for k, v in counts.items()},
           "variants": list(cfg["variants"]), "seeds": cfg["seeds"], "prep_seconds": round(time.time() - t0, 1)}
    (run_root / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    print(run_root)
    return 0


# --- run ---------------------------------------------------------------------------------

def cmd_run(a) -> int:
    run = json.loads((a.run_root / "run.json").read_text())
    cfg, digest = load_config(Path(run["config"]))
    if digest != run["config_sha256"]:
        raise SystemExit("config changed since prep")
    data = t2.check_data(run)
    if a.variant not in run["variants"]:
        raise SystemExit(f"{a.variant} is not in this run's variants {run['variants']}")
    if a.seed not in cfg["seeds"]:
        raise SystemExit(f"seed {a.seed} is not one of the config's {cfg['seeds']}")
    t2._tf(cfg["threads"])
    dv3 = _dv3()
    v = cfg["variants"][a.variant]
    subjects, kind = t2.load(cfg, data)
    if cfg["stage"] == "dev":
        guard_dev(subjects, kind)
    spec = t2.input_spec(cfg, a.variant)
    keep = t2.keep_trial_fn(cfg, a.variant)
    gate = v["gate"]
    W, stride = win(cfg, a.variant)
    out = a.run_root / f"{a.variant}_seed-{a.seed}"
    out.mkdir()
    S = len(subjects)
    log_f = (out / "log.txt").open("w")

    def log(msg):
        print(msg, flush=True)
        log_f.write(msg + "\n")
        log_f.flush()
    log(f"[{run['label']}] {a.variant} seed {a.seed}: {S} subjects, window {W}, input width {spec.width}")
    folds, preds = [], {k: [] for k in ("subject", "trial", "start", "y", "rules", "probs", "rotation")}
    t_all = time.time()
    folds_n = S if a.max_folds is None else min(S, a.max_folds)
    for h in range(folds_n):
        t0 = time.time()
        val = (h + 1) % S
        train = [i for i in range(S) if i not in (h, val)]
        assert h not in train and val not in train
        model, hist, best_epoch, nrm = train_model(cfg, a.variant, subjects, train, val, spec, gate, keep,
                                                   [a.seed, h])
        wt = dv3.windows(subjects, [h], W, stride, gate, cfg["window"]["max_masked_fsr_per_foot"],
                         keep_trial=keep)
        xt = gather_fold(wt, nrm, spec, W)                                   # never augmented or masked
        probs = t2.predict(model, xt)
        pred = probs.argmax(axis=1)
        rot = np.asarray([subjects[h].trials[t].rotation for t in wt.trial], dtype=object)
        fold = {"subject": subjects[h].code, "val_subject": subjects[val].code,
                "train_subjects": [subjects[i].code for i in train], "windows": int(len(wt)),
                "best_epoch": best_epoch, "epochs_run": len(hist), "seconds": round(time.time() - t0, 1),
                "acc": float(np.mean(pred == wt.y)) if len(wt) else None,
                "macro_f1": t2.macro_f1(wt.y, pred) if len(wt) else None,
                "recall": t2.recalls(wt.y, pred), "class_windows": np.bincount(wt.y, minlength=5).tolist(),
                "rules_acc": float(np.mean(wt.rules == wt.y)) if len(wt) else None,
                "empty_channels": nrm["empty_channels"], "history": hist}
        folds.append(fold)
        for k, val_ in (("subject", wt.subject), ("trial", wt.trial), ("start", wt.start), ("y", wt.y),
                        ("rules", wt.rules), ("probs", probs), ("rotation", rot)):
            preds[k].append(val_)
        log(f"  fold {h + 1}/{S} {subjects[h].code}: F1 {fold['macro_f1']}, {fold['windows']} windows, "
            f"best epoch {best_epoch}, {fold['seconds']} s")
    cat = {k: np.concatenate(v_) for k, v_ in preds.items()}
    np.savez_compressed(out / "predictions.npz", **{k: (v_.astype(str) if k == "rotation" else v_)
                                                    for k, v_ in cat.items()})
    (out / "folds.json").write_text(json.dumps(folds, indent=2) + "\n")
    summary = {"label": run["label"], "variant": a.variant, "seed": a.seed, "folds": len(folds),
               "seconds": round(time.time() - t_all, 1), "config_sha256": digest}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    log(f"done in {summary['seconds']} s")
    return 0


# --- summarize -----------------------------------------------------------------------------

def _variant_stats(folder: Path, gaits: list[str]) -> dict:
    """One variant x seed folder (v2's or v3's layout): window-level fold-mean
    macro-F1, pooled window recall, trial-level majority / mean-probability
    recall and macro-F1."""
    folds = json.loads((folder / "folds.json").read_text())
    p = np.load(folder / "predictions.npz", allow_pickle=False)
    y, probs = p["y"], p["probs"]
    pred = probs.argmax(1)
    tv = trial_votes(p["subject"], p["trial"], y, probs)
    k = len(gaits)
    return {
        "window_fold_mean_macro_f1": float(np.mean([f["macro_f1"] for f in folds if f["macro_f1"] is not None])),
        "window_recall": t2.recalls(y, pred, k), "window_pooled_macro_f1": t2.macro_f1(y, pred),
        "trial_majority_recall": t2.recalls(tv["y"], tv["majority"], k),
        "trial_majority_macro_f1": t2.macro_f1(tv["y"], tv["majority"]),
        "trial_mean_prob_recall": t2.recalls(tv["y"], tv["mean_prob"], k),
        "trial_mean_prob_macro_f1": t2.macro_f1(tv["y"], tv["mean_prob"]),
        "trials": int(len(tv["y"])), "trial_class_counts": np.bincount(tv["y"], minlength=k).tolist(),
        "best_epochs": [f["best_epoch"] for f in folds], "folds": [f["subject"] for f in folds],
        "fold_macro_f1": [f["macro_f1"] for f in folds]}


def _ms(xs) -> tuple[float, float]:
    xs = [x for x in xs if x is not None]
    return (float(np.mean(xs)), float(np.std(xs, ddof=1)) if len(xs) > 1 else 0.0) if xs else (float("nan"), 0.0)


def summarize(run_root: Path, v2_run: Path | None = None) -> Path:
    run_root = paths.outside_repo(run_root, "the summary")
    run = json.loads((run_root / "run.json").read_text())
    cfg = json.loads(Path(run["config"]).read_text())
    G = t2._dv2().GAITS
    seeds = cfg["seeds"]
    sources = {v: {s: run_root / f"{v}_seed-{s}" for s in seeds} for v in run["variants"]}
    if v2_run is not None:
        sources["v2_rel (v2 dev run)"] = {s: Path(v2_run) / f"v2_rel_seed-{s}" for s in seeds}
    stats = {v: {s: _variant_stats(f, G) for s, f in fs.items() if (f / "folds.json").exists()}
             for v, fs in sources.items()}
    out = {"label": run["label"], "config_sha256": run["config_sha256"], "gaits": G, "variants": {}}
    L = [f"# ML-3 v3 development results [{run['label']}]", "",
         f"**[{run['label']}] {len(run['subjects'])} subjects. Numbers stay outside the repo.**", "",
         f"Config SHA-256 `{run['config_sha256']}`; git `{run['git']}`.", ""]
    g2 = cfg["g2"]
    for gv in g2["variants"]:
        st = stats.get(gv, {})
        if len(st) != len(seeds):
            continue
        f1s = [st[s]["window_fold_mean_macro_f1"] for s in seeds]
        m = float(np.mean(f1s))
        stop = m >= g2["stop_if_macro_f1_at_least"]
        L += [f"## G2 shortcut check: {gv} (masks only, FSR zeroed)", "",
              "Macro-F1 per seed: " + ", ".join(f"{100 * x:.1f} %" for x in f1s) + f"; mean {100 * m:.1f} %. "
              f"Threshold {100 * g2['stop_if_macro_f1_at_least']:.0f} % → "
              + ("**G2 TRIGGERED: stop**" if stop else "not triggered") + ".", ""]
        out.setdefault("g2", {})[gv] = {"per_seed": f1s, "mean": m, "triggered": stop}
    L += ["## Window and trial level (mean ± SD over seeds)", "",
          "| variant | window macro-F1 (fold mean) | trial macro-F1 (majority) | trial macro-F1 (mean prob) |",
          "|---|---|---|---|"]
    for v, st in stats.items():
        if len(st) != len(seeds):
            continue
        row = {}
        for key in ("window_fold_mean_macro_f1", "trial_majority_macro_f1", "trial_mean_prob_macro_f1"):
            row[key] = _ms([st[s][key] for s in seeds])
        for key in ("window_recall", "trial_majority_recall", "trial_mean_prob_recall"):
            row[key] = [_ms([st[s][key][c] for s in seeds]) for c in range(len(G))]
        row["best_epochs"] = sum((st[s]["best_epochs"] for s in seeds), [])
        row["per_seed"] = {s: st[s] for s in seeds}
        out["variants"][v] = row
        L.append(f"| {v} | " + " | ".join(f"{100 * row[k][0]:.1f} ± {100 * row[k][1]:.1f}" for k in
                                          ("window_fold_mean_macro_f1", "trial_majority_macro_f1",
                                           "trial_mean_prob_macro_f1")) + " |")
    for key, title in (("window_recall", "window level"), ("trial_majority_recall", "trial level, majority"),
                       ("trial_mean_prob_recall", "trial level, mean probability")):
        L += ["", f"## Per-class recall, {title} (mean ± SD over seeds; ≥ 80 % in bold)", "",
              "| variant | " + " | ".join(G) + " |", "|---|" + "---|" * len(G)]
        for v, row in out["variants"].items():
            cells = []
            for m_, sd in row[key]:
                c = f"{100 * m_:.0f} ± {100 * sd:.0f}"
                cells.append(f"**{c}**" if m_ >= 0.80 else c)
            L.append(f"| {v} | " + " | ".join(cells) + " |")
    (run_root / "summary.md").write_text("\n".join(L) + "\n")
    (run_root / "summary_ml3.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    return run_root / "summary.md"


def cmd_summarize(a) -> int:
    print(summarize(a.run_root, a.v2_run))
    return 0


# --- holdout (final stage, through final_ml3.py) -------------------------------------------

def cmd_holdout(a) -> int:
    cfg, digest = load_config(a.config)
    if cfg.get("stage") != "final":
        raise SystemExit("holdout needs the final (stage 'final') config")
    data = json.loads(a.data.read_text())
    data_sha = t2.data_hashes(data)
    t2._tf(cfg["threads"])
    dv3 = _dv3()
    G = t2._dv2().GAITS
    train_codes, test_codes = a.train_codes.split(","), a.test_codes.split(",")
    if set(train_codes) & set(test_codes):
        raise SystemExit("train and test subjects overlap")
    subjects, kind = t2.load(cfg, data, codes=train_codes + test_codes)
    idx = {s.code: i for i, s in enumerate(subjects)}
    missing = [c for c in train_codes + test_codes if c not in idx]
    if missing:
        raise SystemExit(f"subjects not found: {missing}")
    epochs = int(cfg["fixed_epochs"])
    spec = t2.input_spec(cfg, "primary")
    gate = cfg["variants"]["primary"]["gate"]
    keep = t2.keep_trial_fn(cfg, "primary")
    W, stride = win(cfg, "primary")
    max_m = cfg["window"]["max_masked_fsr_per_foot"]
    label = f"{kind} {a.label}".strip()
    out = paths.outside_repo(a.out_root, "results") / \
        f"{label.replace(' ', '-').replace('=', '')}-ml3-holdout-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True)
    rows, preds, pooled = [], [], {}
    for seed in cfg["seeds"]:
        train = [idx[c] for c in train_codes]
        model, hist, _, nrm = train_model(cfg, "primary", subjects, train, None, spec, gate, keep,
                                          [seed, 999], epochs)
        ys, ps, ss, ts = [], [], [], []
        for c in test_codes:
            wt = dv3.windows(subjects, [idx[c]], W, stride, gate, max_m, keep_trial=keep)
            probs = t2.predict(model, gather_fold(wt, nrm, spec, W))
            p = probs.argmax(1)
            rows.append({"seed": seed, "subject": c, "windows": int(len(wt)),
                         "macro_f1": t2.macro_f1(wt.y, p) if len(wt) else None, "recall": t2.recalls(wt.y, p),
                         "class_windows": np.bincount(wt.y, minlength=5).tolist()})
            preds.append({"seed": seed, "subject": c, "trial": wt.trial.tolist(), "y": wt.y.tolist(),
                          "probs": probs.tolist()})
            ys.append(wt.y), ps.append(probs), ss.append(wt.subject), ts.append(wt.trial)
        y, probs = np.concatenate(ys), np.concatenate(ps)
        tv = trial_votes(np.concatenate(ss), np.concatenate(ts), y, probs)
        pooled[seed] = {"window_recall": t2.recalls(y, probs.argmax(1), len(G)),
                        "window_macro_f1": t2.macro_f1(y, probs.argmax(1)),
                        "trial_majority_recall": t2.recalls(tv["y"], tv["majority"], len(G)),
                        "trial_majority_macro_f1": t2.macro_f1(tv["y"], tv["majority"]),
                        "trial_mean_prob_recall": t2.recalls(tv["y"], tv["mean_prob"], len(G)),
                        "trial_mean_prob_macro_f1": t2.macro_f1(tv["y"], tv["mean_prob"]),
                        "trials": int(len(tv["y"]))}
    (out / "holdout.json").write_text(json.dumps({
        "label": label, "config_sha256": digest, "data": data, "data_sha256": data_sha, "epochs": epochs,
        "window_samples": W, "train": train_codes, "test": test_codes, "rows": rows, "pooled": pooled,
        "predictions": preds}, indent=2) + "\n")
    print(out)
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--stage", choices=["dev", "final"], required=True)
    f.add_argument("--dev-run", type=Path)
    f.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("prep")
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--label", default="")
    p.add_argument("--out-root", type=Path, default=DEFAULT_OUT)
    r = sub.add_parser("run")
    r.add_argument("--run-root", type=Path, required=True)
    r.add_argument("--variant", required=True)
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--max-folds", type=int, default=None, help="pipeline tests only")
    s = sub.add_parser("summarize")
    s.add_argument("--run-root", type=Path, required=True)
    s.add_argument("--v2-run", type=Path, default=None, help="the v2 dev LOSO run, for v2_rel's trial level")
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
            print(json.dumps({k: res["selection"][k] for k in ("chosen", "fixed_epochs")}, indent=2))
        print(res["sha256"])
        return 0
    return {"prep": cmd_prep, "run": cmd_run, "summarize": cmd_summarize, "holdout": cmd_holdout}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
