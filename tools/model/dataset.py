"""Model A training data: capture sessions -> labelled 2 s windows (ML-1).

One subject = one capture session (schema 3 only, DATA-CONTRACT v1.7). Per
subject:

1. Baseline ("ทางเอ" step 1): the newest valid trial-00 attempt that passes
   the app's baseline rules (preprocess.session_baseline). Rehearsal (TEST-)
   sessions may instead use --rehearsal-baseline: the per-foot median of
   the calibration's valid rows without the rules (as make_dummy_model.py
   does); every result made that way is labelled REHEARSAL. Refused for any
   other code.
2. Gait rows: each valid gait trial (01-05) as model_matrix pairs it (valid
   rows only, the feet paired by model_input.json `pairing`), minus the
   baseline, in float64. The Min-Max fit of a fold uses exactly these rows
   (all of them, untrimmed: preprocess.session_gait_rows), so a fold's
   normalization.json is bit for bit what `preprocess.py fit` writes.
3. Windows: 100 consecutive rows (model_input.json windowSamples), stride
   50, inside gap-free runs only: a run breaks where the left time steps by
   more than one sample period + the pairing tolerance (the app's
   ModelWindowBuilder rule), where either foot changes connection session
   or lost packets, and at the trim. The first and last `trim_s` seconds of
   each trial (from its sidecar start/end) are dropped: the start and stop
   transitions.
4. Walking filter (user decision 2026-12-07, option 3a): a window is kept
   only if both feet are "walking" at its last row, the app's own
   condition for classifying at all (AlertEngine.walkingNow: a walking step
   ended no longer ago than steps.maxStanceMs; rules_baseline.py replays
   it). The filter "all" (option 3b) keeps every window, for the
   sensitivity check.

The rules baseline is evaluated at every row's time too, so each window
carries what the frozen app's rules would have shown at that moment.

Data kinds, so nothing synthetic or rehearsal is ever taken for study
data: SYNTHETIC (SYN- codes or session.json "synthetic": true), REHEARSAL
(TEST- codes), STUDY (SI- codes, not a rehearsal). Mixed kinds are refused.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import preprocess  # noqa: E402
import rules_baseline  # noqa: E402

lc = preprocess._load_capture()

GAITS = rules_baseline.GAITS  # contract §7.2 index order
CALIBRATION = preprocess.CALIBRATION_LABEL
KINDS = ("SYNTHETIC", "REHEARSAL", "STUDY")
CHANNEL_SETS = ("both", "pressure", "imu")


def channel_indices(channel_set: str, model_input: dict) -> list[int]:
    """Model channel indexes of a set: both = all 24 (the app's model),
    pressure = the 12 FSR kPa, imu = the 12 accel/gyro."""
    names = model_input["channels"]
    if channel_set == "both":
        return list(range(len(names)))
    if channel_set == "pressure":
        return [i for i, c in enumerate(names) if "_fsr" in c]
    if channel_set == "imu":
        return [i for i, c in enumerate(names) if "_accel_" in c or "_gyro_" in c]
    raise ValueError(f"channel set {channel_set!r} not in {CHANNEL_SETS}")


def data_kind(meta: dict) -> str:
    code = meta["subject"]["code"]
    if code.startswith("SYN-") or meta.get("synthetic"):
        return "SYNTHETIC"
    if code.startswith("TEST-"):
        return "REHEARSAL"
    if code.startswith("SI-") and not meta.get("rehearsal"):
        return "STUDY"
    raise ValueError(f"{code}: cannot tell whether this is study, rehearsal or synthetic data")


@dataclass
class TrialData:
    name: str
    label: str
    y: int
    rows: np.ndarray        # [n, 24] float64, baseline subtracted, valid paired rows
    left_ms: np.ndarray     # [n] the left sample's unix ms (the time base)
    run: np.ndarray         # [n] gap-free run id, -1 = trimmed away
    walking: np.ndarray     # [n] both feet walking at this row (app condition)
    rules: np.ndarray       # [n] the rules' class at this row, -1 = no result
    trimmed_rows: int = 0


@dataclass
class Subject:
    code: str
    kind: str
    baseline_source: str    # "trial00" or "rehearsal-median"
    baseline: list[float]
    trials: list[TrialData] = field(default_factory=list)

    def minmax_rows(self) -> np.ndarray:
        """All valid paired gait rows, baseline subtracted, untrimmed: the
        rows a fold's Min-Max is fitted on."""
        return np.concatenate([t.rows for t in self.trials])


def _rehearsal_baseline(session, model_input: dict) -> list[float]:
    cal = [t for t in session.trials if t.label == CALIBRATION and t.valid]
    if not cal:
        raise ValueError(f"{session.path.name}: no valid calibration trial")
    trial = cal[-1]
    feet = {side: preprocess.foot_baseline([
        [r[c] for c in preprocess.foot_columns(model_input, side)]
        for r in trial.rows[side] if r["valid"] == 1]) for side in preprocess.SIDES}
    return preprocess.model_baseline(feet["L"], feet["R"], model_input)


def _runs(pairs: list[tuple[dict, dict]], keep: np.ndarray, max_step_ms: float) -> np.ndarray:
    run = np.full(len(pairs), -1, dtype=np.int64)
    current = -1
    prev = None
    for k, (l, r) in enumerate(pairs):
        if not keep[k]:
            prev = None
            continue
        broken = (prev is None
                  or l["unix_ms"] - prev[0]["unix_ms"] > max_step_ms
                  or l["conn_session"] != prev[0]["conn_session"]
                  or r["conn_session"] != prev[1]["conn_session"]
                  or l["missing_before"] > 0 or r["missing_before"] > 0)
        if broken:
            current += 1
        run[k] = current
        prev = (l, r)
    return run


def load_subject(session_dir: Path, model_input: dict, trim_s: float,
                 rehearsal_baseline: bool = False) -> Subject:
    session = lc.load_session(Path(session_dir))
    meta = session.meta
    code = meta["subject"]["code"]
    kind = data_kind(meta)
    if rehearsal_baseline:
        if kind != "REHEARSAL":
            raise ValueError(f"{code}: --rehearsal-baseline is for TEST- rehearsals only")
        baseline, source = _rehearsal_baseline(session, model_input), "rehearsal-median"
    else:
        baseline, source = preprocess.session_baseline(session, model_input), "trial00"
    subject = Subject(code, kind, source, baseline)
    base = np.asarray(baseline, dtype=np.float64)
    pairing = model_input["pairing"]
    tol = float(pairing["toleranceMs"])
    max_step = 1000.0 / model_input["sampleRateHz"] + tol
    channels = lc.model_channels(lc.SCHEMA, model_input)
    split = [(c[0], c[2:]) for c in channels]
    t = rules_baseline.load_rule_thresholds()
    regions = rules_baseline.load_regions()
    for trial in session.trials:
        if trial.label == CALIBRATION or not trial.valid or trial.schema != lc.SCHEMA:
            continue
        if trial.label not in GAITS:
            raise ValueError(f"{trial.name}: unknown label {trial.label}")
        left = [r for r in trial.rows["L"] if r["valid"] == 1]
        right = [r for r in trial.rows["R"] if r["valid"] == 1]
        pairs = lc.pair_feet(left, right, tol)
        raw = np.asarray([[{"L": l, "R": r}[s][col] for s, col in split] for l, r in pairs],
                         dtype=np.float64)
        rows = raw - base
        left_ms = np.asarray([l["unix_ms"] for l, _ in pairs], dtype=np.float64)
        start = trial.sidecar["startUnixMs"] + trim_s * 1000
        end = trial.sidecar["endUnixMs"] - trim_s * 1000
        keep = (left_ms >= start) & (left_ms <= end)
        walking, rules = rules_baseline.evaluate(trial.rows["L"], trial.rows["R"],
                                                 left_ms.tolist(), t, regions)
        subject.trials.append(TrialData(
            trial.name, trial.label, GAITS.index(trial.label), rows, left_ms,
            _runs(pairs, keep, max_step), np.asarray(walking, dtype=bool),
            np.asarray(rules, dtype=np.int64), int((~keep).sum())))
    if not subject.trials:
        raise ValueError(f"{code}: no valid schema-3 gait trials")
    return subject


def load_subjects(session_dirs: list[Path], model_input: dict, trim_s: float,
                  rehearsal_baseline: bool = False) -> tuple[list[Subject], str]:
    subjects = [load_subject(d, model_input, trim_s, rehearsal_baseline) for d in session_dirs]
    codes = [s.code for s in subjects]
    if len(set(codes)) != len(codes):
        raise ValueError("one session per subject: " + ", ".join(sorted(codes)))
    kinds = {s.kind for s in subjects}
    if len(kinds) != 1:
        raise ValueError(f"mixed data kinds {sorted(kinds)}: train on one kind at a time")
    return sorted(subjects, key=lambda s: s.code), kinds.pop()


# --- Windows -------------------------------------------------------------------

@dataclass
class Windows:
    """Window k covers rows [start[k], start[k] + W) of trial trial[k] of
    its subject."""
    subject: np.ndarray
    trial: np.ndarray
    start: np.ndarray
    y: np.ndarray
    rules: np.ndarray
    walking: np.ndarray


def windows(subjects: list[Subject], which: list[int], window: int, stride: int,
            offsets: dict | None = None, filt: str = "walking") -> Windows:
    """Windows of the subjects at indexes [which]. [offsets] maps (subject,
    trial, run) to a start offset in [0, stride) (window shift); missing =
    0. filt "walking" keeps windows whose last row is walking, "all" keeps
    every window."""
    if filt not in ("walking", "all"):
        raise ValueError(f"window filter {filt!r}")
    out = {k: [] for k in ("subject", "trial", "start", "y", "rules", "walking")}
    for si in which:
        for ti, tr in enumerate(subjects[si].trials):
            for run_id in np.unique(tr.run[tr.run >= 0]):
                idx = np.flatnonzero(tr.run == run_id)
                first, n = idx[0], len(idx)
                off = (offsets or {}).get((si, ti, int(run_id)), 0)
                for s in range(first + off, first + n - window + 1, stride):
                    last = s + window - 1
                    if filt == "walking" and not tr.walking[last]:
                        continue
                    out["subject"].append(si)
                    out["trial"].append(ti)
                    out["start"].append(s)
                    out["y"].append(tr.y)
                    out["rules"].append(tr.rules[last])
                    out["walking"].append(tr.walking[last])
    return Windows(**{k: np.asarray(v, dtype=bool if k == "walking" else np.int64)
                      for k, v in out.items()})


def window_counts(subjects: list[Subject], window: int, stride: int) -> dict:
    """Per subject and class: windows before and after the walking filter,
    and the rows the trim removed."""
    out = {}
    for si, s in enumerate(subjects):
        every = windows(subjects, [si], window, stride, filt="all")
        for c, g in enumerate(GAITS):
            m = every.y == c
            out[(s.code, g)] = {"all": int(m.sum()), "walking": int((m & every.walking).sum()),
                                "trimmed_rows": sum(t.trimmed_rows for t in s.trials if t.y == c)}
    return out


# --- Min-Max per fold ("ทางเอ" step 2) --------------------------------------------

def fit_minmax(subjects: list[Subject], which: list[int]) -> tuple[np.ndarray, np.ndarray]:
    rows = np.concatenate([subjects[i].minmax_rows() for i in which])
    mins, maxs = rows.min(axis=0), rows.max(axis=0)
    bad = np.flatnonzero(~(maxs > mins))
    if len(bad):
        raise ValueError(f"channels {bad.tolist()}: max is not above min")
    return mins, maxs


def normalize(rows: np.ndarray, mins: np.ndarray, maxs: np.ndarray) -> np.ndarray:
    """((x - baseline) - min) / (max - min) in float64, then float32, no
    clipping; [rows] are already baseline-subtracted in float64, which is
    the same arithmetic in the same order as preprocess.apply."""
    return ((rows - mins) / (maxs - mins)).astype(np.float32)


def gather(subjects: list[Subject], w: Windows, normed: dict, window: int,
           channels: list[int]) -> np.ndarray:
    """[n, window, len(channels)] float32 from per-(subject, trial)
    normalised rows."""
    x = np.empty((len(w.y), window, len(channels)), dtype=np.float32)
    ar = np.arange(window)
    for k in range(len(w.y)):
        rows = normed[(int(w.subject[k]), int(w.trial[k]))]
        x[k] = rows[w.start[k] + ar][:, channels]
    return x
