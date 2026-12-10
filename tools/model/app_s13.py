"""S13: the Python mirror of the app's live FSR validity rules, window masks
and baseline rule (mobile/lib/gait/fsr_validity.dart, model_window.dart,
baseline_window.dart), matched on shared/test_vectors/fsr_validity/ and
shared/test_vectors/baseline_v2/.

  python3 -I tools/model/app_s13.py --selftest
  python3 -I tools/model/app_s13.py --make-vectors     (rewrites the vectors)
  python3 -I tools/model/app_s13.py --check-vectors

Not part of the frozen ML-2 pipeline (never in train_ml2.FROZEN_FILES). It
reproduces, from what the 50 Hz path carries (ADC, kPa, the packet's
saturated flag, its streaming session and lost packets), the clean_v1 QC
blanking of FSR cells that clean_v2 kept, and adds the live dead-channel
rule that stands in for clean_v2's whole-trial masks. Parameters:
shared/model_input_v4.json "validity" (rule notes there). The baseline is
baseline_v2.fallback_foot (the rule training used), parameters in
shared/model_preprocess_v2.json.

Standard library only, so the Dart vectors can be made without numpy.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import preprocess  # noqa: E402  (frozen; imported, never edited)
MODEL_INPUT_V4 = ROOT / "shared" / "model_input_v4.json"
PREPROCESS_V2 = ROOT / "shared" / "model_preprocess_v2.json"
THRESHOLDS = ROOT / "shared" / "thresholds.json"
VECTORS = ROOT / "shared" / "test_vectors"
FSR = 6
SAMPLE_MS = 20.0


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def params() -> dict:
    """The validity rules, with loadThreshold resolved from thresholds.json."""
    p = dict(load(MODEL_INPUT_V4)["validity"])
    t = load(THRESHOLDS)
    if p["loadThreshold"] != "steps.contactKpa":
        raise ValueError(f"unknown loadThreshold {p['loadThreshold']}")
    p["loadKpa"] = float(t["steps"]["contactKpa"])
    return p


def runs(sessions: list[int], missing: list[int]) -> list[int]:
    """Gap-free run id per sample: a new run at a new streaming session or
    after lost packets."""
    out, rid = [], 0
    for i, (s, m) in enumerate(zip(sessions, missing)):
        if i > 0 and (s != sessions[i - 1] or m > 0):
            rid += 1
        out.append(rid)
    return out


def qc_flags(side: str, adc: list[list[int]], kpa: list[list[float]], saturated: list[bool],
             run: list[int], p: dict) -> list[list[str | None]]:
    """Per sample and FSR channel: the rule that makes it invalid, or None.
    One foot's samples in time order (one trial, or the app's buffer)."""
    n = len(kpa)
    out: list[list[str | None]] = [[None] * FSR for _ in range(n)]
    restored = [[False] * FSR for _ in range(n)]
    ceil_adc = p["ceilingAdc"][side]
    extreme = p["extremeKpa"]
    ext_ch = set(p["extremeChannels"][side])
    for i in range(n):
        for k in range(FSR):
            if ceil_adc[k] is not None and adc[i][k] >= ceil_adc[k]:
                if k in p["ceilingRestored"]:
                    restored[i][k] = True       # QC blanked it, clean_v2 restored it: data
                else:
                    out[i][k] = "ceiling"
                    continue
            if k in ext_ch and saturated[i] and kpa[i][k] >= extreme:
                out[i][k] = "saturatedKpa"
    w = p["nearFaultSamples"]
    for k in range(FSR):
        seeds = [i for i in range(n) if out[i][k] in ("ceiling", "saturatedKpa")]
        for i in seeds:
            for j in range(max(0, i - w), min(n, i + w + 1)):
                if out[j][k] is None and run[j] == run[i] and kpa[j][k] >= extreme:
                    out[j][k] = "nearFault"
    ek, er, nb = p["excursionKpa"], p["excursionRatio"], p["excursionNeighbours"]
    for k in range(FSR):
        for i in range(n):
            for width in range(1, p["excursionMaxSamples"] + 1):
                j = i + width - 1
                lo, hi = i - nb, j + nb
                if lo < 0 or hi >= n or any(run[t] != run[i] for t in range(lo, hi + 1)):
                    continue
                spike = range(i, j + 1)
                if not any(saturated[t] for t in spike) or any(restored[t][k] for t in spike):
                    continue
                ref = max(kpa[t][k] for t in list(range(lo, i)) + list(range(j + 1, hi + 1)))
                if all(kpa[t][k] >= ref + ek and kpa[t][k] >= er * ref for t in spike):
                    for t in spike:
                        if out[t][k] is None:
                            out[t][k] = "excursion"
    return out


def median(values: list[float]) -> float:
    s = sorted(values)
    m = len(s) >> 1
    return s[m] if len(s) % 2 else (s[m - 1] + s[m]) * 0.5


def valid_load(kpa_row: list[float], flags_row: list[str | None]) -> float:
    return sum(v for v, f in zip(kpa_row, flags_row) if f is None)


def window_mask(adc: list[list[int]], kpa: list[list[float]], flags: list[list[str | None]],
                idx: list[int], p: dict, no_baseline: frozenset = frozenset()) -> tuple[list[str | None], bool, bool]:
    """One foot's masks for the window made of its samples at [idx] (its
    paired rows), flags computed over samples reaching lookaheadSamples
    beyond the window: (why[6] or None per channel, loaded (median summed
    valid kPa above loadKpa), touched (any sample's above it: the app's run
    trigger)). A channel is
    masked if any of its samples is invalid, or if its ADC reads
    deadChannelAdc in every row while the foot is loaded; [no_baseline]
    channels are masked in every window (training's NaN baseline).
    mobile/lib/gait/fsr_validity.dart footWindowMask."""
    loads = [valid_load(kpa[t], flags[t]) for t in idx]
    loaded = median(loads) > p["loadKpa"]
    touched = any(v > p["loadKpa"] for v in loads)
    why: list[str | None] = [None] * FSR
    for k in range(FSR):
        if k in no_baseline:
            why[k] = "noBaseline"
            continue
        for t in idx:
            if flags[t][k] is not None:
                why[k] = flags[t][k]
                break
        if why[k] is None and loaded and all(adc[t][k] == p["deadChannelAdc"] for t in idx):
            why[k] = "deadChannel"
    return why, loaded, touched


# --- baseline (the training fallback, baseline_v2.fallback_foot) --------------------------

def foot_baseline(rows: list[dict], side: str, p: dict, b: dict) -> dict:
    """rows: one foot's trial-00 (or live recording) samples in time order,
    dicts with unix_ms, valid, calibrating, saturated, conn_session,
    missing_before, fsr_adc[6], fsr_kpa[6], accel[3], gyro[3].
    Returns {"values": [12] or None, "failure", "rows_kept", "imu_working"}."""
    run = runs([r["conn_session"] for r in rows], [r["missing_before"] for r in rows])
    flags = qc_flags(side, [r["fsr_adc"] for r in rows], [r["fsr_kpa"] for r in rows],
                     [r["saturated"] for r in rows], run, p)
    imu_zero = [all(v == 0 for v in r["accel"] + r["gyro"]) for r in rows]   # clean_v1 blanks these rows
    working = any(not z and any(a != 0 for a in r["accel"]) for r, z in zip(rows, imu_zero))
    gate = preprocess.WalkingGate(b["walkingWindowMs"], b["walkingAccelG"])
    kept: list[int] = []
    for i, r in enumerate(rows):
        moving = None
        if working and not imu_zero[i]:
            moving = gate.add(r["unix_ms"], r["accel"])
        if r["valid"] != 1 or r["calibrating"]:
            continue
        if working and (moving is None or moving):
            continue
        if valid_load(r["fsr_kpa"], flags[i]) <= b["contactKpa"]:
            continue
        kept.append(i)
    if len(kept) < b["minRows"]:
        return {"values": None, "failure": "tooFewRows", "rows_kept": len(kept), "imu_working": working}
    values: list[float | None] = []
    for k in range(FSR):
        v = [rows[i]["fsr_kpa"][k] for i in kept if flags[i][k] is None]
        values.append(median(v) if v else None)
    for c in range(3):
        v = [rows[i]["accel"][c] for i in kept if not imu_zero[i]]
        values.append(median(v) if v else None)
    for c in range(3):
        v = [rows[i]["gyro"][c] for i in kept if not imu_zero[i]]
        values.append(median(v) if v else None)
    return {"values": values, "failure": None, "rows_kept": len(kept), "imu_working": working}


def baseline_params() -> dict:
    s = load(PREPROCESS_V2)
    t = preprocess.load_thresholds(THRESHOLDS)
    return {"minRows": s["baselineMinRows"], "contactKpa": t["contactKpa"],
            "walkingWindowMs": t["windowMs"], "walkingAccelG": t["accelG"]}


# --- vectors and selftest -----------------------------------------------------------------

def _foot_rows(rng: random.Random, side: str, n: int, kind: str) -> list[dict]:
    rows, sess, t = [], 1, 1_000_000.0
    for i in range(n):
        base = [rng.uniform(20, 300) for _ in range(FSR)]
        adc = [int(min(4095, v * 10)) for v in base]
        r = {"unix_ms": t, "valid": 1, "calibrating": False, "saturated": False, "conn_session": sess,
             "missing_before": 0, "fsr_adc": adc, "fsr_kpa": [round(v, 3) for v in base],
             "accel": [0.0, 0.0, 1.0] if kind != "noImu" else [0.0, 0.0, 0.0],
             "gyro": [0.5, -0.5, 0.2] if kind != "noImu" else [0.0, 0.0, 0.0]}
        rows.append(r)
        t += SAMPLE_MS
    return rows


def make_cases() -> list[dict]:
    """Synthetic, TEST- only: each case is one foot's samples and the
    expected flags / window masks / baseline from the functions above."""
    rng = random.Random(51)
    cases = []

    def add(name, side, rows):
        cases.append({"name": name, "side": side, "rows": rows})

    r = _foot_rows(rng, "L", 160, "")
    for i in range(40, 47):
        r[i]["fsr_adc"][3] = 3950; r[i]["fsr_kpa"][3] = 3000.0
    for i in (60, 61):
        r[i]["saturated"] = True; r[i]["fsr_kpa"][1] = 1500.0
    r[75]["fsr_kpa"][1] = 1200.0                                  # near the saturated seed? no: 14 away
    r[120]["saturated"] = True; r[120]["fsr_kpa"][0] = 900.0      # excursion over ~20-300
    for i in range(115, 126):
        if i != 120:
            r[i]["fsr_kpa"][0] = 100.0
    add("ceiling_saturated_near_excursion", "L", r)
    r = _foot_rows(rng, "R", 160, "")
    for i in range(10, 20):
        r[i]["fsr_adc"][5] = 3900                                 # restored ceiling: data
    r[30]["conn_session"] = 2                                     # a new run
    for i in range(30, 160):
        r[i]["conn_session"] = 2
    r[90]["missing_before"] = 3
    for i in range(0, 160):
        r[i]["fsr_adc"][2] = 0; r[i]["fsr_kpa"][2] = 0.001        # dead channel
    r[100]["saturated"] = True; r[100]["fsr_kpa"][5] = 1400.0     # right: no extreme rule
    add("right_restored_ceiling_runs_dead", "R", r)
    r = _foot_rows(rng, "L", 700, "noImu")
    for i in range(0, 120):
        for k in range(FSR):
            r[i]["fsr_kpa"][k] = 1.0                              # not loaded: dropped, not a failure
    add("baseline_no_imu_unloaded_start", "L", r)
    r = _foot_rows(rng, "L", 520, "")
    for i in range(0, 60):
        r[i]["calibrating"] = True
    add("baseline_too_few_rows", "L", r)
    r = _foot_rows(rng, "L", 700, "")
    for i in range(200, 260):
        r[i]["accel"] = [0.0, 0.0, 0.0]; r[i]["gyro"] = [0.0, 0.0, 0.0]   # IMU dropout rows
    for i in range(400, 450):
        r[i]["accel"] = [0.6, 0.4, 1.4]                           # moved
    add("baseline_imu_dropout_and_moved", "L", r)
    p, b = params(), baseline_params()
    W = 100
    for c in cases:
        rows = c["rows"]
        run = runs([x["conn_session"] for x in rows], [x["missing_before"] for x in rows])
        fl = qc_flags(c["side"], [x["fsr_adc"] for x in rows], [x["fsr_kpa"] for x in rows],
                      [x["saturated"] for x in rows], run, p)
        c["expected"] = {"flags": fl, "windows": [], "baseline": foot_baseline(rows, c["side"], p, b)}
        for s in range(0, len(rows) - W + 1, 50):
            why, loaded, touched = window_mask([x["fsr_adc"] for x in rows], [x["fsr_kpa"] for x in rows], fl,
                                      list(range(s, s + W)), p)
            c["expected"]["windows"].append({"start": s, "why": why, "loaded": loaded, "touched": touched})
    return cases


def vectors_path() -> Path:
    return VECTORS / "fsr_validity" / "vectors.json"


TRIAL_CSVS = ROOT / "shared" / "test_vectors" / "baseline"


def csv_foot_rows(path: Path) -> dict[str, list[dict]]:
    """A capture trial CSV's rows per side, as foot_baseline takes them."""
    import csv
    feet: dict[str, list[dict]] = {"L": [], "R": []}
    with path.open() as f:
        for r in csv.DictReader(f):
            feet[r["side"]].append({
                "unix_ms": float(r["unix_ms"]), "valid": int(r["valid"]),
                "calibrating": r["calibrating"] == "1", "saturated": r["saturated"] == "1",
                "conn_session": int(r["conn_session"]), "missing_before": int(r["missing_before"]),
                "fsr_adc": [int(r[f"fsr{k}_adc"]) for k in range(FSR)],
                "fsr_kpa": [float(r[f"fsr{k}_kpa"]) for k in range(FSR)],
                "accel": [float(r[f"accel_{a}_g"]) for a in "xyz"],
                "gyro": [float(r[f"gyro_{a}_dps"]) for a in "xyz"]})
    return feet


def trial_cases() -> list[dict]:
    """The S9 trial-00 CSVs (shared/test_vectors/baseline/, TEST-
    synthetic, unchanged) through the S13 rule: what the app's trial path
    and live recorder must now give."""
    p, b = params(), baseline_params()
    out = []
    for path in sorted(TRIAL_CSVS.glob("*.csv")):
        feet = csv_foot_rows(path)
        out.append({"csv": path.name,
                    "expected": {side: foot_baseline(rows, side, p, b) for side, rows in feet.items()}})
    return out


def make_vectors() -> None:
    out = vectors_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"about": "S13 app FSR validity, window masks and baseline (TEST- synthetic). "
                                        "Made by tools/model/app_s13.py --make-vectors; the Dart tests in "
                                        "mobile/test/gait/fsr_validity_test.dart and baseline_window_test.dart "
                                        "must reproduce every expected value.",
                               "windowSamples": 100, "cases": make_cases(),
                               "trialCsvDir": "shared/test_vectors/baseline",
                               "trialCsvs": trial_cases()}, separators=(",", ":")) + "\n")
    print(out)


def check_vectors() -> list[str]:
    doc = json.loads(vectors_path().read_text())
    bad = [c["name"] for c, g in zip(doc["cases"], make_cases()) if c != json.loads(json.dumps(g))]
    return bad + [c["csv"] for c, g in zip(doc["trialCsvs"], trial_cases())
                  if c != json.loads(json.dumps(g))]


def selftest() -> bool:
    cases = {c["name"]: c for c in make_cases()}
    ok = True

    def expect(cond, what):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + what)
        ok &= bool(cond)
    fl = cases["ceiling_saturated_near_excursion"]["expected"]["flags"]
    expect(all(fl[i][3] == "ceiling" for i in range(40, 47)), "left ADC >= 3900 is invalid (ceiling)")
    expect(fl[60][1] == "saturatedKpa" and fl[75][1] == "nearFault", "saturated >= 1000 kPa, and >= 1000 within 17")
    expect(fl[120][0] == "excursion", "a 1-sample saturated spike >= 5x and +250 kPa is an excursion")
    r = cases["right_restored_ceiling_runs_dead"]
    expect(all(r["expected"]["flags"][i][5] is None for i in range(10, 20)), "right heel ceiling is restored data")
    expect(r["expected"]["flags"][100][5] == "excursion",
           "right foot: no >= 1000 kPa rule, but a saturated 1-sample spike is an excursion")
    expect(all(w["why"][2] == "deadChannel" for w in r["expected"]["windows"] if w["loaded"]),
           "a loaded dead channel is masked")
    b = cases["baseline_no_imu_unloaded_start"]["expected"]["baseline"]
    expect(b["failure"] is None and not b["imu_working"] and b["rows_kept"] == 580,
           "no IMU: gate skipped; unloaded rows dropped, not a failure")
    expect(cases["baseline_too_few_rows"]["expected"]["baseline"]["failure"] == "tooFewRows", "< minRows fails")
    b = cases["baseline_imu_dropout_and_moved"]["expected"]["baseline"]
    expect(b["imu_working"] and b["rows_kept"] < 700 - 60, "IMU dropout rows and moved rows are dropped")
    return ok


def main(argv: list[str]) -> int:
    if argv[:1] == ["--selftest"]:
        return 0 if selftest() else 1
    if argv[:1] == ["--make-vectors"]:
        make_vectors()
        return 0
    if argv[:1] == ["--check-vectors"]:
        bad = check_vectors()
        print("vectors PASS" if not bad else f"vectors FAIL: {bad}")
        return 0 if not bad else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
