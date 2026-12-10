#!/usr/bin/env python3
"""ML-2 per-subject baseline: the app's function first, then the approved fallback.

The app's baseline function (preprocess.trial_baseline, a port of
baseline_window.dart) is all-or-nothing: it refuses a foot at the first row
that fails a rule. On the study insoles it refuses every subject: a right
insole without an IMU reads accel 0,0,0 (|a| = 0, 1 g from rest), so the
walking gate calls it "moved"; and a few low-load rows in normal quiet
standing make the left foot "notLoaded". The fallback (user decision
2026-12-10) is applied per foot when the app refuses it:

  rows of trial 00 in clean_v2 (after masking), removed in this order:
    invalid      valid != 1
    calibrating  calibrating != 0
    imu_missing  a foot with a working IMU, this row's IMU blank
    moved        a foot with a working IMU, the app's walking gate on
                 (skipped for a foot whose IMU is all-zero/blank in trial 00)
    notLoaded    summed kPa over the row's valid (non-blank) FSR channels
                 <= steps.contactKpa
  baseline = per-channel median of the kept rows' non-blank values.
  A channel blank in every trial-00 row gets no baseline and stays masked.

G1 stop conditions (printed as STOP lines, exit code 2):
  - a foot keeps fewer than --min-rows (500) rows;
  - an FSR channel's baseline is > 3x or < 1/3 of the median of that
    channel over the other subjects, when both are above 5 kPa.

  python3 -I tools/model/baseline_v2.py --clean-v2 <dir> --raw <dir> \\
      --out-md g1_baseline.md --out-json baseline_v2.json
  python3 -I tools/model/baseline_v2.py --selftest
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402
import preprocess  # noqa: E402

lc = preprocess._load_capture()

SIDES = ("L", "R")
FSR_COLS = [f"fsr{k}_kpa" for k in range(6)]
ACCEL = ["accel_x_g", "accel_y_g", "accel_z_g"]
FILTERS = ("invalid", "calibrating", "imu_missing", "moved", "notLoaded")
MIN_ROWS = 500
RATIO = 3.0
RATIO_FLOOR_KPA = 5.0


def imu_working(rows: list[dict]) -> bool:
    return any(r[a] is not None and r[a] != 0 for r in rows for a in ACCEL)


def fallback_foot(rows: list[dict], cols: list[str], thresholds: dict) -> dict:
    """The fallback baseline of one foot's trial-00 rows (load_capture dicts)."""
    working = imu_working(rows)
    gate = preprocess.WalkingGate(thresholds["windowMs"], thresholds["accelG"])
    removed = dict.fromkeys(FILTERS, 0)
    kept: list[dict] = []
    for r in rows:
        moving = None
        if working and r["accel_x_g"] is not None:
            moving = gate.add(r["unix_ms"], [r[a] for a in ACCEL])
        if r["valid"] != 1:
            removed["invalid"] += 1
        elif r["calibrating"]:
            removed["calibrating"] += 1
        elif working and moving is None:
            removed["imu_missing"] += 1
        elif working and moving:
            removed["moved"] += 1
        elif sum(r[c] for c in FSR_COLS if r[c] is not None) <= thresholds["contactKpa"]:
            removed["notLoaded"] += 1
        else:
            kept.append(r)
    baseline, n, why = {}, {}, {}
    for c in cols:
        vals = [r[c] for r in kept if r[c] is not None]
        n[c] = len(vals)
        if vals:
            baseline[c] = preprocess.median(vals)
        else:
            baseline[c] = None
            if all(r[c] is None for r in rows):
                k = c[3] if c.startswith("fsr") else None
                masked = k is not None and all(r.get(f"fsr{k}_masked") == 1 for r in rows)
                why[c] = "masked in all of trial 00" if masked else "blank in all of trial 00"
            else:
                why[c] = "no value in the kept rows"
    return {"imu_working": working, "rows_total": len(rows), "rows_kept": len(kept),
            "removed": removed, "baseline": baseline, "n": n, "why_none": why}


def calibration_trial(session_dir: Path):
    cal = sorted(p for p in session_dir.glob("*_00_calibration_a*.csv"))
    if not cal:
        raise SystemExit(f"{session_dir.name}: no calibration trial")
    return cal[-1]


def subject_baselines(clean_v2: Path, raw: Path) -> dict:
    model_input = preprocess.load_json(preprocess.MODEL_INPUT)
    spec, thresholds = preprocess.load_spec(), preprocess.load_thresholds()
    raw_root = raw if any((p / "session.json").exists() for p in raw.iterdir() if p.is_dir()) \
        else next(p for p in raw.iterdir() if p.is_dir())
    out = {}
    for sdir in sorted(p for p in clean_v2.iterdir() if p.is_dir()):
        code = sdir.name.split("_")[0]
        cal = calibration_trial(sdir)
        raw_trial = lc.load_trial(raw_root / sdir.name / cal.name)
        app = preprocess.trial_baseline(raw_trial, model_input, spec, thresholds)
        trial = lc.load_trial(cal)
        feet, failed = {}, []
        for side in SIDES:
            cols = preprocess.foot_columns(model_input, side)
            vals, reason, count = app[side]
            if reason is None:
                feet[side] = {"source": "app", "app_reason": None, "app_rows": count,
                              "baseline": dict(zip(cols, vals)), "rows_total": len(trial.rows[side]),
                              "rows_kept": count, "removed": {}, "n": {}, "why_none": {},
                              "imu_working": imu_working(trial.rows[side])}
            else:
                failed.append(f"{side} {reason}")
                feet[side] = {"source": "fallback", "app_reason": reason, "app_rows": count,
                              **fallback_foot(trial.rows[side], cols, thresholds)}
        label = "baseline: app" if not failed else f"baseline: fallback ({', '.join(failed)})"
        out[code] = {"session": sdir.name, "trial": cal.stem, "label": label, "feet": feet}
    return out


def checks(subjects: dict, min_rows: int = MIN_ROWS) -> list[str]:
    stops = []
    for code, s in subjects.items():
        for side, f in s["feet"].items():
            if f["rows_kept"] < min_rows:
                stops.append(f"{code} {side}: {f['rows_kept']} rows kept < {min_rows}")
    for side in SIDES:
        for c in FSR_COLS:
            for code, s in subjects.items():
                v = s["feet"][side]["baseline"].get(c)
                others = [o["feet"][side]["baseline"].get(c) for k, o in subjects.items() if k != code]
                others = [x for x in others if x is not None]
                if v is None or not others:
                    continue
                med = statistics.median(others)
                if v > RATIO_FLOOR_KPA and med > RATIO_FLOOR_KPA and (v > RATIO * med or v < med / RATIO):
                    stops.append(f"{code} {side} {c}: baseline {v:.1f} kPa vs others' median {med:.1f} "
                                 f"(x{v / med:.2f})")
    return stops


def report(subjects: dict, stops: list[str]) -> str:
    fmt = (lambda v: "–" if v is None else f"{v:.1f}")
    L = ["# G1 — per-subject baseline (interim N=10)", "",
         "Fallback rule (user 2026-12-10): trial-00 rows of clean_v2 after masking, removed in order "
         "invalid → calibrating → imu_missing → moved (only a foot with a working IMU) → notLoaded "
         "(summed kPa over valid FSR channels ≤ contactKpa); baseline = per-channel median of the kept rows.", ""]
    L += ["## Stop conditions", ""] + ([f"- **STOP** {s}" for s in stops] or ["- none triggered"]) + [""]
    L += ["## Rows per foot", "",
          "| subject | label | foot | app refused | IMU | rows kept / total | invalid | calibrating | imu_missing | moved | notLoaded |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for code, s in subjects.items():
        for side, f in s["feet"].items():
            r = f["removed"]
            L.append(f"| {code} | {s['label']} | {side} | {f['app_reason'] or '–'} (after {f['app_rows']} rows) | "
                     f"{'working' if f['imu_working'] else 'absent (gate skipped)'} | {f['rows_kept']} / {f['rows_total']} | "
                     + " | ".join(str(r.get(k, 0)) for k in FILTERS) + " |")
    L += ["", "## FSR baselines (kPa); – = no baseline (channel stays masked)", "",
          "| subject | foot | " + " | ".join(FSR_COLS) + " | no-baseline reasons |",
          "|---|---|" + "---|" * len(FSR_COLS) + "---|"]
    for code, s in subjects.items():
        for side, f in s["feet"].items():
            why = "; ".join(f"{c}: {w}" for c, w in f["why_none"].items() if c.startswith("fsr"))
            L.append(f"| {code} | {side} | " + " | ".join(fmt(f["baseline"].get(c)) for c in FSR_COLS)
                     + f" | {why or '–'} |")
    L += ["", "## IMU baselines (left foot; the right IMU is absent)", "",
          "| subject | " + " | ".join(c for c in preprocess.foot_columns(
              preprocess.load_json(preprocess.MODEL_INPUT), "L") if not c.startswith("fsr")) + " |",
          "|---|" + "---|" * 6]
    for code, s in subjects.items():
        f = s["feet"]["L"]
        L.append(f"| {code} | " + " | ".join(
            "–" if v is None else f"{v:.4f}" for c, v in f["baseline"].items() if not c.startswith("fsr")) + " |")
    return "\n".join(L) + "\n"


def selftest() -> bool:
    ok = True

    def expect(cond, what):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS" if cond else "FAIL"), what)

    th = {"windowMs": 800, "accelG": 0.15, "contactKpa": 10}
    cols = FSR_COLS + ACCEL + ["gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]

    def row(t, load=20.0, acc=(0.0, 0.0, 1.0), valid=1, cal=0, fsr2=None, masked2=0):
        r = {"unix_ms": 1000.0 + 20 * t, "valid": valid, "calibrating": cal,
             **{c: load / 5 for c in FSR_COLS}, "fsr2_kpa": fsr2, "fsr2_masked": masked2,
             "accel_x_g": acc[0], "accel_y_g": acc[1], "accel_z_g": acc[2],
             "gyro_x_dps": 0.0, "gyro_y_dps": 0.0, "gyro_z_dps": 0.0}
        if acc[0] is None:
            r.update({c: None for c in ("gyro_x_dps", "gyro_y_dps", "gyro_z_dps")})
        return r

    rows = [row(0, valid=0), row(1, cal=1), row(2, load=5.0)] + [row(t) for t in range(3, 13)]
    f = fallback_foot(rows, cols, th)
    expect(f["removed"]["invalid"] == 1 and f["removed"]["calibrating"] == 1 and f["removed"]["notLoaded"] == 1,
           "invalid, calibrating, notLoaded each removed")
    expect(f["rows_kept"] == 10 and f["baseline"]["fsr0_kpa"] == 4.0, "median of the kept rows")
    expect(f["baseline"]["fsr2_kpa"] is None and "blank" in f["why_none"]["fsr2_kpa"], "blank channel: no baseline")
    rows = [row(t, fsr2=None, masked2=1, acc=(None, None, None)) for t in range(20)]
    f = fallback_foot(rows, cols, th)
    expect(not f["imu_working"] and f["rows_kept"] == 20 and f["removed"]["moved"] == 0,
           "IMU absent: gate skipped, nothing 'moved'")
    expect(f["why_none"]["fsr2_kpa"] == "masked in all of trial 00", "masked channel stays masked")
    rows = [row(t) for t in range(50)] + [row(t, acc=(0.0, 0.0, 2.0)) for t in range(50, 60)]
    f = fallback_foot(rows, cols, th)
    # The gate averages |‖a‖ − 1 g| over 800 ms (40 rows): 6 rows of 1 g reach 0.15.
    expect(f["imu_working"] and f["removed"]["moved"] == 5 and f["rows_kept"] == 55,
           "working IMU: gate removes moving rows once the 800 ms mean reaches 0.15 g")
    rows = [row(t) for t in range(10)] + [row(10, acc=(None, None, None))]
    f = fallback_foot(rows, cols, th)
    expect(f["removed"]["imu_missing"] == 1, "working IMU: a blank IMU row is removed")
    rows = [row(t, load=12.0) for t in range(5)]
    rows[0]["fsr0_kpa"] = None
    rows[0]["fsr1_kpa"] = 1.0
    f = fallback_foot(rows, cols, th)
    expect(f["removed"]["notLoaded"] == 1, "load sums only the valid channels")

    def subj(v):
        return {"feet": {s: {"rows_kept": 1000, "baseline": {c: v for c in FSR_COLS}} for s in SIDES}}
    subs = {"A": subj(10.0), "B": subj(12.0), "C": subj(40.0), "D": subj(3.0)}
    st = checks(subs)
    expect(any(s.startswith("C L fsr0") for s in st) and not any(s.startswith("D ") for s in st),
           "ratio check: 40 vs 11 flagged, 3 kPa (below 5) not")
    subs["A"]["feet"]["L"]["rows_kept"] = 499
    expect(any("499 rows kept" in s for s in checks(subs)), "fewer than 500 rows stops")
    return ok


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clean-v2", type=Path)
    ap.add_argument("--raw", type=Path)
    ap.add_argument("--out-md", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--min-rows", type=int, default=MIN_ROWS)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if not (a.clean_v2 and a.raw):
        ap.error("--clean-v2 and --raw are required")
    # Outputs hold subject codes: never in the repo; the baseline JSON is never overwritten
    # (a frozen run reads it by path).
    out_md = paths.outside_repo(a.out_md) if a.out_md else None
    out_json = paths.new_file(a.out_json, 'baseline JSON') if a.out_json else None
    subjects = subject_baselines(a.clean_v2, a.raw)
    stops = checks(subjects, a.min_rows)
    text = report(subjects, stops)
    if out_md:
        out_md.write_text(text, encoding="utf-8")
    if out_json:
        out_json.write_text(json.dumps({"stops": stops, "subjects": subjects}, indent=2) + "\n", encoding="utf-8")
    print(text)
    return 2 if stops else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
