"""ML-2 result tables (not part of the frozen recipe): reads a train_ml2.py run
folder and writes summary.md, confusion_<variant>.csv/.png.

  uv run tools/model/train_ml2.py summarize --run-root RUN
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _dv2():
    import dataset_v2
    return dataset_v2


def _load_variant(run_root: Path, variant: str, seeds: list[int]):
    out = {}
    for s in seeds:
        d = run_root / f"{variant}_seed-{s}"
        if not (d / "summary.json").exists():
            continue
        p = dict(np.load(d / "predictions.npz", allow_pickle=False))
        out[s] = {"folds": json.loads((d / "folds.json").read_text()), "pred": p}
    return out


def _mean_sd(xs):
    xs = [x for x in xs if x is not None and not np.isnan(x)]
    if not xs:
        return float("nan"), float("nan"), 0
    return float(np.mean(xs)), float(np.std(xs, ddof=1)) if len(xs) > 1 else 0.0, len(xs)


def _fmt(m, sd, n=None, pct=True):
    if np.isnan(m):
        return "–"
    k = 100 if pct else 1
    return f"{m * k:.1f} ± {sd * k:.1f}" + (f" (n={n})" if n is not None else "")


def confusion(y, p):
    m = np.zeros((5, 5), dtype=np.int64)
    for t, q in zip(y, p):
        m[t, q] += 1
    return m


def plot_confusion(m, title, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    dv2 = _dv2()
    rows = m.sum(axis=1, keepdims=True)
    frac = np.divide(m, rows, out=np.zeros(m.shape), where=rows > 0)
    fig, ax = plt.subplots(figsize=(7.5, 5.8))
    ax.imshow(frac, cmap="Blues", vmin=0, vmax=1)
    for i in range(5):
        for j in range(5):
            ax.text(j, i, f"{frac[i, j]:.2f}\n({m[i, j]})", ha="center", va="center",
                    color="white" if frac[i, j] > 0.6 else "black", fontsize=8)
    ax.set_xticks(range(5), dv2.GAITS, rotation=30, ha="right")
    ax.set_yticks(range(5), dv2.GAITS)
    ax.set_xlabel("predicted")
    ax.set_ylabel("instructed gait")
    ax.set_title(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def variant_section(label, name, res, gaits) -> tuple[list[str], dict]:
    L = [f"## {name} [{label}]", ""]
    if not res:
        return L + ["(not run)", ""], {}
    seeds = sorted(res)
    L += ["### Per fold (held-out subject): accuracy / macro-F1 %, windows", "",
          "| subject | " + " | ".join(f"seed {s}" for s in seeds) + " |", "|---|" + "---|" * len(seeds)]
    subs = [f["subject"] for f in res[seeds[0]]["folds"]]
    for i, code in enumerate(subs):
        cells = []
        for s in seeds:
            f = res[s]["folds"][i]
            cells.append("–" if f["acc"] is None else
                         f"{100 * f['acc']:.1f} / {100 * f['macro_f1']:.1f} ({f['windows']})")
        L.append(f"| {code} | " + " | ".join(cells) + " |")
    L += ["", "### Mean ± SD over folds (per seed), and the mean over seeds", "",
          "| seed | accuracy % | macro-F1 % | " + " | ".join(f"recall {g} %" for g in gaits) + " |",
          "|---|---|---|" + "---|" * len(gaits)]
    agg = {"acc": [], "f1": [], "rec": [[] for _ in gaits]}
    for s in seeds:
        fo = res[s]["folds"]
        acc = _mean_sd([f["acc"] for f in fo])
        f1 = _mean_sd([f["macro_f1"] for f in fo])
        rec = [_mean_sd([f["recall"][c] for f in fo]) for c in range(len(gaits))]
        agg["acc"].append(acc[0])
        agg["f1"].append(f1[0])
        for c in range(len(gaits)):
            agg["rec"][c].append(rec[c][0])
        L.append(f"| {s} | {_fmt(acc[0], acc[1])} | {_fmt(f1[0], f1[1])} | "
                 + " | ".join(_fmt(r[0], r[1], r[2]) for r in rec) + " |")
    ma, mf = _mean_sd(agg["acc"]), _mean_sd(agg["f1"])
    L.append(f"| mean of seeds (± SD over seeds) | {_fmt(*ma[:2])} | {_fmt(*mf[:2])} | "
             + " | ".join(_fmt(*_mean_sd(r)[:2]) for r in agg["rec"]) + " |")
    L += ["", "Per-class recall per seed: mean ± SD over the folds whose held-out subject has windows of "
          "that class (n = folds).", ""]
    # pooled confusion, all seeds summed
    cm = sum(confusion(r["pred"]["y"], r["pred"]["probs"].argmax(axis=1)) for r in res.values())
    L += ["### Pooled confusion matrix (all folds, seeds summed; rows = instructed gait)", "",
          "| instructed \\ predicted | " + " | ".join(gaits) + " | recall % |", "|---|" + "---|" * (len(gaits) + 1)]
    for i, g in enumerate(gaits):
        tot = cm[i].sum()
        L.append(f"| {g} | " + " | ".join(str(v) for v in cm[i]) + f" | {100 * cm[i, i] / tot:.1f} |" if tot else
                 f"| {g} | " + " | ".join(str(v) for v in cm[i]) + " | – |")
    # rotated by rotation
    rot_rows = []
    for rot in ("in_toeing", "out_toeing"):
        hits = n = 0
        for r in res.values():
            p = r["pred"]
            m = (p["y"] == gaits.index("rotated_foot")) & (p["rotation"] == rot)
            n += int(m.sum())
            hits += int((p["probs"].argmax(axis=1)[m] == p["y"][m]).sum())
        rot_rows.append(f"| {rot} | {n} | {100 * hits / n:.1f} |" if n else f"| {rot} | 0 | – |")
    L += ["", "### rotated_foot recall by rotation (pooled, seeds summed)", "",
          "| rotation | windows | recall % |", "|---|---|---|"] + rot_rows + [""]
    return L, {"cm": cm, "mean_f1": mf[0], "mean_acc": ma[0]}


def paired(res_a, res_b, gaits) -> list[str]:
    """Per-class recall difference b − a on the same windows, per seed (pooled
    over folds) and per fold (mean ± SD), plus the number of folds better /
    worse."""
    L = ["| class | " + " | ".join(f"seed {s}: pooled Δ (pts)" for s in sorted(res_a)) +
         " | per-fold Δ mean ± SD (all seeds) | folds better / worse / equal |",
         "|---|" + "---|" * (len(res_a) + 2)]
    for c, g in enumerate(gaits):
        cells, fold_d = [], []
        better = worse = equal = 0
        for s in sorted(res_a):
            if s not in res_b:
                cells.append("–")
                continue
            pa, pb = res_a[s]["pred"], res_b[s]["pred"]
            ka = np.stack([pa["subject"], pa["trial"], pa["start"]], 1)
            kb = np.stack([pb["subject"], pb["trial"], pb["start"]], 1)
            if not np.array_equal(ka, kb):
                cells.append("windows differ")
                continue
            m = pa["y"] == c
            if not m.any():
                cells.append("–")
                continue
            ra = np.mean(pa["probs"].argmax(1)[m] == c)
            rb = np.mean(pb["probs"].argmax(1)[m] == c)
            cells.append(f"{100 * (rb - ra):+.1f} ({100 * ra:.1f} → {100 * rb:.1f})")
            for fa, fb in zip(res_a[s]["folds"], res_b[s]["folds"]):
                if fa["recall"][c] is None:
                    continue
                d = fb["recall"][c] - fa["recall"][c]
                fold_d.append(d)
                better += d > 1e-9
                worse += d < -1e-9
                equal += abs(d) <= 1e-9
        md = _mean_sd(fold_d)
        L.append(f"| {g} | " + " | ".join(cells) + f" | {_fmt(md[0], md[1])} | {better} / {worse} / {equal} |")
    return L


def summarize(run_root: Path) -> Path:
    import paths
    run_root = paths.outside_repo(run_root, 'the summary')
    run = json.loads((run_root / "run.json").read_text())
    cfg = json.loads(Path(run["config"]).read_text())
    dv2 = _dv2()
    G = dv2.GAITS
    label = run["label"]
    seeds = cfg["seeds"]
    res = {v: _load_variant(run_root, v, seeds) for v in run["variants"]}
    L = [f"# ML-2 Model A results [{label}]", "",
         f"**[{label}] Every number below is from {len(run['subjects'])} subjects "
         f"({', '.join(x['code'] for x in run['subjects'])}).**", "",
         f"Frozen config SHA-256 `{run['config_sha256']}`; git `{run['git']}`.", ""]
    g2 = cfg["g2"]
    # v1 configs name one variant (plus the conditional no-gate twin); v2 a list. Every
    # shortcut variant in the run is checked against the threshold.
    g2_vars = [v for v in run["variants"] if v.startswith("shortcut_masks_only")]
    for gv in g2_vars:
        sc = res.get(gv, {})
        if not sc:
            continue
        f1s = [_mean_sd([f["macro_f1"] for f in r["folds"]])[0] for r in sc.values()]
        m = float(np.mean(f1s))
        stop = m >= g2["stop_if_macro_f1_at_least"]
        L += [f"## G2 shortcut check: {gv} (masks only, FSR zeroed)", "",
              f"Macro-F1 per seed (mean over folds): " + ", ".join(f"{100 * x:.1f} %" for x in f1s)
              + f"; mean {100 * m:.1f} %. Threshold {100 * g2['stop_if_macro_f1_at_least']:.0f} % → "
              + ("**G2 TRIGGERED: stop**" if stop else "not triggered") + ".", ""]
    stats = {}
    for v in run["variants"]:
        sec, st = variant_section(label, v, res[v], G)
        L += sec
        stats[v] = st
        if st:
            plot_confusion(st["cm"], f"[{label}] {v}: pooled LOSO confusion, seeds summed",
                           run_root / f"confusion_{v}.png")
            with (run_root / f"confusion_{v}.csv").open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["instructed \\ predicted"] + G)
                for g, row in zip(G, st["cm"]):
                    w.writerow([g] + row.tolist())
    paired_cfg = cfg.get("paired") or ({"against": "v2_base", "variants": ["v2_rel"]}
                                       if cfg.get("stage") == "dev" else {"against": "primary", "variants": []})
    base = paired_cfg["against"]
    for v in paired_cfg["variants"]:
        if v in res and res[v] and res.get(base):
            L += [f"## Paired per-class recall difference: {v} − {base} [{label}]", "",
                  "Same windows (checked); Δ in percentage points."] + [""] + paired(res[base], res[v], G) + [""]
    if res.get("sens_no_in_toeing") and res.get(base):
        L += [f"## In-toeing exclusion [{label}]", "",
              "sens_no_in_toeing drops the in_toeing rotated_foot trials from training and testing; "
              "its windows are a subset of the primary's, so compare its rotated_foot (out_toeing only) "
              "recall with the primary's out_toeing recall above.", ""]
    (run_root / "summary.md").write_text("\n".join(L) + "\n")
    return run_root / "summary.md"


