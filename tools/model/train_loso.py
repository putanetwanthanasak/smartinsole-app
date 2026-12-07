# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3", "scipy<1.17", "matplotlib<3.11"]
# ///
"""Model A: leave-one-subject-out (LOSO) cross-validation (ML-1).

  uv run tools/model/train_loso.py SESSIONS... [options]

SESSIONS are capture session folders, or folders holding them. For each
held-out subject h (one fold per subject):

  inner validation  the next subject after h (sorted codes, wrapping):
                    early stopping only (user decision 2026-12-07, 4a)
  Min-Max           fitted on every subject except h (the training
                    subjects, the validation one included), "ทางเอ"
  training          every subject except h and the validation one, with
                    augmentation when --augment on (augment.py; window
                    shift here), never on h or the validation subject
  test              h's windows: the model's class, and the frozen app's
                    rules (rules_baseline.py) on the same windows

Results go to --out-root (default ~/smartinsole-data/models, never the
repo) in <KIND>-ml1-loso-<time>/, one folder per configuration
(<filter>_<channels>_aug-<on|off>_seed-<n>), then compare_runs.py writes
summary.md. KIND is SYNTHETIC, REHEARSAL or STUDY and is printed on every
table and figure.

Window filter (--filter): walking (default; the app's own condition), all,
or auto = walking, plus all as a sensitivity check when the walking
filter removes more than --sensitivity-loss (20 %) of any class's windows
over all subjects (user decision 2026-12-07; --sensitivity-scope subject
also triggers on any one subject's class; such cells are flagged in
windows.md either way).
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import augment as aug_mod  # noqa: E402
import dataset  # noqa: E402
import model_a  # noqa: E402
import preprocess  # noqa: E402

ROOT = HERE.parents[1]
GAITS = dataset.GAITS
DEFAULT_OUT = Path.home() / "smartinsole-data" / "models"


def find_sessions(paths: list[str]) -> list[Path]:
    out = []
    for p in map(lambda s: Path(s).expanduser(), paths):
        if (p / "session.json").exists():
            out.append(p)
        else:
            found = sorted(d for d in p.iterdir() if (d / "session.json").exists())
            if not found:
                raise SystemExit(f"{p}: no capture sessions")
            out.extend(found)
    return out


def git_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def banner(kind: str) -> str:
    return {
        "SYNTHETIC": "SYNTHETIC DATA: a pipeline test only, NOT study results. "
                     "The numbers say nothing about real gait.",
        "REHEARSAL": "REHEARSAL DATA (TEST- captures, simulator boards): a pipeline test only, "
                     "NOT study results.",
        "STUDY": "Study data (SI- subjects), leave-one-subject-out.",
    }[kind]


# --- Metrics ---------------------------------------------------------------------

def confusion(y: np.ndarray, p: np.ndarray, cols: int = 5) -> np.ndarray:
    """Rows = true class; columns = predicted class, and for cols 6 a last
    column for "no result" (p == -1)."""
    m = np.zeros((5, cols), dtype=np.int64)
    for t, q in zip(y, p):
        m[t, q if q >= 0 else cols - 1] += 1
    return m


def macro_f1(y: np.ndarray, p: np.ndarray) -> float:
    """Mean F1 over the classes present in y (a "no result" prediction is a
    miss for its true class)."""
    f1s = []
    for c in np.unique(y):
        tp = np.sum((y == c) & (p == c))
        fp = np.sum((y != c) & (p == c))
        fn = np.sum((y == c) & (p != c))
        f1s.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f1s)) if f1s else float("nan")


def score(y: np.ndarray, probs: np.ndarray, rules: np.ndarray, min_conf: float) -> dict:
    pred = probs.argmax(axis=1)
    conf = probs.max(axis=1)
    hybrid = np.where(conf >= min_conf, pred, rules)
    four = y != GAITS.index("rotated_foot")
    n = len(y)
    return {
        "windows": int(n),
        "model_acc": float(np.mean(pred == y)) if n else float("nan"),
        "model_f1": macro_f1(y, pred) if n else float("nan"),
        "model_confident": float(np.mean(conf >= min_conf)) if n else float("nan"),
        "rules_acc": float(np.mean(rules == y)) if n else float("nan"),
        "rules_f1": macro_f1(y, rules) if n else float("nan"),
        "rules_coverage": float(np.mean(rules >= 0)) if n else float("nan"),
        "rules_acc_4class": float(np.mean(rules[four] == y[four])) if four.any() else float("nan"),
        "model_acc_4class": float(np.mean(pred[four] == y[four])) if four.any() else float("nan"),
        "hybrid_acc": float(np.mean(hybrid == y)) if n else float("nan"),
    }


def plot_confusion(m: np.ndarray, cols: list[str], title: str, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = m.sum(axis=1, keepdims=True)
    frac = np.divide(m, rows, out=np.zeros(m.shape), where=rows > 0)
    fig, ax = plt.subplots(figsize=(1.3 * len(cols) + 2, 5.5))
    ax.imshow(frac, cmap="Blues", vmin=0, vmax=1)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, f"{frac[i, j]:.2f}\n({m[i, j]})", ha="center", va="center",
                    color="white" if frac[i, j] > 0.6 else "black", fontsize=8)
    ax.set_xticks(range(len(cols)), cols, rotation=30, ha="right")
    ax.set_yticks(range(5), GAITS)
    ax.set_xlabel("predicted")
    ax.set_ylabel("instructed gait")
    ax.set_title(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --- One configuration -----------------------------------------------------------

def predict(model, x: np.ndarray, batch: int = 512) -> np.ndarray:
    """gait_probs for [x] (direct calls: Keras's predict() runs a tf.data
    pipeline that only adds log noise here)."""
    if len(x) == 0:
        return np.zeros((0, 5), dtype=np.float32)
    return np.concatenate([model(x[i:i + batch], training=False)["gait_probs"].numpy()
                           for i in range(0, len(x), batch)])


def run_config(subjects, kind, cfg: dict, out: Path, model_input: dict, min_conf: float,
               max_folds: int | None, log) -> dict:
    W, stride = model_input["windowSamples"], model_input["strideSamples"]
    ch = dataset.channel_indices(cfg["channels"], model_input)
    S = len(subjects)
    if S < 2:
        raise SystemExit("LOSO needs at least 2 subjects")
    # With 2 subjects there is nobody left for an inner validation subject:
    # train on the other one for exactly --epochs, no early stopping
    # (rehearsal pipeline tests only; the study has about 12).
    use_val = S >= 3
    out.mkdir(parents=True)
    folds, histories = [], {}
    pooled = {"y": [], "probs": [], "rules": []}
    t_cfg = time.time()
    for h in range(S if max_folds is None else min(S, max_folds)):
        t0 = time.time()
        val = (h + 1) % S if use_val else None
        fit_idx = [i for i in range(S) if i != h]
        train = [i for i in fit_idx if i != val]
        # The held-out subject never reaches the Min-Max fit or training.
        assert h not in fit_idx and h not in train and val not in train
        mins, maxs = dataset.fit_minmax(subjects, fit_idx)
        normed = {(si, ti): dataset.normalize(tr.rows, mins, maxs)
                  for si, s in enumerate(subjects) for ti, tr in enumerate(s.trials)}
        wv = dataset.windows(subjects, [val] if use_val else [], W, stride, filt=cfg["filter"])
        wt = dataset.windows(subjects, [h], W, stride, filt=cfg["filter"])
        xv = dataset.gather(subjects, wv, normed, W, ch)
        xt = dataset.gather(subjects, wt, normed, W, ch)
        model_a.seed_everything(cfg["seed"] * 1000 + h)
        rng = np.random.default_rng([cfg["seed"], h])
        model = model_a.build(W, len(ch))
        tm = model_a.trainable(model)
        best, best_epoch, best_w, wait = float("inf"), 0, None, 0
        hist = []
        for epoch in range(1, cfg["epochs"] + 1):
            offsets = None
            if cfg["augment"]:
                offsets = {(si, ti, int(r)): int(rng.integers(0, stride))
                           for si in train for ti, tr in enumerate(subjects[si].trials)
                           for r in np.unique(tr.run[tr.run >= 0])}
            w = dataset.windows(subjects, train, W, stride, offsets, filt=cfg["filter"])
            assert not np.isin(w.subject, [h] + ([val] if use_val else [])).any()
            x = dataset.gather(subjects, w, normed, W, ch)
            if cfg["augment"]:
                x = aug_mod.augment(x, rng)
            perm = rng.permutation(len(w.y))
            r = tm.fit(x[perm], w.y[perm], batch_size=cfg["batch"], epochs=1, verbose=0,
                       shuffle=False)
            vl, va = tm.evaluate(xv, wv.y, batch_size=256, verbose=0) if len(wv.y) else (float("nan"),) * 2
            hist.append({"epoch": epoch, "loss": r.history["loss"][0],
                         "acc": r.history["accuracy"][0], "val_loss": vl, "val_acc": va})
            if not use_val:
                best_epoch, best_w = epoch, None  # the last epoch's weights
            elif vl < best - 1e-4:
                best, best_epoch, best_w, wait = vl, epoch, model.get_weights(), 0
            else:
                wait += 1
                if wait >= cfg["patience"]:
                    break
        if best_w is not None:
            model.set_weights(best_w)
        probs = predict(model, xt)
        sc = score(wt.y, probs, wt.rules, min_conf)
        fold = {"subject": subjects[h].code,
                "val_subject": subjects[val].code if use_val else None,
                "minmax_subjects": [subjects[i].code for i in fit_idx],
                "train_subjects": [subjects[i].code for i in train],
                "train_windows_last_epoch": int(len(w.y)), "best_epoch": best_epoch,
                "epochs_run": len(hist), "seconds": round(time.time() - t0, 1), **sc}
        folds.append(fold)
        histories[subjects[h].code] = hist
        for k, v in (("y", wt.y), ("probs", probs), ("rules", wt.rules)):
            pooled[k].append(v)
        log(f"    fold {h + 1}/{S} {subjects[h].code}: model {sc['model_acc']:.3f} "
            f"rules {sc['rules_acc']:.3f} ({sc['windows']} windows, best epoch {best_epoch}, "
            f"{fold['seconds']} s)")
    y = np.concatenate(pooled["y"])
    probs = np.concatenate(pooled["probs"])
    rules = np.concatenate(pooled["rules"])
    cm_model = confusion(y, probs.argmax(axis=1))
    cm_rules = confusion(y, rules, cols=6)
    keys = [k for k in folds[0] if isinstance(folds[0][k], (int, float)) and k != "best_epoch"]
    summary = {
        "kind": kind, "banner": banner(kind), "config": cfg,
        "folds": len(folds), "subjects": [s.code for s in subjects],
        "mean": {k: float(np.nanmean([f[k] for f in folds])) for k in keys},
        "sd": {k: float(np.nanstd([f[k] for f in folds], ddof=1)) if len(folds) > 1 else 0.0
               for k in keys},
        "pooled": score(y, probs, rules, min_conf),
        "best_epochs": [f["best_epoch"] for f in folds],
        "seconds": round(time.time() - t_cfg, 1),
        "confusion_model": cm_model.tolist(), "confusion_rules": cm_rules.tolist(),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "history.json").write_text(json.dumps(histories) + "\n")
    with (out / "folds.csv").open("w", newline="") as f:
        cols = [k for k in folds[0] if not isinstance(folds[0][k], list)]
        wr = csv.DictWriter(f, cols, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(folds)
    (out / "folds.json").write_text(json.dumps(folds, indent=2) + "\n")
    for name, m, cols in (("model", cm_model, GAITS), ("rules", cm_rules, GAITS + ["no result"])):
        with (out / f"confusion_{name}.csv").open("w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["instructed \\ predicted"] + cols)
            for g, row in zip(GAITS, m):
                wr.writerow([g] + row.tolist())
        tag = f"{cfg['filter']}, {cfg['channels']}, aug {'on' if cfg['augment'] else 'off'}, seed {cfg['seed']}"
        plot_confusion(m, cols, f"[{kind}] {'Model A' if name == 'model' else 'App rules'} "
                       f"(LOSO, pooled; {tag})", out / f"confusion_{name}.png")
    return summary


# --- Main ---------------------------------------------------------------------

def write_counts(subjects, counts: dict, run_root: Path, kind: str, threshold: float,
                 scope: str = "pooled") -> bool:
    """windows.csv / windows.md; True when the walking filter removes more
    than [threshold] of a class's windows: pooled over the subjects (scope
    "pooled", the default), or also for any one subject (scope "subject").
    Cells over the threshold are flagged either way."""
    with (run_root / "windows.csv").open("w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["kind", "subject", "class", "windows_all", "windows_walking", "lost_pct",
                     "trimmed_rows"])
        for (code, g), v in counts.items():
            lost = 100 * (1 - v["walking"] / v["all"]) if v["all"] else 0.0
            wr.writerow([kind, code, g, v["all"], v["walking"], f"{lost:.1f}", v["trimmed_rows"]])
    triggered = False
    lines = [f"# Windows per class per subject [{kind}]", "", f"**{banner(kind)}**", "",
             "Windows of 100 rows, stride 50, after the trim; `all` = every window, "
             "`walking` = after the walking filter (both feet walking at the window's "
             "last row, the app's condition). Cells: walking / all (lost %).", "",
             "| subject | " + " | ".join(GAITS) + " |", "|---" * (len(GAITS) + 1) + "|"]
    for s in subjects:
        cells = []
        for g in GAITS:
            v = counts[(s.code, g)]
            lost = 100 * (1 - v["walking"] / v["all"]) if v["all"] else 0.0
            flag = " **!**" if lost > threshold * 100 else ""
            if scope == "subject":
                triggered |= lost > threshold * 100
            cells.append(f"{v['walking']} / {v['all']} ({lost:.1f} %){flag}")
        lines.append(f"| {s.code} | " + " | ".join(cells) + " |")
    pooled = []
    for g in GAITS:
        a = sum(counts[(s.code, g)]["all"] for s in subjects)
        wk = sum(counts[(s.code, g)]["walking"] for s in subjects)
        lost = 100 * (1 - wk / a) if a else 0.0
        triggered |= lost > threshold * 100
        pooled.append(f"{wk} / {a} ({lost:.1f} %)" + (" **!**" if lost > threshold * 100 else ""))
    lines.append("| **all** | " + " | ".join(pooled) + " |")
    trimmed = sum(v["trimmed_rows"] for v in counts.values())
    lines += ["", f"Rows removed by the trim: {trimmed} in total.",
              f"**!** = more than {threshold * 100:.0f} % lost. The sensitivity check runs when "
              + ("any class's pooled row" if scope == "pooled" else "any cell")
              + f" is over {threshold * 100:.0f} %: "
              + ("the sensitivity check (filter `all`) runs too." if triggered
                 else "none, so no sensitivity check is needed.")]
    (run_root / "windows.md").write_text("\n".join(lines) + "\n")
    return triggered


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Model A LOSO cross-validation (ML-1)")
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--out-root", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--channels", default="both,pressure,imu")
    ap.add_argument("--augment", default="on,off")
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--filter", default="auto", choices=["auto", "walking", "all"])
    ap.add_argument("--sensitivity-loss", type=float, default=0.20)
    ap.add_argument("--sensitivity-scope", default="pooled", choices=["pooled", "subject"],
                    help="pooled: a class over all subjects (default); subject: also any one subject")
    ap.add_argument("--trim-s", type=float, default=3.0)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--patience", type=int, default=8)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--max-folds", type=int, default=None, help="timing runs only")
    ap.add_argument("--rehearsal-baseline", action="store_true",
                    help="TEST- sessions only: calibration median without the rules")
    a = ap.parse_args(argv)
    out_root = a.out_root.expanduser().resolve()
    if out_root == ROOT or ROOT in out_root.parents:
        raise SystemExit("results never go inside the repo")
    model_input = preprocess.load_json(preprocess.MODEL_INPUT)
    min_conf = preprocess.load_json(preprocess.THRESHOLDS)["model"]["minConfidence"]

    t0 = time.time()
    subjects, kind = dataset.load_subjects(find_sessions(a.sessions), model_input, a.trim_s,
                                           a.rehearsal_baseline)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_root = out_root / f"{kind}-ml1-loso-{stamp}"
    run_root.mkdir(parents=True)
    log_f = (run_root / "log.txt").open("w")

    def log(msg: str) -> None:
        print(msg, flush=True)
        log_f.write(msg + "\n")
        log_f.flush()
    log(f"[{kind}] {banner(kind)}")
    log(f"{len(subjects)} subjects loaded in {time.time() - t0:.1f} s: "
        + ", ".join(f"{s.code} ({s.baseline_source})" for s in subjects))
    W, stride = model_input["windowSamples"], model_input["strideSamples"]
    counts = dataset.window_counts(subjects, W, stride)
    triggered = write_counts(subjects, counts, run_root, kind, a.sensitivity_loss,
                             a.sensitivity_scope)
    filters = {"auto": ["walking"] + (["all"] if triggered else []),
               "walking": ["walking"], "all": ["all"]}[a.filter]
    log(f"window filters: {filters}" + (" (sensitivity check triggered)" if triggered else ""))
    run = {"kind": kind, "banner": banner(kind), "git": git_commit(), "started": stamp,
           "args": {k: str(v) for k, v in vars(a).items()},
           "subjects": [{"code": s.code, "baseline": s.baseline_source} for s in subjects],
           "sessions": [str(p) for p in find_sessions(a.sessions)],
           "filters": filters, "sensitivity_triggered": triggered,
           "model_input_version": model_input["version"], "trim_s": a.trim_s,
           "inner_validation": len(subjects) >= 3}
    if len(subjects) < 3:
        log(f"only {len(subjects)} subjects: no inner validation subject, every fold trains "
            f"for exactly {a.epochs} epochs")
    (run_root / "run.json").write_text(json.dumps(run, indent=2) + "\n")
    for filt in filters:
        for chs in a.channels.split(","):
            for au in a.augment.split(","):
                for seed in map(int, a.seeds.split(",")):
                    cfg = {"filter": filt, "channels": chs, "augment": au == "on", "seed": seed,
                           "epochs": a.epochs, "patience": a.patience, "batch": a.batch}
                    name = f"{filt}_{chs}_aug-{au}_seed-{seed}"
                    log(f"== {name}")
                    s = run_config(subjects, kind, cfg, run_root / name, model_input, min_conf,
                                   a.max_folds, log)
                    log(f"   mean model acc {s['mean']['model_acc']:.3f}, macro-F1 "
                        f"{s['mean']['model_f1']:.3f}; rules {s['mean']['rules_acc']:.3f}; "
                        f"{s['seconds']} s")
    import compare_runs
    compare_runs.write_summary(run_root)
    log(f"done in {time.time() - t0:.0f} s: {run_root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
