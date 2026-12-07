# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy<2.3", "scipy<1.17"]
# ///
"""Comparison tables for one LOSO run folder (ML-1).

  uv run tools/model/compare_runs.py ~/smartinsole-data/models/<KIND>-ml1-loso-<time>

Reads every configuration's folds.json and writes summary.md (and
comparison.csv) in the run folder:

  1. every configuration: mean +- SD over subjects of accuracy and
     macro-F1, the rules on the same windows, the app-like hybrid
  2. Model A (24 channels) vs the app's rules, per subject
  3. augmentation on vs off, per channel set
  4. channel sets: both vs pressure only vs IMU only
  5. walking filter vs all windows (only when the sensitivity check ran)

Paired comparisons use each subject's accuracy (or macro-F1) in the two
settings, averaged over seeds, with the Wilcoxon signed-rank test
(two-sided); with fewer than 6 subjects no p-value is given. The run's
KIND (SYNTHETIC / REHEARSAL / STUDY) heads every table.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

MIN_N_FOR_TEST = 6


def _load(run_root: Path) -> tuple[dict, dict]:
    run = json.loads((run_root / "run.json").read_text())
    configs = {}
    for d in sorted(p for p in run_root.iterdir() if (p / "folds.json").exists()):
        s = json.loads((d / "summary.json").read_text())
        configs[d.name] = {"summary": s, "folds": json.loads((d / "folds.json").read_text())}
    return run, configs


def per_subject(configs: dict, filt: str, chs: str, aug: bool, metric: str) -> dict:
    """{subject: metric averaged over seeds} for one setting."""
    vals = defaultdict(list)
    for c in configs.values():
        cfg = c["summary"]["config"]
        if (cfg["filter"], cfg["channels"], cfg["augment"]) == (filt, chs, aug):
            for f in c["folds"]:
                vals[f["subject"]].append(f[metric])
    return {k: float(np.mean(v)) for k, v in vals.items()}


def paired(a: dict, b: dict) -> tuple[int, float, float, str]:
    """(n, mean a - b, sd of the differences, Wilcoxon p or a note)."""
    keys = sorted(set(a) & set(b))
    d = np.array([a[k] - b[k] for k in keys])
    if len(d) == 0:
        return 0, float("nan"), float("nan"), "-"
    sd = float(np.std(d, ddof=1)) if len(d) > 1 else 0.0
    if len(d) < MIN_N_FOR_TEST:
        return len(d), float(np.mean(d)), sd, f"n = {len(d)}: too few for a test"
    if np.all(d == 0):
        return len(d), 0.0, sd, "all differences 0"
    from scipy.stats import wilcoxon
    return len(d), float(np.mean(d)), sd, f"p = {wilcoxon(d).pvalue:.4f}"


def pct(x: float) -> str:
    return "–" if x != x else f"{100 * x:.1f}"


def write_summary(run_root: Path) -> Path:
    run_root = Path(run_root)
    run, configs = _load(run_root)
    kind = run["kind"]
    L = [f"# Model A LOSO results [{kind}]", "", f"> **{run['banner']}**", "",
         f"Run `{run_root.name}`, git `{run['git'][:10]}`, {len(run['subjects'])} subjects "
         f"({', '.join(s['code'] for s in run['subjects'])}); baselines: "
         + ", ".join(sorted({s['baseline'] for s in run['subjects']}))
         + f"; trim {run['trim_s']} s at each end of every trial; window filters "
         f"{', '.join(run['filters'])}."
         + ("" if run.get("inner_validation", True) else
            f" **Only {len(run['subjects'])} subjects: no inner validation subject, so no early "
            "stopping; every fold trained for a fixed number of epochs.**"), "",
         "Accuracy and macro-F1 are per held-out subject, then mean ± SD over subjects "
         "(percent). *Rules* = the frozen app's rule-based classifier on the same windows "
         "(\"no result\" counts as wrong; it never says rotated_foot). *Rules cov.* = windows "
         "where the rules gave a class. *Hybrid* = what a post-study app build would show: "
         "Model A when its confidence is at least model.minConfidence, else the rules.", ""]

    # 1. Every configuration.
    L += [f"## 1. All configurations [{kind}]", "",
          "| filter | channels | aug | seed | windows | Model A acc | Model A F1 | rules acc | "
          "rules F1 | rules cov. | hybrid acc | best epochs | time (s) |",
          "|---" * 13 + "|"]
    rows_csv = []
    for name, c in configs.items():
        s = c["summary"]
        cfg, m, sd = s["config"], s["mean"], s["sd"]
        L.append(f"| {cfg['filter']} | {cfg['channels']} | {'on' if cfg['augment'] else 'off'} | "
                 f"{cfg['seed']} | {s['pooled']['windows']} | {pct(m['model_acc'])} ± {pct(sd['model_acc'])} | "
                 f"{pct(m['model_f1'])} ± {pct(sd['model_f1'])} | {pct(m['rules_acc'])} ± {pct(sd['rules_acc'])} | "
                 f"{pct(m['rules_f1'])} | {pct(m['rules_coverage'])} | {pct(m['hybrid_acc'])} | "
                 f"{min(s['best_epochs'])}–{max(s['best_epochs'])} | {s['seconds']:.0f} |")
        rows_csv.append({"kind": kind, "config": name, **{f"mean_{k}": v for k, v in m.items()},
                         **{f"sd_{k}": v for k, v in sd.items()}, "seconds": s["seconds"]})
    L.append("")

    filters = run["filters"]
    main_f = filters[0]
    have = {(c["summary"]["config"]["filter"], c["summary"]["config"]["channels"],
             c["summary"]["config"]["augment"]) for c in configs.values()}

    # 2. Model vs rules.
    L += [f"## 2. Model A (24 channels) vs the app's rules [{kind}]", ""]
    for aug in (True, False):
        if (main_f, "both", aug) not in have:
            continue
        ma = per_subject(configs, main_f, "both", aug, "model_acc")
        ra = per_subject(configs, main_f, "both", aug, "rules_acc")
        mf = per_subject(configs, main_f, "both", aug, "model_f1")
        rf = per_subject(configs, main_f, "both", aug, "rules_f1")
        L += [f"Filter `{main_f}`, augmentation {'on' if aug else 'off'}:", "",
              "| subject | Model A acc | rules acc | Model A F1 | rules F1 |", "|---|---|---|---|---|"]
        for k in sorted(ma):
            L.append(f"| {k} | {pct(ma[k])} | {pct(ra[k])} | {pct(mf[k])} | {pct(rf[k])} |")
        for metric, a, b in (("accuracy", ma, ra), ("macro-F1", mf, rf)):
            n, diff, sd, p = paired(a, b)
            L.append(f"\nModel A − rules, {metric}: {pct(diff)} ± {pct(sd)} points (n = {n}; {p})")
        L.append("")

    # 3. Augmentation.
    L += [f"## 3. Augmentation on vs off [{kind}]", "",
          "| filter | channels | acc on | acc off | on − off (acc) | test | F1 on − off | test |",
          "|---|---|---|---|---|---|---|---|"]
    for filt in filters:
        for chs in ("both", "pressure", "imu"):
            if (filt, chs, True) in have and (filt, chs, False) in have:
                on = per_subject(configs, filt, chs, True, "model_acc")
                off = per_subject(configs, filt, chs, False, "model_acc")
                n, d, sd, p = paired(on, off)
                n2, d2, sd2, p2 = paired(per_subject(configs, filt, chs, True, "model_f1"),
                                         per_subject(configs, filt, chs, False, "model_f1"))
                L.append(f"| {filt} | {chs} | {pct(np.mean(list(on.values())))} | "
                         f"{pct(np.mean(list(off.values())))} | {pct(d)} ± {pct(sd)} | {p} | "
                         f"{pct(d2)} ± {pct(sd2)} | {p2} |")
    L.append("")

    # 4. Channel sets.
    L += [f"## 4. Channel sets (ablation) [{kind}]", "",
          "Only the 24-channel model (`both`) is exported for the app.", "",
          "| filter | aug | both | pressure (12) | IMU (12) | both − pressure | test | both − IMU | test |",
          "|---|---|---|---|---|---|---|---|---|"]
    for filt in filters:
        for aug in (True, False):
            if not all((filt, c, aug) in have for c in ("both", "pressure", "imu")):
                continue
            b = per_subject(configs, filt, "both", aug, "model_acc")
            pr = per_subject(configs, filt, "pressure", aug, "model_acc")
            im = per_subject(configs, filt, "imu", aug, "model_acc")
            _, d1, s1, p1 = paired(b, pr)
            _, d2, s2, p2 = paired(b, im)
            L.append(f"| {filt} | {'on' if aug else 'off'} | {pct(np.mean(list(b.values())))} | "
                     f"{pct(np.mean(list(pr.values())))} | {pct(np.mean(list(im.values())))} | "
                     f"{pct(d1)} ± {pct(s1)} | {p1} | {pct(d2)} ± {pct(s2)} | {p2} |")
    L.append("")

    # 5. Sensitivity.
    if len(filters) > 1:
        L += [f"## 5. Sensitivity: walking filter vs all windows [{kind}]", "",
              "The two filters test different window sets (all ⊇ walking), so this compares "
              "how each setting would be reported, not the same windows.", "",
              "| channels | aug | walking acc | all acc | walking − all | test |", "|---|---|---|---|---|---|"]
        for chs in ("both", "pressure", "imu"):
            for aug in (True, False):
                if ("walking", chs, aug) in have and ("all", chs, aug) in have:
                    w = per_subject(configs, "walking", chs, aug, "model_acc")
                    al = per_subject(configs, "all", chs, aug, "model_acc")
                    _, d, sd, p = paired(w, al)
                    L.append(f"| {chs} | {'on' if aug else 'off'} | {pct(np.mean(list(w.values())))} | "
                             f"{pct(np.mean(list(al.values())))} | {pct(d)} ± {pct(sd)} | {p} |")
        L.append("")

    windows_md = run_root / "windows.md"
    if windows_md.exists():
        L += ["## Windows per class per subject", "",
              "\n".join(windows_md.read_text().splitlines()[4:]), ""]
    L += ["## Files", "",
          "Each configuration folder holds `folds.csv` / `folds.json` (per held-out subject), "
          "`history.json` (training curves), `confusion_model.*` and `confusion_rules.*` "
          "(pooled over the folds; CSV and PNG), `summary.json`.", "",
          f"> **{run['banner']}**", ""]
    out = run_root / "summary.md"
    out.write_text("\n".join(L))
    if rows_csv:
        with (run_root / "comparison.csv").open("w", newline="") as f:
            wr = csv.DictWriter(f, list(rows_csv[0]))
            wr.writeheader()
            wr.writerows(rows_csv)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    print(write_summary(Path(sys.argv[1]).expanduser()))
