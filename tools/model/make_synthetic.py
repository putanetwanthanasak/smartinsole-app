# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy<2.3"]
# ///
"""SYNTHETIC capture sessions for testing the Model A pipeline (ML-1).

NOT STUDY DATA. These sessions only prove that the training pipeline runs
end to end (load, baseline, windows, LOSO, export). A model trained on them
says nothing about real gait: the gait patterns below are hand-made
caricatures, chosen to be learnable, not measured.

Each session is a capture schema 3 folder exactly as the app exports it
(docs/STUDY-CAPTURE.md; tools/capture/load_capture.py reads and checks it):
trial 00 is a 30 s quiet-standing calibration that passes the app's
baseline rules (tools/model/preprocess.py foot_baseline_window), then the
5 gaits for --trial-s seconds each in a seeded order, with a manifest.
Subject codes are SYN-001, SYN-002, ...; session.json carries
"synthetic": true and "rehearsal": true, and the pipeline labels every
result made from them SYNTHETIC.

What differs per class (both feet unless said):
  normal        heel strike -> midfoot -> metatarsal heads -> hallux
  toe_walking   heel almost unloaded, forefoot heavier, shorter stance
  heel_walking  forefoot almost unloaded, heel heavier
  antalgic      the pain side (odd code L, even R, as the app) has a
                shorter, lighter stance; the other foot a longer one
  rotated_foot  in- or out-toeing: medial vs lateral forefoot load
                shifted, and the foot's yaw shows in accel x/y and gyro z
Per subject: body weight, cadence, zone weights, IMU mounting tilt and
noise vary (seeded), so a held-out subject is not a copy of the others.

  uv run tools/model/make_synthetic.py --out ~/smartinsole-data/synthetic \\
      --subjects 12 --trial-s 180
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

SCHEMA = 3
HZ = 50
SAMPLE_MS = 20.0
SAMPLES_PER_PACKET = 8
GAITS = ["normal", "antalgic", "toe_walking", "heel_walking", "rotated_foot"]
CODE_PREFIX = "SYN"
SIDES = ("L", "R")
FSR = 6  # hallux, meta1, meta3, meta5, midfoot, heel (sensor_layout.json)
TEMP_SITES = 6

COLUMNS = (
    ["unix_ms", "device_ms", "side", "conn_session", "seq", "i", "missing_before",
     "saturated", "calibrating", "valid"]
    + [f"fsr{i}_adc" for i in range(FSR)]
    + [f"fsr{i}_kpa" for i in range(FSR)]
    + ["accel_x_g", "accel_y_g", "accel_z_g", "gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]
    + ["temp_unix_ms"] + [f"temp{i}_c" for i in range(TEMP_SITES)]
    + [f"temp{i}_q" for i in range(TEMP_SITES)]
)

# Zone peak kPa during a normal stance and where in the stance (0-1) each
# zone peaks: heel first, hallux last.
ZONE_PEAK_KPA = np.array([150, 200, 220, 120, 60, 250], dtype=float)
ZONE_PHASE = np.array([0.85, 0.72, 0.70, 0.62, 0.40, 0.15])
ZONE_WIDTH = np.array([0.12, 0.18, 0.18, 0.18, 0.22, 0.16])
STANDING_KPA = np.array([8, 22, 25, 14, 10, 45], dtype=float)
FOREFOOT = [0, 1, 2, 3]
HEEL = [5]


def subject_params(rng: np.random.Generator) -> dict:
    return {
        "weight": rng.uniform(0.8, 1.2),
        "cycle_s": rng.uniform(0.95, 1.25),
        "stance_frac": rng.uniform(0.58, 0.64),
        "zone_w": {s: rng.uniform(0.85, 1.15, FSR) for s in SIDES},
        "tilt": {s: rng.normal(0, 0.05, 3) for s in SIDES},
        "gyro_bias": {s: rng.normal(0, 1.0, 3) for s in SIDES},
        "kpa_noise": rng.uniform(1.0, 3.0),
        "imu_noise": rng.uniform(0.01, 0.03),
    }


def gait_mods(gait: str, side: str, pain_side: str, rotation: str | None) -> dict:
    """Per-foot changes from normal for one class."""
    m = {"zone": np.ones(FSR), "stance": 1.0, "yaw_deg": 0.0, "load": 1.0}
    if gait == "toe_walking":
        m["zone"][HEEL] = 0.04
        m["zone"][FOREFOOT] = 1.45
        m["zone"][4] = 0.6
        m["stance"] = 0.85
    elif gait == "heel_walking":
        m["zone"][FOREFOOT] = 0.07
        m["zone"][4] = 0.5
        m["zone"][HEEL] = 1.5
    elif gait == "antalgic":
        if side == pain_side:
            m["stance"], m["load"] = 0.72, 0.8
        else:
            m["stance"], m["load"] = 1.15, 1.1
    elif gait == "rotated_foot":
        if rotation == "out_toeing":
            m["zone"][[0, 1]] = 1.5
            m["zone"][[3, 4]] = 0.45
            m["yaw_deg"] = 25.0 if side == "R" else -25.0
        else:
            m["zone"][[0, 1]] = 0.5
            m["zone"][[3, 4]] = 1.6
            m["yaw_deg"] = -20.0 if side == "R" else 20.0
    return m


def foot_signal(n: int, t0_phase: float, p: dict, side: str, gait: str | None,
                pain_side: str, rotation: str | None, rng: np.random.Generator):
    """(kpa [n, 6], accel g [n, 3], gyro dps [n, 3]) for one foot."""
    t = np.arange(n) / HZ
    tilt, bias = p["tilt"][side], p["gyro_bias"][side]
    if gait is None:  # quiet standing
        kpa = STANDING_KPA * p["weight"] * p["zone_w"][side]
        kpa = kpa + rng.normal(0, p["kpa_noise"] * 0.3, (n, FSR))
        accel = np.array([tilt[0], tilt[1], 1.0]) + rng.normal(0, p["imu_noise"], (n, 3))
        gyro = bias + rng.normal(0, 0.5, (n, 3))
        return np.maximum(kpa, 0.0), accel, gyro
    m = gait_mods(gait, side, pain_side, rotation)
    cycle = p["cycle_s"] * rng.uniform(0.98, 1.02)
    stance = p["stance_frac"] * m["stance"]
    phase = ((t / cycle) + t0_phase) % 1.0
    in_stance = phase < stance
    sp = np.where(in_stance, phase / stance, 0.0)  # 0-1 through the stance
    shape = np.exp(-0.5 * ((sp[:, None] - ZONE_PHASE) / ZONE_WIDTH) ** 2)
    peak = ZONE_PEAK_KPA * p["weight"] * p["zone_w"][side] * m["zone"] * m["load"]
    kpa = shape * peak * in_stance[:, None]
    kpa = kpa * rng.uniform(0.9, 1.1, (n, 1))  # step-to-step variation
    kpa = np.maximum(kpa + rng.normal(0, p["kpa_noise"], (n, FSR)), 0.0)
    # IMU: swing swings the foot (pitch), stance is near still.
    sw = np.where(in_stance, 0.0, (phase - stance) / (1 - stance))
    swing = np.sin(np.pi * sw)
    pitch_rate = 250.0 * np.sin(2 * np.pi * sw) * (~in_stance)
    yaw = math.radians(m["yaw_deg"])
    fwd = 0.7 * swing * np.sin(2 * np.pi * sw)
    accel = np.stack([
        tilt[0] + fwd * math.cos(yaw),
        tilt[1] + fwd * math.sin(yaw),
        1.0 + 0.5 * swing * np.cos(2 * np.pi * sw) - 0.15 * in_stance * np.exp(-((sp - 0.05) / 0.05) ** 2),
    ], axis=1)
    gyro = np.stack([
        40.0 * swing * math.sin(yaw),
        pitch_rate * math.cos(yaw),
        pitch_rate * math.sin(yaw) * 0.6 + m["yaw_deg"] * 0.8 * swing,
    ], axis=1) + bias
    accel = accel + rng.normal(0, p["imu_noise"], (n, 3))
    gyro = gyro + rng.normal(0, 2.0, (n, 3))
    return kpa, accel, gyro


def adc_of(kpa: np.ndarray) -> np.ndarray:
    """A plausible ADC count (the loader never converts; display only)."""
    return np.round(18 + 40 * np.sqrt(kpa)).astype(int)


def write_trial(folder: Path, code: str, session_id: str, trial_no: int, label: str,
                start_ms: float, seconds: float, p: dict, pain_side: str,
                rotation: str | None, rng: np.random.Generator, seq0: dict) -> list[str]:
    n = int(round(seconds * HZ))
    gait = None if label == "calibration" else label
    t0_phase = rng.uniform(0, 1)
    rows = []
    feet = {}
    for side in SIDES:
        # The right foot's clock: a few ms off the left, within the pairing
        # tolerance (model_input.json pairing.toleranceMs).
        offset = 0.0 if side == "L" else rng.uniform(-4, 4)
        phase = t0_phase if side == "L" else (t0_phase + 0.5) % 1.0
        kpa, accel, gyro = foot_signal(n, phase, p, side, gait, pain_side, rotation, rng)
        adc = adc_of(kpa)
        first = start_ms + 3.0 + offset
        for k in range(n):
            seq = seq0[side] + k // SAMPLES_PER_PACKET
            row = [f"{first + k * SAMPLE_MS:.3f}", str(int(100000 + k * SAMPLE_MS)), side, "1",
                   str(seq), str(k % SAMPLES_PER_PACKET), "0", "0", "0", "1"]
            row += [str(v) for v in adc[k]]
            row += [f"{v:.3f}" for v in kpa[k]]
            row += [f"{v:.6f}" for v in accel[k]]
            row += [f"{v:.4f}" for v in gyro[k]]
            row += [""] * (1 + 2 * TEMP_SITES)
            rows.append((first + k * SAMPLE_MS, side, row))
        seq0[side] += -(-n // SAMPLES_PER_PACKET)
        feet[side] = {
            "calibration": {"deviceId": f"SYN-{side}-001", "rPulldownOhm": 10000.0,
                            "sensorAreaM2": 0.000113,
                            "channels": [{"index": i, "a": 123000.0, "b": -1.05,
                                          "offsetAdc": 18.0} for i in range(FSR)]},
            "address": "SYNTHETIC", "firmware": "synthetic",
            "batteryStartPct": 95, "externalPowerStart": False,
            "batteryEndPct": 95, "externalPowerEnd": False,
            "packets": -(-n // SAMPLES_PER_PACKET), "samples": n, "missingPackets": 0,
            "firstUnixMs": first, "lastUnixMs": first + (n - 1) * SAMPLE_MS,
            "connSessions": [1], "temps": [],
        }
    rows.sort(key=lambda r: (r[0], r[1]))
    name = f"{code}_{trial_no:02d}_{label}_a1"
    with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        f.write(",".join(COLUMNS) + "\n")
        for _, _, row in rows:
            f.write(",".join(row) + "\n")
    sidecar = {
        "schema": SCHEMA, "kind": "trial", "sessionId": session_id, "subject": code,
        "rehearsal": True, "synthetic": True, "trial": trial_no, "label": label,
        "gait": None if gait is None else {"id": gait, "modelIndex": GAITS.index(gait)},
        "attempt": 1, "painSide": pain_side if label == "antalgic" else None,
        "rotation": rotation if label == "rotated_foot" else None,
        "csv": f"{name}.csv", "columns": COLUMNS, "plannedS": seconds,
        "startUnixMs": start_ms, "endUnixMs": start_ms + seconds * 1000,
        "durationS": seconds, "endReason": "completed", "valid": True,
        "invalidReason": None, "invalidSegments": [], "gaps": [], "feet": feet,
    }
    (folder / f"{name}.json").write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
    return [f"{name}.csv", f"{name}.json"]


def write_session(out: Path, number: int, trial_s: float, cal_s: float, seed: int) -> Path:
    rng = np.random.default_rng([seed, number])
    code = f"{CODE_PREFIX}-{number:03d}"
    start = 1798761600000.0 + number * 86_400_000.0  # 2027-01-01 + n days
    stamp = f"20270101-{number:06d}"
    session_id = f"{code}_{stamp}"
    folder = out / session_id
    folder.mkdir(parents=True, exist_ok=False)
    p = subject_params(rng)
    pain_side = "L" if number % 2 == 1 else "R"  # as the app assigns it
    rotation = "in_toeing" if rng.uniform() < 0.5 else "out_toeing"
    order = list(rng.permutation(GAITS))
    files = []
    seq0 = {"L": 1000, "R": 2000}
    t = start
    files += write_trial(folder, code, session_id, 0, "calibration", t, cal_s, p,
                         pain_side, rotation, rng, seq0)
    t += (cal_s + 20) * 1000
    for k, gait in enumerate(order, start=1):
        files += write_trial(folder, code, session_id, k, gait, t, trial_s, p,
                             pain_side, rotation, rng, seq0)
        t += (trial_s + 60) * 1000
    session = {
        "schema": SCHEMA, "kind": "session", "sessionId": session_id,
        "createdUnixMs": start, "synthetic": True,
        "about": "SYNTHETIC session from tools/model/make_synthetic.py: not study data",
        "subject": {"code": code, "sex": None, "ageRange": None,
                    "footLengthCm": {"L": None, "R": None}},
        "rehearsal": True, "roomTempC": None, "orderSeed": seed, "order": order,
        "painSide": pain_side, "status": "done", "appVersion": "synthetic",
        "timings": {"calibrationS": cal_s, "trialS": trial_s, "practiceS": 5.0,
                    "endWarningS": 10, "holdToActS": 2, "minBatteryPct": 80},
        "calibrationSummary": None, "exports": [],
    }
    (folder / "session.json").write_text(json.dumps(session, indent=2) + "\n", encoding="utf-8")
    files.append("session.json")
    entries = []
    for name in sorted(files):
        data = (folder / name).read_bytes()
        entries.append({"name": name, "size": len(data),
                        "sha256": hashlib.sha256(data).hexdigest()})
    (folder / "manifest.json").write_text(json.dumps(
        {"schema": SCHEMA, "kind": "manifest", "sessionId": session_id, "files": entries},
        indent=2) + "\n", encoding="utf-8")
    return folder


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--subjects", type=int, default=12)
    ap.add_argument("--trial-s", type=float, default=180.0)
    ap.add_argument("--calibration-s", type=float, default=30.0)
    ap.add_argument("--seed", type=int, default=20261207)
    a = ap.parse_args()
    out = a.out.expanduser()
    if "synthetic" not in out.name.lower():
        raise SystemExit("--out must be a folder named *synthetic* so it is never "
                         "mistaken for study data")
    out.mkdir(parents=True, exist_ok=True)
    for k in range(1, a.subjects + 1):
        print(write_session(out, k, a.trial_s, a.calibration_s, a.seed))


if __name__ == "__main__":
    main()
