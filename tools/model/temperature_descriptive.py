#!/usr/bin/env python3
"""ML-2 step 8: descriptive statistics of insole temperatures (no model).

Reads the QC'd copy (clean_v1: out-of-screen and jump-then-return readings
already blanked) for one side and the listed subjects. A temperature is
written once per reading (rows with temp_unix_ms), so each reading counts
once. Per site: n, mean, SD, median, IQR, min, max, per subject and trial,
per subject, and pooled.

  python3 -I tools/model/temperature_descriptive.py --clean-v1 DIR --side R \\
      --subjects CODE,CODE,... --label "interim N=10" --out-md T.md --out-csv T.csv
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

SITES = 6


def stats(v: list[float]) -> dict:
    if not v:
        return {"n": 0}
    q = statistics.quantiles(v, n=4) if len(v) > 1 else [v[0]] * 3
    return {"n": len(v), "mean": statistics.fmean(v), "sd": statistics.stdev(v) if len(v) > 1 else 0.0,
            "median": statistics.median(v), "q1": q[0], "q3": q[2], "min": min(v), "max": max(v)}


def readings(path: Path, side: str) -> dict[int, list[float]]:
    out = {k: [] for k in range(SITES)}
    seen = set()
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["side"] != side or r["temp_unix_ms"] == "" or r["temp_unix_ms"] in seen:
                continue
            seen.add(r["temp_unix_ms"])
            for k in range(SITES):
                if r[f"temp{k}_c"] != "":
                    out[k].append(float(r[f"temp{k}_c"]))
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clean-v1", type=Path, required=True)
    ap.add_argument("--side", choices=["L", "R"], required=True)
    ap.add_argument("--subjects", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out-md", type=Path, required=True)
    ap.add_argument("--out-csv", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out_md, a.out_csv = paths.outside_repo(a.out_md), paths.outside_repo(a.out_csv)
    codes = a.subjects.split(",")
    rows, pooled, per_subject = [], {k: [] for k in range(SITES)}, {}
    for code in codes:
        sess = sorted((a.clean_v1 / "clean").glob(f"{code}_*"))
        if len(sess) != 1:
            raise SystemExit(f"{code}: expected one session folder")
        per_subject[code] = {k: [] for k in range(SITES)}
        for f in sorted(sess[0].glob("*.csv")):
            r = readings(f, a.side)
            for k in range(SITES):
                per_subject[code][k] += r[k]
                pooled[k] += r[k]
                rows.append({"subject": code, "trial": f.stem, "site": k, **stats(r[k])})
        for k in range(SITES):
            rows.append({"subject": code, "trial": "ALL", "site": k, **stats(per_subject[code][k])})
    for k in range(SITES):
        rows.append({"subject": "ALL", "trial": "ALL", "site": k, **stats(pooled[k])})
    cols = ["subject", "trial", "site", "n", "mean", "sd", "median", "q1", "q3", "min", "max"]
    with a.out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: (f"{r[c]:.3f}" if isinstance(r.get(c), float) else r.get(c, "")) for c in cols})

    def cell(s):
        return "–" if s["n"] == 0 else f"{s['median']:.2f} [{s['q1']:.2f}–{s['q3']:.2f}] (n={s['n']})"
    L = [f"# Insole temperature, descriptive only [{a.label}]", "",
         f"Side {a.side}; subjects {', '.join(codes)}; readings that pass clean_v1 (15–45 °C screen, "
         "jump-then-return removed), each reading once. No model. °C: median [IQR] (n).", "",
         "## Per subject (all trials)", "", "| subject | " + " | ".join(f"site {k}" for k in range(SITES)) + " |",
         "|---|" + "---|" * SITES]
    for code in codes:
        L.append(f"| {code} | " + " | ".join(cell(stats(per_subject[code][k])) for k in range(SITES)) + " |")
    L += ["", "## Pooled over the subjects", "", "| site | n | mean ± SD | median [IQR] | min–max |", "|---|---|---|---|---|"]
    for k in range(SITES):
        s = stats(pooled[k])
        L.append(f"| {k} | {s['n']} | {s['mean']:.2f} ± {s['sd']:.2f} | {s['median']:.2f} [{s['q1']:.2f}–{s['q3']:.2f}] | "
                 f"{s['min']:.2f}–{s['max']:.2f} |" if s["n"] else f"| {k} | 0 | – | – | – |")
    L += ["", f"Per trial: {a.out_csv.name}."]
    a.out_md.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
