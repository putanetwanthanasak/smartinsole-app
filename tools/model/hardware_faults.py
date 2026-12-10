#!/usr/bin/env python3
"""ML-2 step 9: the hardware fault list, built from the data.

Reads the RAW export (source of truth), the QC'd copy's flagged ranges, and
clean_v2's CHANGES.csv; writes one row per fault (channel, side, first and
last affected trial, symptom, evidence) plus per-subject evidence tables.
Subject codes come from the data only; no MAC addresses or serials are
read or written.

  python3 -I tools/model/hardware_faults.py --raw DIR --clean-v1 DIR --clean-v2 DIR \\
      --label "interim N=10" --out-md F.md --out-csv F.csv
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

IMU = ["accel_x_g", "accel_y_g", "accel_z_g", "gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]
GAIT_TRIALS = ("_01_", "_02_", "_03_", "_04_", "_05_")


def find_root(raw: Path) -> Path:
    dirs = [p for p in raw.iterdir() if p.is_dir()]
    return raw if any((p / "session.json").exists() for p in dirs) else find_root(dirs[0])


def tkey(name: str) -> str:
    """'CODE-006_05_toe_walking_a1' -> 'CODE-006 t05 toe_walking a1'."""
    code, trial, *rest = name.split("_")
    return f"{code} t{trial} {'_'.join(rest)}"


def p95(v: list[float]) -> float:
    v = sorted(v)
    return v[int(0.95 * (len(v) - 1))] if v else float("nan")


def scan(raw_root: Path) -> dict:
    """Per file and side: IMU all-zero rows, temperature readings, link
    (reconnects, missing packets, rows), FSR walking p95 and summed-load p5."""
    out = {}
    for sdir in sorted(p for p in raw_root.iterdir() if p.is_dir()):
        for f in sorted(sdir.glob("*_a*.csv")):
            st = {s: {"rows": 0, "imu_zero": 0, "temps": [], "conn": set(), "missing": 0, "fsr": collections.defaultdict(list),
                      "load": []} for s in "LR"}
            seen = {s: set() for s in "LR"}
            with f.open(newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    s = st[r["side"]]
                    s["rows"] += 1
                    if all(float(r[c]) == 0.0 for c in IMU):
                        s["imu_zero"] += 1
                    s["conn"].add(r["conn_session"])
                    s["missing"] += int(r["missing_before"])
                    if any(t in f.name for t in GAIT_TRIALS):
                        load = 0.0
                        for k in range(6):
                            v = float(r[f"fsr{k}_kpa"])
                            s["fsr"][k].append(v)
                            load += v
                        s["load"].append(load)
                    if r["temp_unix_ms"] and r["temp_unix_ms"] not in seen[r["side"]]:
                        seen[r["side"]].add(r["temp_unix_ms"])
                        for k in range(6):
                            if r[f"temp{k}_c"] != "":
                                s["temps"].append((k, float(r[f"temp{k}_c"]), r[f"temp{k}_q"]))
            side_json = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
            expected = round((side_json["endUnixMs"] - side_json["startUnixMs"]) / 20)
            for s in st.values():
                s["expected"] = expected
            out[f.stem] = st
    return out


def temp_class(v: float) -> str:
    if v == 0.0:
        return "zero"
    if v == 85.0:
        return "85"
    if v < 0:
        return "negative"
    return "in" if 15 <= v <= 45 else "other"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--clean-v1", type=Path, required=True)
    ap.add_argument("--clean-v2", type=Path, required=True)
    ap.add_argument("--baselines", type=Path, help="baseline_v2.json: adds the app-baseline row")
    ap.add_argument("--label", required=True)
    ap.add_argument("--out-md", type=Path, required=True)
    ap.add_argument("--out-csv", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out_md, a.out_csv = paths.outside_repo(a.out_md), paths.outside_repo(a.out_csv)
    data = scan(find_root(a.raw))
    names = sorted(data)
    subjects = sorted({n.split("_")[0] for n in names})
    faults = []

    def add(channel, side, affected: list[str], symptom, evidence):
        if affected:
            faults.append({"channel": channel, "side": side, "first": tkey(affected[0]), "last": tkey(affected[-1]),
                           "symptom": symptom, "evidence": evidence})

    # IMU
    for side in "LR":
        aff = [n for n in names if data[n][side]["imu_zero"]]
        tot = sum(data[n][side]["rows"] for n in names)
        z = sum(data[n][side]["imu_zero"] for n in names)
        full = [n for n in aff if data[n][side]["imu_zero"] == data[n][side]["rows"]]
        if side == "R":
            add("IMU (6 axes)", side, aff, "absent: all six axes read 0 on every row",
                f"{z}/{tot} rows all-zero; {len(full)}/{len(names)} files entirely zero")
        else:
            add("IMU (6 axes)", side, aff, "intermittent: all six axes read 0 on some rows",
                f"{z}/{tot} rows all-zero in {len(aff)} files ({len(full)} entirely)")
    # Temperature
    for side in "LR":
        per = {}
        for code in subjects:
            c = collections.Counter()
            q = collections.Counter()
            for n in names:
                if n.startswith(code):
                    for k, v, qq in data[n][side]["temps"]:
                        c[temp_class(v)] += 1
                        if temp_class(v) != "in":
                            q[qq] += 1
            per[code] = (c, q)
        bad = [n for n in names if any(temp_class(v) != "in" for _, v, _ in data[n][side]["temps"])]
        pct = {code: 100 * c["in"] / max(1, sum(c.values())) for code, (c, _) in per.items()}
        ok_codes = [code for code in subjects if pct[code] >= 80]
        bad_codes = [code for code in subjects if pct[code] < 80]
        zero_most = sum(per[c][0]["zero"] for c in bad_codes) >= 0.5 * sum(
            sum(per[c][0].values()) - per[c][0]["in"] for c in bad_codes) if bad_codes else False
        symptom = (f"valid (≥ 80 % of readings in 15–45 °C) only in {', '.join(ok_codes) or 'no session'}; "
                   f"invalid elsewhere ({', '.join(bad_codes) or 'none'}"
                   + ("; mostly 0.0" if zero_most else "") + "); every 0.0, 85.0 and negative reading carries "
                   "quality 'normal'")
        ev = "; ".join(f"{code} {100 * c['in'] / max(1, sum(c.values())):.0f}% in 15–45 °C (0.0×{c['zero']}, 85.0×{c['85']}, "
                       f"neg×{c['negative']}; out-of-range flagged {dict(q) or '–'})" for code, (c, q) in per.items())
        add("temperature (6 sites)", side, bad, symptom, ev)
    # Link
    for side in "LR":
        def short(n):
            return data[n][side]["rows"] < 0.98 * data[n][side]["expected"]
        aff = [n for n in names if len(data[n][side]["conn"]) > 1 or data[n][side]["missing"] or short(n)]
        ev = "; ".join(f"{tkey(n)}: {len(data[n][side]['conn']) - 1} reconnects, {data[n][side]['missing']} packets "
                       f"missing, {data[n][side]['rows']}/{data[n][side]['expected']} rows" for n in aff)
        add("BLE link", side, aff, "link lost, packets missing, or the trial's rows end short (< 98 % of its duration)",
            f"{len(aff)} files: " + ev)
    # FSR: clean_v2 masks and the QC flagged ranges
    with (a.clean_v2 / "CHANGES.csv").open(newline="") as f:
        ch = collections.defaultdict(list)
        for r in csv.DictReader(f):
            if r["action"] == "mask":
                ch[(r["side"], r["channel"])].append(r["file"].removesuffix(".csv"))
    for (side, chan), files in sorted(ch.items()):
        files = sorted(set(files))
        add(chan, side, files, "reads 0 kPa for whole trials (masked in clean_v2)", f"{len(files)} files masked")
    with (a.clean_v1 / "qc" / "flagged_ranges.csv").open(newline="") as f:
        fl = collections.defaultdict(lambda: {"files": set(), "obs": 0, "lo": float("inf"), "hi": float("-inf")})
        for r in csv.DictReader(f):
            col = r["columns_blanked"].split("|")[0]
            if not col.startswith("fsr"):
                continue
            k = (r["side"], col.removesuffix("_adc"), r["reason"])
            fl[k]["files"].add(r["file"].removesuffix(".csv"))
            fl[k]["obs"] += int(r["observations"])
            fl[k]["lo"] = min(fl[k]["lo"], float(r["original_value_min"]))
            fl[k]["hi"] = max(fl[k]["hi"], float(r["original_value_max"]))
    for (side, chan, reason), v in sorted(fl.items()):
        add(chan, side, sorted(v["files"]), f"QC: {reason}",
            f"{v['obs']} samples blanked in clean_v1, original {v['lo']:.0f}–{v['hi']:.0f} kPa")
    # FSR level per subject (walking trials, raw)
    level = {}
    for side in "LR":
        for k in range(6):
            level[(side, k)] = {code: p95([x for n in names if n.startswith(code) for x in data[n][side]["fsr"][k]])
                                for code in subjects}
    # Fading channels: the last session's walking p95 below 25 % of the first session's,
    # on a channel not masked in clean_v2 (a masked channel is already listed above).
    masked = {(sd, c) for (sd, c) in ch}
    for (side, k), v in level.items():
        first, last = v[subjects[0]], v[subjects[-1]]
        if (side, f"fsr{k}") in masked or not first > 0 or not last < 0.25 * first:
            continue
        start = next(c for c in subjects if v[c] < 0.5 * first)
        aff = [n for n in names if n.split("_")[0] >= start and any(t in n for t in GAIT_TRIALS)]
        add(f"fsr{k}", side, aff, "signal fades across sessions (not masked: the low values enter the model as data)",
            "walking p95 kPa: " + ", ".join(f"{c} {v[c]:.0f}" for c in subjects))
    if a.baselines:
        bl = json.loads(a.baselines.read_text())["subjects"]
        for side in "LR":
            refused = [(c, x["feet"][side]) for c, x in sorted(bl.items())
                       if x["feet"][side].get("source") == "fallback" and not x["feet"][side].get("imu_working", True)]
            if refused:
                add("app baseline (session_baseline)", side, [x["trial"] for c, x in sorted(bl.items())
                                                              if any(c == r[0] for r in refused)],
                    "the app refuses the baseline of a foot without an IMU (all-zero accel reads as 'moved'), so "
                    "app 1.0.0+10 has no baseline for this foot and the exported Model A cannot run in it with "
                    "these insoles (gait_estimator needs both feet's baselines; it falls back to the rules)",
                    f"{len(refused)}/{len(bl)} sessions refused: " + ", ".join(
                        f"{c} {f['app_reason']} after {f['app_rows']} rows" for c, f in refused))
    preload = {side: {code: sorted(x for n in names if n.startswith(code) for x in data[n][side]["load"])
                      for code in subjects} for side in "LR"}

    with a.out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, ["channel", "side", "first", "last", "symptom", "evidence"])
        w.writeheader()
        w.writerows(faults)
    L = [f"# Hardware fault list [{a.label}]", "",
         "Built by tools/model/hardware_faults.py from the RAW export, the QC flagged ranges and clean_v2's "
         "CHANGES.csv. Trials are '<subject> t<trial> <gait> a<attempt>'. No MAC addresses or serials.", "",
         "| channel | side | first affected | last affected | symptom | evidence |", "|---|---|---|---|---|---|"]
    for r in faults:
        L.append(f"| {r['channel']} | {r['side']} | {r['first']} | {r['last']} | {r['symptom']} | {r['evidence']} |")
    L += ["", "## FSR level per subject: p95 kPa over walking trials (raw)", "",
          "| side | channel | " + " | ".join(subjects) + " |", "|---|---|" + "---|" * len(subjects)]
    for (side, k), v in level.items():
        L.append(f"| {side} | fsr{k} | " + " | ".join(f"{v[c]:.0f}" for c in subjects) + " |")
    L += ["", "## Summed FSR load during walking (raw): p5 kPa and % of rows ≤ 10 kPa (the app's contactKpa)", "",
          "| side | " + " | ".join(subjects) + " |", "|---|" + "---|" * len(subjects)]
    for side in "LR":
        L.append(f"| {side} | " + " | ".join(
            f"{v[int(0.05 * (len(v) - 1))]:.0f} ({100 * sum(1 for x in v if x <= 10) / len(v):.0f} %)"
            for v in (preload[side][c] for c in subjects)) + " |")
    a.out_md.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
