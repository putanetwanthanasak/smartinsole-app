#!/usr/bin/env python3
"""Final-N step 1: build a clean_v1 QC copy of a RAW capture export, with the
FIXED rules of the clean_v1 that SI-001..010 came with (Data_Cleaned.zip,
its README "เกณฑ์ที่ใช้สำหรับชุดนี้"). No threshold is derived from the data.

The interim clean_v1 was made outside this repo. This script reimplements its
rules so that participants after the first ten get the same QC; it is accepted
only if, on the ten development participants' RAW export, it reproduces the
interim clean_v1 file for file (`compare`). Verified 2026-12-11: on the RAW
Data.zip of SI-001..010 all 150 files (68 trial CSVs, index.csv, the four
qc/ tables, 77 sidecars) are byte-identical to the interim clean_v1.

Rules (a blank is an empty CSV cell; ADC and kPa of a pressure sample are
blanked together):
  P1 adc_at_or_near_observed_ceiling: L any FSR ADC >= 3900; R fsr5 ADC >= 3895.
  P2 extreme_kpa_with_saturation_flag: L fsr0/1/3 kPa >= 1000 with saturated=1.
  P3 extreme_kpa_near_confirmed_fault_in_same_channel: kPa >= 1000 within 17
     samples of a P1/P2 sample of the same channel, in the same continuous
     segment.
  P4 isolated_pressure_excursion_with_saturation_flag: a run of 1-2 samples,
     at least one with saturated=1, each >= 250 kPa above and >= 4x the
     highest of the two samples on each side, in one continuous segment.
     A sample blanked by P1-P3 is never a neighbour (it disqualifies the
     run); inside a run a P1 (ceiling) sample counts at its raw value, a
     P2/P3 sample disqualifies.
  T1 temperature_outside_study_screen_15_to_45_c; T3 temperature_non_normal_quality
     (a value with a quality other than 'normal'; no case in SI-001..010).
  T2 temperature_jump_then_return: >= 5 C from both adjacent readings of the
     file (same connection), both of them inside 15-45 C and within
     TEMP_RETURN_C of each other. TEMP_RETURN_C is the one value the README
     does not state; see its comment. Temperature is not a model input.
  I1 all_six_imu_axes_zero; I2 imu_axis_at_measurement_rail (int16 extremes:
     accel -8.0 / 7.999756 g, gyro -999.0244 / 998.9939 dps).

A continuous segment: consecutive rows of one side with the same conn_session
and missing_before = 0. A flagged range is a run of such rows with the same
columns and reason, also ended by a step > 30 ms between adjacent samples.
review_retained.csv lists every channel whose ADC is 0 for the whole
recording of a side. README.md is not produced.

  python3 -I tools/model/make_clean_v1.py build --raw <raw> --out <clean_v1>
  python3 -I tools/model/make_clean_v1.py compare <built> <reference>
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

FSR = 6
IMU = ["accel_x_g", "accel_y_g", "accel_z_g", "gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]
# Fixed thresholds from the interim clean_v1 README. Never derived from data.
CEIL_L_ADC = 3900
CEIL_R_HEEL_ADC = 3895
EXTREME_KPA = 1000.0
EXTREME_CHANNELS_L = (0, 1, 3)
NEAR_SAMPLES = 17
EXC_MIN_RISE_KPA = 250.0
EXC_MIN_RATIO = 4.0
EXC_NEIGHBOURS = 2
TEMP_MIN_C, TEMP_MAX_C = 15.0, 45.0
TEMP_JUMP_C = 5.0
# Not stated in the README ("back near the earlier level"). Any value in
# (1.81, 4.81) reproduces the interim clean_v1; 2.5 chosen before Data2 was
# cleaned. Temperature is not a model input.
TEMP_RETURN_C = 2.5
RAILS = {"accel": (-8.0, 7.999756), "gyro": (-999.0244, 998.9939)}

R_CEIL = "adc_at_or_near_observed_ceiling"
R_SAT = "extreme_kpa_with_saturation_flag"
R_NEAR = "extreme_kpa_near_confirmed_fault_in_same_channel"
R_EXC = "isolated_pressure_excursion_with_saturation_flag"
R_TOUT = "temperature_outside_study_screen_15_to_45_c"
R_TJUMP = "temperature_jump_then_return"
R_TQ = "temperature_non_normal_quality"
R_IMU0 = "all_six_imu_axes_zero"
R_RAIL = "imu_axis_at_measurement_rail"


def find_root(raw: Path) -> Path:
    dirs = [p for p in raw.iterdir() if p.is_dir()]
    if any((p / "session.json").exists() for p in dirs):
        return raw
    if len(dirs) != 1:
        raise SystemExit(f"no session folders under {raw}")
    return find_root(dirs[0])


def segments(rows: list[dict], idx: list[int]) -> list[list[int]]:
    """Split one side's row indices into continuous segments."""
    out, cur = [], []
    for i in idx:
        r = rows[i]
        if cur and (r["conn_session"] != rows[cur[-1]]["conn_session"] or r["missing_before"] != "0"):
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    return out


def fnum(s: str) -> float | None:
    return None if s == "" else float(s)


def qc_trial(rows: list[dict]) -> dict:
    """{(row, column_group, reason): None} in detection order; column_group is a
    tuple of CSV columns blanked together."""
    flags: dict[tuple[int, tuple[str, ...]], str] = {}

    def flag(i: int, cols: tuple[str, ...], reason: str) -> None:
        flags.setdefault((i, cols), reason)

    for side in "LR":
        idx = [i for i, r in enumerate(rows) if r["side"] == side]
        segs = segments(rows, idx)
        for k in range(FSR):
            cols = (f"fsr{k}_adc", f"fsr{k}_kpa")
            confirmed = set()
            for i in idx:
                r = rows[i]
                adc, kpa = fnum(r[cols[0]]), fnum(r[cols[1]])
                if adc is None:
                    continue
                if (side == "L" and adc >= CEIL_L_ADC) or (side == "R" and k == 5 and adc >= CEIL_R_HEEL_ADC):
                    flag(i, cols, R_CEIL)
                    confirmed.add(i)
                elif side == "L" and k in EXTREME_CHANNELS_L and kpa >= EXTREME_KPA and r["saturated"] == "1":
                    flag(i, cols, R_SAT)
                    confirmed.add(i)
            for seg in segs:
                pos = {i: n for n, i in enumerate(seg)}
                conf_pos = sorted(pos[i] for i in seg if i in confirmed)
                if conf_pos:
                    for n, i in enumerate(seg):
                        if i in confirmed:
                            continue
                        kpa = fnum(rows[i][cols[1]])
                        if kpa is not None and kpa >= EXTREME_KPA and any(abs(n - c) <= NEAR_SAMPLES for c in conf_pos):
                            flag(i, cols, R_NEAR)
                # A sample blanked by P1-P3 is never a neighbour. Inside a run, a
                # P1 (ceiling) sample counts at its raw value; P2/P3 samples do not.
                vals = [None if (i, cols) in flags else fnum(rows[i][cols[1]]) for i in seg]
                runv = [fnum(rows[i][cols[1]]) if flags.get((i, cols)) == R_CEIL else vals[n]
                        for n, i in enumerate(seg)]
                for n in range(EXC_NEIGHBOURS, len(seg) - EXC_NEIGHBOURS):
                    for w in (1, 2):
                        if n + w + EXC_NEIGHBOURS > len(seg):
                            continue
                        run = range(n, n + w)
                        if not any(rows[seg[m]]["saturated"] == "1" for m in run):
                            continue
                        nb = vals[n - EXC_NEIGHBOURS:n] + vals[n + w:n + w + EXC_NEIGHBOURS]
                        rv = [runv[m] for m in run]
                        if None in nb or None in rv:
                            continue
                        hi = max(nb)
                        if all(v >= hi + EXC_MIN_RISE_KPA and v >= EXC_MIN_RATIO * max(hi, 1e-9) for v in rv):
                            for m in run:
                                flag(seg[m], cols, R_EXC)
        # temperatures: one reading per row that carries temp_unix_ms
        treads = [i for i in idx if rows[i]["temp_unix_ms"] != ""]
        for k in range(FSR):
            c, q = f"temp{k}_c", f"temp{k}_q"
            for i in treads:
                v = fnum(rows[i][c])
                if v is None:
                    continue
                if v < TEMP_MIN_C or v > TEMP_MAX_C:
                    flag(i, (c,), R_TOUT)
                elif rows[i][q] != "normal":
                    flag(i, (c,), R_TQ)
            # Jump then return: compared with the adjacent readings of this file as
            # recorded (an empty or out-of-screen neighbour means no level to return to).
            for n in range(1, len(treads) - 1):
                ip, i, inx = treads[n - 1], treads[n], treads[n + 1]
                vp, v, vn = (fnum(rows[j][c]) for j in (ip, i, inx))
                if None in (vp, v, vn) or (i, (c,)) in flags:
                    continue
                if not all(TEMP_MIN_C <= x <= TEMP_MAX_C for x in (vp, vn)):
                    continue
                if rows[ip]["conn_session"] == rows[i]["conn_session"] == rows[inx]["conn_session"] \
                        and abs(v - vp) >= TEMP_JUMP_C and abs(v - vn) >= TEMP_JUMP_C \
                        and abs(vp - vn) < TEMP_RETURN_C:
                    flag(i, (c,), R_TJUMP)
        for i in idx:
            r = rows[i]
            v = [fnum(r[c]) for c in IMU]
            if None in v:
                continue
            if all(x == 0.0 for x in v):
                flag(i, tuple(IMU), R_IMU0)
                continue
            for c, x in zip(IMU, v):
                lo, hi = RAILS["accel" if c.startswith("accel") else "gyro"]
                if x == lo or x == hi:
                    flag(i, (c,), R_RAIL)
    return flags


INDEX_COLUMNS = ["file", "subject", "session", "trial", "gait_label", "attempt", "end_reason",
                 "valid_as_recorded", "completed_walk", "rotation", "pain_side", "duration_s", "rows",
                 "rows_l", "rows_r", "gaps_as_recorded", "fsr_values_blanked_l", "fsr_values_blanked_r",
                 "all_zero_imu_rows_blanked_l", "all_zero_imu_rows_blanked_r", "imu_clipped_axes_blanked",
                 "temperature_values_blanked", "total_cells_blanked"]
RANGE_COLUMNS = ["session", "file", "side", "connection", "first_unix_ms", "last_unix_ms", "first_trial_s",
                 "last_trial_s", "columns_blanked", "reason", "observations", "cells_blanked",
                 "original_value_min", "original_value_max"]
RANGE_MAX_STEP_MS = 30.0  # a longer step between adjacent samples (nominal 20 ms) ends a range
REASON_ORDER = [R_CEIL, R_SAT, R_EXC, R_NEAR, R_TOUT, R_TJUMP, R_TQ, R_IMU0, R_RAIL]


def group_order(cols: tuple[str, ...]) -> tuple:
    """fsr0..5, then IMU (all six, then single axes), then temp0..5."""
    c = cols[0]
    if c.startswith("fsr"):
        return (0, int(c[3]))
    if c.startswith("temp"):
        return (2, int(c[4]))
    return (1, 0 if len(cols) > 1 else 1 + IMU.index(c))


def ranges_of(rows: list[dict], flags: dict, session: str, fname: str, start_ms: float) -> list[dict]:
    """Flagged ranges: runs of adjacent rows of one side (same connection, no
    missing packet before) with the same columns and reason."""
    out = []
    for side in "LR":
        idx = [i for i, r in enumerate(rows) if r["side"] == side]
        pos = {i: n for n, i in enumerate(idx)}
        groups: dict[tuple, list[int]] = {}
        for (i, cols), reason in flags.items():
            if rows[i]["side"] == side:
                groups.setdefault((cols, reason), []).append(i)
        for (cols, reason) in sorted(groups, key=lambda g: (group_order(g[0]), REASON_ORDER.index(g[1]))):
            hits = sorted(groups[(cols, reason)], key=pos.get)
            runs, cur = [], []
            for i in hits:
                prev = cur[-1] if cur else None
                if cur and not (pos[i] == pos[prev] + 1 and rows[i]["conn_session"] == rows[prev]["conn_session"]
                                and rows[i]["missing_before"] == "0"
                                and float(rows[i]["unix_ms"]) - float(rows[prev]["unix_ms"]) <= RANGE_MAX_STEP_MS):
                    runs.append(cur)
                    cur = []
                cur.append(i)
            if cur:
                runs.append(cur)
            vcol = cols[1] if cols[0].endswith("_adc") else cols[0]
            for run in runs:
                vals = [float(rows[i][vcol]) for i in run]
                t0, t1 = float(rows[run[0]]["unix_ms"]), float(rows[run[-1]]["unix_ms"])
                out.append({"session": session, "file": fname, "side": side,
                            "connection": rows[run[0]]["conn_session"],
                            "first_unix_ms": f"{t0:.3f}", "last_unix_ms": f"{t1:.3f}",
                            "first_trial_s": f"{(t0 - start_ms) / 1000:.3f}",
                            "last_trial_s": f"{(t1 - start_ms) / 1000:.3f}",
                            "columns_blanked": "|".join(cols), "reason": reason, "observations": len(run),
                            "cells_blanked": len(run) * len(cols),
                            "original_value_min": repr(min(vals)), "original_value_max": repr(max(vals))})
    return out


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build(raw: Path, out: Path) -> int:
    root = find_root(raw)
    out = paths.outside_repo(out, "clean_v1")
    if out.exists():
        raise SystemExit(f"output exists (never overwritten): {out}")
    (out / "clean").mkdir(parents=True)
    (out / "qc").mkdir()
    index, ranges, retained = [], [], []
    for sdir in sorted(p for p in root.iterdir() if (p / "session.json").exists()):
        od = out / "clean" / sdir.name
        od.mkdir()
        md = out / "source_metadata" / sdir.name
        md.mkdir(parents=True)
        shutil.copyfile(sdir / "session.json", md / "session.json")
        for f in sorted(sdir.glob("*_a*.csv")):
            shutil.copyfile(f.with_suffix(".json"), md / f.with_suffix(".json").name)
            meta = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
            with f.open(newline="", encoding="utf-8") as fh:
                rd = csv.reader(fh)
                header = next(rd)
                raw_rows = list(rd)
            rows = [dict(zip(header, r)) for r in raw_rows]
            flags = qc_trial(rows)
            ranges += ranges_of(rows, flags, sdir.name, f.name, float(meta["startUnixMs"]))
            for side in "LR":
                n_side = sum(r["side"] == side for r in rows)
                for k in range(FSR):
                    if n_side and all(r[f"fsr{k}_adc"] != "" and float(r[f"fsr{k}_adc"]) == 0
                                      for r in rows if r["side"] == side):
                        retained.append({"session": sdir.name, "file": f.name, "side": side, "channel": f"fsr{k}",
                                         "reason": "zero_adc_full_recording", "observations": n_side,
                                         "max_kpa_or_zero": "0.0"})
            col = {c: j for j, c in enumerate(header)}
            cnt = dict.fromkeys(["fsr_L", "fsr_R", "imu0_L", "imu0_R", "rail", "temp", "cells"], 0)
            for (i, cols), reason in flags.items():
                for c in cols:
                    raw_rows[i][col[c]] = ""
                cnt["cells"] += len(cols)
                side = rows[i]["side"]
                if cols[0].startswith("fsr"):
                    cnt[f"fsr_{side}"] += 1
                elif cols[0].startswith("temp"):
                    cnt["temp"] += 1
                elif reason == R_IMU0:
                    cnt[f"imu0_{side}"] += 1
                else:
                    cnt["rail"] += 1
            with (od / f.name).open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(header)
                w.writerows(raw_rows)
            gait = meta["label"] != "calibration"
            index.append({
                "file": f"clean/{sdir.name}/{f.name}", "subject": meta["subject"], "session": sdir.name,
                "trial": meta["trial"], "gait_label": meta["label"], "attempt": meta["attempt"],
                "end_reason": meta["endReason"], "valid_as_recorded": int(bool(meta["valid"])),
                "completed_walk": int(gait and meta["endReason"] == "completed" and bool(meta["valid"])),
                "rotation": meta.get("rotation") or "", "pain_side": meta.get("painSide") or "",
                "duration_s": repr(float(meta["durationS"])), "rows": len(rows),
                "rows_l": sum(r["side"] == "L" for r in rows), "rows_r": sum(r["side"] == "R" for r in rows),
                "gaps_as_recorded": len(meta.get("gaps") or []),
                "fsr_values_blanked_l": cnt["fsr_L"], "fsr_values_blanked_r": cnt["fsr_R"],
                "all_zero_imu_rows_blanked_l": cnt["imu0_L"], "all_zero_imu_rows_blanked_r": cnt["imu0_R"],
                "imu_clipped_axes_blanked": cnt["rail"], "temperature_values_blanked": cnt["temp"],
                "total_cells_blanked": cnt["cells"]})
    write_csv(out / "index.csv", INDEX_COLUMNS, index)
    write_csv(out / "qc" / "flagged_ranges.csv", RANGE_COLUMNS, ranges)
    write_csv(out / "qc" / "review_retained.csv",
              ["session", "file", "side", "channel", "reason", "observations", "max_kpa_or_zero"], retained)
    summary: dict[tuple, list[int]] = {}
    for r in ranges:
        s = summary.setdefault((r["reason"], r["side"], r["columns_blanked"]), [0, 0])
        s[0] += r["observations"]
        s[1] += r["cells_blanked"]
    write_csv(out / "qc" / "summary_by_reason.csv", ["reason", "side", "columns_blanked", "observations", "cells_blanked"],
              [{"reason": k[0], "side": k[1], "columns_blanked": k[2], "observations": v[0], "cells_blanked": v[1]}
               for k, v in sorted(summary.items())])
    print(f"{len(index)} trial files -> {out}")
    return 0


def compare(built: Path, ref: Path) -> int:
    """Cell-by-cell comparison of clean/ trees; prints per-file mismatch counts."""
    bad = 0
    files = sorted(p.relative_to(ref / "clean") for p in (ref / "clean").glob("*/*.csv"))
    mine = sorted(p.relative_to(built / "clean") for p in (built / "clean").glob("*/*.csv"))
    if files != mine:
        print("file lists differ:", sorted(set(files) ^ set(mine)))
        bad += 1
    for rel in files:
        a, b = built / "clean" / rel, ref / "clean" / rel
        if not a.exists():
            continue
        if a.read_bytes() == b.read_bytes():
            continue
        with a.open(newline="") as fa, b.open(newline="") as fb:
            ra, rb = list(csv.reader(fa)), list(csv.reader(fb))
        hdr = rb[0]
        diffs = {}
        for x, y in zip(ra, rb):
            for c, u, v in zip(hdr, x, y):
                if u != v:
                    key = (c, "extra_blank" if u == "" else "missing_blank" if v == "" else "changed")
                    diffs[key] = diffs.get(key, 0) + 1
        if len(ra) != len(rb):
            diffs[("rows", f"{len(ra)} vs {len(rb)}")] = 1
        if not diffs:
            diffs[("bytes", "format")] = 1
        print(rel, dict(sorted(diffs.items())))
        bad += 1
    print(f"{len(files) - bad}/{len(files)} trial CSVs identical" if not bad else f"{bad} trial CSV(s) differ")
    others = ["index.csv", "qc/flagged_ranges.csv", "qc/review_retained.csv", "qc/summary_by_reason.csv"]
    others += sorted(str(p.relative_to(ref)) for p in (ref / "source_metadata").glob("*/*.json"))
    for rel in others:
        a, b = built / rel, ref / rel
        same = a.exists() and a.read_bytes() == b.read_bytes()
        if not same:
            bad += 1
            print(f"DIFFERS {rel}")
    extra = sorted(str(p.relative_to(built)) for p in (built / "source_metadata").glob("*/*.json")
                   if not (ref / p.relative_to(built)).exists())
    if extra:
        bad += 1
        print("extra source_metadata:", extra)
    print(f"{len(others)} other files compared; {'ALL IDENTICAL' if not bad else 'DIFFERENCES'}")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--raw", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("compare")
    c.add_argument("built", type=Path)
    c.add_argument("reference", type=Path)
    a = ap.parse_args(argv)
    return build(a.raw, a.out) if a.cmd == "build" else compare(a.built, a.reference)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
