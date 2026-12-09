"""Model A training data from clean_v2 (ML-2): masked 2 s windows.

One subject = one session folder of clean_v2 (make_clean_v2.py). Differences
from ML-1's dataset.py, all decided by the user on 2026-12-10:

- Trials: gait trials (01-05) whose attempt has completed_walk = 1 in the
  QC index.csv (trial 00 is the baseline only). Without an index (synthetic
  tests) the sidecar's `valid` is used.
- Baseline: per subject and channel from baseline_v2.json (the app's
  function, else the approved fallback). A channel without a baseline is
  NaN for the whole subject: it stays masked.
- Blank cells (masked channels, clean_v1 blanks) are NaN. A channel with
  any NaN inside a window is masked for the whole window; the model gets
  the fold's neutral value there and a validity-mask input of 0. A window
  with more than `max_masked` of the 6 FSR channels masked on either foot
  is dropped.
- Walking gate (ML-1's, rules_baseline.evaluate) replayed on clean_v2 with
  only valid FSR channels in the summed load (a blank FSR cell counts 0),
  and a blank IMU cell read as the 0 the app received (clean_v1 blanked
  all-zero IMU rows; the right insole has no IMU, so its gate is always on,
  exactly as in the app).
- restore=False rebuilds the data without clean_v2 step b (fsr5 ceiling
  cells blank again), for the step 2c window-loss comparison.
- interp_packets = k > 0 fills a lost run of at most k packets inside one
  connection by linear interpolation (off by default; reported separately).

Windows: 100 rows, stride 50, inside gap-free runs (dataset._runs: a run
breaks at a time step over one period + the pairing tolerance, a new
connection on either foot, or lost packets), never across trials, after
a trim of trim_s at each end. Exclusions are counted per subject and gait:
nominal (the trial's duration) -> trim -> gaps/unpaired -> masked > max
-> gate.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dataset  # noqa: E402  ML-1: _runs, data_kind
import preprocess  # noqa: E402
import rules_baseline  # noqa: E402

lc = preprocess._load_capture()

GAITS = rules_baseline.GAITS
MODEL_INPUT = preprocess.load_json(preprocess.MODEL_INPUT)
CHANNELS: list[str] = MODEL_INPUT["channels"]
W = MODEL_INPUT["windowSamples"]
STRIDE = MODEL_INPUT["strideSamples"]
SAMPLE_MS = 1000.0 / MODEL_INPUT["sampleRateHz"]
SAMPLES_PER_PACKET = 4
FSR_IDX = [i for i, c in enumerate(CHANNELS) if "_fsr" in c]
FOOT_FSR = {s: [i for i in FSR_IDX if CHANNELS[i].startswith(s + "_")] for s in ("L", "R")}
L_IMU_IDX = [i for i, c in enumerate(CHANNELS) if c.startswith("L_") and "_fsr" not in c]
R_IMU_IDX = [i for i, c in enumerate(CHANNELS) if c.startswith("R_") and "_fsr" not in c]
FSR_COLS = preprocess.FSR_COLUMNS
IMU_COLS = ["accel_x_g", "accel_y_g", "accel_z_g", "gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]
STAGES = ("nominal", "trim", "gaps", "masked", "gate")


@dataclass
class Trial2:
    name: str
    label: str
    y: int
    rotation: str
    rows: np.ndarray        # [n, 24] float64 baseline-subtracted, NaN = blank
    left_ms: np.ndarray
    run: np.ndarray         # gap-free run id after the trim, -1 = out
    run_untrimmed: np.ndarray
    walking: np.ndarray
    rules: np.ndarray
    nominal: int            # windows the trial's duration would hold
    nominal_trimmed: int
    interpolated_rows: int = 0


@dataclass
class Subject2:
    code: str
    kind: str
    baseline_label: str
    baseline: np.ndarray    # [24], NaN = none
    trials: list[Trial2] = field(default_factory=list)
    excluded: list[dict] = field(default_factory=list)   # attempts not used

    def minmax_rows(self) -> np.ndarray:
        return np.concatenate([t.rows for t in self.trials])


def nominal_windows(seconds: float) -> int:
    n = int(round(seconds * 1000 / SAMPLE_MS))
    return max(0, (n - W) // STRIDE + 1)


def read_index(path: Path | None) -> dict[str, dict]:
    if path is None:
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {r["file"].split("/", 1)[1]: r for r in csv.DictReader(f)}


def _interpolate(rows: list[dict], max_packets: int) -> tuple[list[dict], int]:
    """Fills lost runs of 1..max_packets packets inside one connection with
    linearly interpolated rows (model columns only); other gaps untouched."""
    if max_packets <= 0:
        return rows, 0
    out, added, prev = [], 0, None
    for r in rows:
        m = r["missing_before"]
        if (prev is not None and 0 < m <= max_packets and r["conn_session"] == prev["conn_session"]):
            n = m * SAMPLES_PER_PACKET
            gap = r["unix_ms"] - prev["unix_ms"]
            if abs(gap - (n + 1) * SAMPLE_MS) <= SAMPLE_MS / 2:
                for k in range(1, n + 1):
                    a = k / (n + 1)
                    new = dict(prev)
                    new["unix_ms"] = prev["unix_ms"] + k * gap / (n + 1)
                    new["missing_before"] = 0
                    new["interpolated"] = True
                    for c in FSR_COLS + IMU_COLS:
                        x, y = prev[c], r[c]
                        new[c] = None if x is None or y is None else x + a * (y - x)
                    out.append(new)
                added += n
                r = dict(r)
                r["missing_before"] = 0
        out.append(r)
        prev = r
    return out, added


def _gate_rows(rows: list[dict]) -> list[dict]:
    """Rows for the walking-gate/rules replay: a blank FSR cell adds 0 to the
    summed load (only valid channels count); a blank IMU cell is the 0 the
    app received."""
    out = []
    for r in rows:
        g = dict(r)
        for c in FSR_COLS + IMU_COLS:
            if g[c] is None:
                g[c] = 0.0
        out.append(g)
    return out


def load_subject(session_dir: Path, baselines: dict, index: dict, trim_s: float = 3.0,
                 restore: bool = True, interp_packets: int = 0) -> Subject2:
    session_dir = Path(session_dir)
    session = lc.load_session(session_dir, verify=False)
    code = session.meta["subject"]["code"]
    kind = dataset.data_kind(session.meta)
    b = baselines["subjects"][code]
    base = np.full(len(CHANNELS), np.nan)
    for i, c in enumerate(CHANNELS):
        v = b["feet"][c[0]]["baseline"].get(c[2:])
        if v is not None:
            base[i] = v
    subj = Subject2(code, kind, b["label"], base)
    tol = float(MODEL_INPUT["pairing"]["toleranceMs"])
    max_step = SAMPLE_MS + tol
    t = rules_baseline.load_rule_thresholds()
    regions = rules_baseline.load_regions()
    split = [(c[0], c[2:]) for c in CHANNELS]
    for trial in session.trials:
        if trial.label == preprocess.CALIBRATION_LABEL:
            continue
        ix = index.get(f"{session_dir.name}/{trial.name}.csv")
        completed = (ix["completed_walk"] == "1") if ix else bool(trial.valid)
        dur = (trial.sidecar["endUnixMs"] - trial.sidecar["startUnixMs"]) / 1000
        if not completed:
            subj.excluded.append({"trial": trial.name, "label": trial.label, "reason": "incomplete attempt",
                                  "nominal": nominal_windows(dur)})
            continue
        if trial.label not in GAITS:
            raise ValueError(f"{trial.name}: unknown label {trial.label}")
        feet = {}
        added = 0
        for side in ("L", "R"):
            rows = trial.rows[side]
            if not restore:
                rows = [dict(r) for r in rows]
                for r in rows:
                    for k in range(6):
                        if r.get(f"fsr{k}_clipped") == 1:
                            r[f"fsr{k}_kpa"] = None
            rows, n = _interpolate(rows, interp_packets)
            added += n
            feet[side] = rows
        left = [r for r in feet["L"] if r["valid"] == 1]
        right = [r for r in feet["R"] if r["valid"] == 1]
        pairs = lc.pair_feet(left, right, tol)
        raw = np.asarray([[np.nan if (v := {"L": l, "R": r}[s][col]) is None else v for s, col in split]
                          for l, r in pairs], dtype=np.float64).reshape(len(pairs), len(CHANNELS))
        rows = raw - base
        left_ms = np.asarray([l["unix_ms"] for l, _ in pairs], dtype=np.float64)
        start = trial.sidecar["startUnixMs"] + trim_s * 1000
        end = trial.sidecar["endUnixMs"] - trim_s * 1000
        keep = (left_ms >= start) & (left_ms <= end)
        walking, rules = rules_baseline.evaluate(_gate_rows(feet["L"]), _gate_rows(feet["R"]),
                                                 left_ms.tolist(), t, regions)
        subj.trials.append(Trial2(
            trial.name, trial.label, GAITS.index(trial.label), (ix or {}).get("rotation", ""),
            rows, left_ms, dataset._runs(pairs, keep, max_step),
            dataset._runs(pairs, np.ones(len(pairs), dtype=bool), max_step),
            np.asarray(walking, dtype=bool), np.asarray(rules, dtype=np.int64),
            nominal_windows(dur), nominal_windows(max(0.0, dur - 2 * trim_s)), added))
    return subj


def load_subjects(session_dirs: list[Path], baselines_json: Path, index_csv: Path | None,
                  **kw) -> tuple[list[Subject2], str]:
    baselines = json.loads(Path(baselines_json).read_text(encoding="utf-8"))
    index = read_index(index_csv)
    subjects = [load_subject(d, baselines, index, **kw) for d in session_dirs]
    kinds = {s.kind for s in subjects}
    if len(kinds) != 1:
        raise ValueError(f"mixed data kinds {sorted(kinds)}")
    codes = [s.code for s in subjects]
    if len(set(codes)) != len(codes):
        raise ValueError("one session per subject")
    return sorted(subjects, key=lambda s: s.code), kinds.pop()


# --- Windows -------------------------------------------------------------------

@dataclass
class Windows:
    subject: np.ndarray
    trial: np.ndarray
    start: np.ndarray
    y: np.ndarray
    rules: np.ndarray
    masked: np.ndarray      # [n, 24] bool: channel has a NaN in the window

    def __len__(self) -> int:
        return len(self.y)


def _run_windows(tr: Trial2, run: np.ndarray, offset_of=None):
    """(start, run id) of every window inside the gap-free runs of [run]."""
    for run_id in np.unique(run[run >= 0]):
        idx = np.flatnonzero(run == run_id)
        first, n = idx[0], len(idx)
        off = offset_of(int(run_id)) if offset_of else 0
        for s in range(first + off, first + n - W + 1, STRIDE):
            yield s


def _nan_cum(tr: Trial2) -> np.ndarray:
    c = np.zeros((len(tr.rows) + 1, len(CHANNELS)), dtype=np.int64)
    c[1:] = np.cumsum(np.isnan(tr.rows), axis=0)
    return c


def window_masked(cum: np.ndarray, s: int) -> np.ndarray:
    return (cum[s + W] - cum[s]) > 0


def too_masked(masked: np.ndarray, max_masked: int) -> bool:
    return any(masked[FOOT_FSR[f]].sum() > max_masked for f in ("L", "R"))


def windows(subjects: list[Subject2], which: list[int], gate: bool = True, max_masked: int = 3,
            offsets: dict | None = None, keep_trial=None) -> Windows:
    """Windows of the subjects at [which]. offsets maps (subject, trial, run)
    to a start offset in [0, stride) (window shift). keep_trial(subject,
    trial) -> bool filters trials (the in-toeing sensitivity run)."""
    out = {k: [] for k in ("subject", "trial", "start", "y", "rules", "masked")}
    for si in which:
        for ti, tr in enumerate(subjects[si].trials):
            if keep_trial and not keep_trial(subjects[si], tr):
                continue
            cum = _nan_cum(tr)
            of = (lambda r, si=si, ti=ti: (offsets or {}).get((si, ti, r), 0))
            for s in _run_windows(tr, tr.run, of):
                m = window_masked(cum, s)
                if too_masked(m, max_masked):
                    continue
                if gate and not tr.walking[s + W - 1]:
                    continue
                out["subject"].append(si)
                out["trial"].append(ti)
                out["start"].append(s)
                out["y"].append(tr.y)
                out["rules"].append(tr.rules[s + W - 1])
                out["masked"].append(m)
    n = len(out["y"])
    return Windows(np.asarray(out["subject"], dtype=np.int64), np.asarray(out["trial"], dtype=np.int64),
                   np.asarray(out["start"], dtype=np.int64), np.asarray(out["y"], dtype=np.int64),
                   np.asarray(out["rules"], dtype=np.int64),
                   np.asarray(out["masked"], dtype=bool).reshape(n, len(CHANNELS)))


def exclusion_counts(subjects: list[Subject2], max_masked: int = 3) -> dict:
    """Per (subject, gait): windows left after each stage, and the masked
    window-channel counts (after the masked-window drop, before the gate),
    and the gate pass count."""
    out = {}
    for s in subjects:
        for g in GAITS:
            out[(s.code, g)] = {k: 0 for k in STAGES} | {"incomplete_nominal": 0,
                                                          "masked_cells": np.zeros(len(CHANNELS), dtype=np.int64)}
        for e in s.excluded:
            out[(s.code, e["label"])]["incomplete_nominal"] += e["nominal"]
        for tr in s.trials:
            c = out[(s.code, tr.label)]
            c["nominal"] += tr.nominal
            c["trim"] += tr.nominal_trimmed
            cum = _nan_cum(tr)
            for st in _run_windows(tr, tr.run):
                c["gaps"] += 1
                m = window_masked(cum, st)
                if too_masked(m, max_masked):
                    continue
                c["masked"] += 1
                c["masked_cells"] += m
                if tr.walking[st + W - 1]:
                    c["gate"] += 1
    return out


# --- Normalisation per fold ("ทางเอ" step 2, NaN-aware) ------------------------------

def fit_minmax(subjects: list[Subject2], which: list[int]) -> tuple[np.ndarray, np.ndarray, list[int]]:
    """nanmin / nanmax per channel over every row of the [which] subjects.
    A channel with no value at all (the absent right IMU) gets 0 / 1 and is
    listed; a constant channel gets max = min + 1."""
    rows = np.concatenate([subjects[i].minmax_rows() for i in which])
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            mins, maxs = np.nanmin(rows, axis=0), np.nanmax(rows, axis=0)
    empty = [i for i in range(len(CHANNELS)) if np.isnan(mins[i])]
    for i in empty:
        mins[i], maxs[i] = 0.0, 1.0
    for i in range(len(CHANNELS)):
        if not maxs[i] > mins[i]:
            maxs[i] = mins[i] + 1.0
    return mins, maxs, empty


def normalize(rows: np.ndarray, mins: np.ndarray, maxs: np.ndarray) -> np.ndarray:
    return ((rows - mins) / (maxs - mins)).astype(np.float32)


def neutral_values(normed: dict, which: list[int]) -> np.ndarray:
    """Median of the normalised valid values of the [which] subjects, per
    channel (0 for a channel with none)."""
    import warnings
    rows = np.concatenate([v for (si, _), v in normed.items() if si in which])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(rows.astype(np.float64), axis=0)
    return np.where(np.isnan(med), 0.0, med).astype(np.float32)


# --- Model inputs -------------------------------------------------------------------

# Relative pressure (ML-2 v2 candidate "v2_rel", user 2026-12-10). Per sample and
# foot: each valid FSR channel's baseline-subtracted kPa, floored at 0, over the
# sum of that foot's valid channels; a foot sum below REL_EPS_KPA gives 0. It is
# computed from the NORMALISED values by inverting the fold's min-max, which is
# exactly what the export wrapper can do from the app's [1,100,24] input.
REL_EPS_KPA = 1.0


def relative_pressure(x: np.ndarray, valid: np.ndarray, mins: np.ndarray, maxs: np.ndarray) -> np.ndarray:
    """x [n, W, 12] normalised FSR (FSR_IDX order, may hold NaN where masked),
    valid [n, 12] bool, mins/maxs [12] -> [n, W, 12] float32 relative pressure;
    masked channels are 0 (the caller fills them with their neutral value)."""
    kpa = x.astype(np.float32) * (maxs - mins).astype(np.float32) + mins.astype(np.float32)
    v = np.broadcast_to(valid[:, None, :], kpa.shape)
    pos = np.where(v, np.maximum(kpa, np.float32(0.0)), np.float32(0.0)).astype(np.float32)
    out = np.zeros_like(pos)
    for f in ("L", "R"):
        cols = [FSR_IDX.index(i) for i in FOOT_FSR[f]]
        tot = pos[:, :, cols].sum(axis=2, keepdims=True)
        safe = np.maximum(tot, np.float32(REL_EPS_KPA))
        out[:, :, cols] = pos[:, :, cols] / safe * (tot >= np.float32(REL_EPS_KPA))
    return out.astype(np.float32)


def rel_neutral(normed: dict, which: list[int], mins: np.ndarray, maxs: np.ndarray) -> np.ndarray:
    """Median relative pressure per FSR channel over the valid rows of the
    [which] subjects (each row: channels valid where not NaN)."""
    vals = []
    for (si, _), v in normed.items():
        if si not in which:
            continue
        x = v[:, FSR_IDX]
        valid = ~np.isnan(x)
        r = _rel_rowwise(x, valid, mins[FSR_IDX], maxs[FSR_IDX])  # each row's own valid channels
        vals.append(np.where(valid, r, np.nan))
    rows = np.concatenate(vals).astype(np.float64)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(rows, axis=0)
    return np.where(np.isnan(med), 0.0, med).astype(np.float32)


def _rel_rowwise(x: np.ndarray, valid: np.ndarray, mins: np.ndarray, maxs: np.ndarray) -> np.ndarray:
    """relative_pressure with a validity mask per ROW ([T, 12] in, [T, 12] out)."""
    kpa = x.astype(np.float32) * (maxs - mins).astype(np.float32) + mins.astype(np.float32)
    pos = np.where(valid, np.maximum(kpa, np.float32(0.0)), np.float32(0.0)).astype(np.float32)
    out = np.zeros_like(pos)
    for f in ("L", "R"):
        cols = [FSR_IDX.index(i) for i in FOOT_FSR[f]]
        tot = pos[:, cols].sum(axis=1, keepdims=True)
        out[:, cols] = pos[:, cols] / np.maximum(tot, np.float32(REL_EPS_KPA)) * (tot >= np.float32(REL_EPS_KPA))
    return out


@dataclass(frozen=True)
class InputSpec:
    """data channels (model order indexes), then (rel) one relative-pressure
    channel per FSR channel, then one validity mask per data channel.
    zero_data: the data (and relative) part is all zeros (the masks-only
    shortcut check). force_masked: channels masked in every window."""
    data: tuple[int, ...]
    zero_data: bool = False
    force_masked: tuple[int, ...] = ()
    rel: bool = False

    def __post_init__(self):
        if self.rel:
            assert list(self.data) == FSR_IDX, "relative pressure is defined for the 12 FSR channels only"

    @property
    def width(self) -> int:
        return (3 if self.rel else 2) * len(self.data)


def gather(w: Windows, normed: dict, neutral: np.ndarray, spec: InputSpec,
           rng: np.random.Generator | None = None, augment_fn=None,
           minmax: tuple[np.ndarray, np.ndarray] | None = None,
           neutral_rel: np.ndarray | None = None) -> np.ndarray:
    """[n, W, 2C] (or [n, W, 3C] with spec.rel) float32: the normalised data
    channels (augmented when [augment_fn]); with spec.rel, the relative
    pressure computed from the AUGMENTED values (as the export wrapper does);
    masked channels set to their neutral value AFTER augmentation; then the
    validity masks (1 valid, 0 masked)."""
    ch = list(spec.data)
    n = len(w)
    x = np.empty((n, W, len(ch)), dtype=np.float32)
    ar = np.arange(W)
    for k in range(n):
        x[k] = normed[(int(w.subject[k]), int(w.trial[k]))][w.start[k] + ar][:, ch]
    masked = w.masked[:, ch].copy()
    for c in spec.force_masked:
        masked[:, ch.index(c)] = True
    # Every unmasked channel is NaN-free by construction (masked = any NaN).
    assert not np.isnan(x[np.broadcast_to(~masked[:, None, :], x.shape)]).any()
    if augment_fn is not None:
        x = augment_fn(x, rng)
    rel = None
    if spec.rel:
        mins, maxs = minmax
        rel = relative_pressure(x, ~masked, mins[ch], maxs[ch])
        rfill = np.broadcast_to(masked[:, None, :], rel.shape)
        rel[rfill] = np.broadcast_to(neutral_rel[None, None, :], rel.shape)[rfill]
    fill = np.broadcast_to(masked[:, None, :], x.shape)
    x[fill] = np.broadcast_to(neutral[ch][None, None, :], x.shape)[fill]
    if spec.zero_data:
        x[:] = 0.0
        if rel is not None:
            rel[:] = 0.0
    # Augmentation never alters a masked channel: it is exactly neutral (or
    # zero), and nothing is NaN.
    assert np.isfinite(x).all()
    if not spec.zero_data:
        assert (x[fill] == np.broadcast_to(neutral[ch][None, None, :], x.shape)[fill]).all()
    valid = np.broadcast_to((~masked)[:, None, :].astype(np.float32), x.shape)
    if rel is not None:
        assert np.isfinite(rel).all()
        return np.concatenate([x, rel, valid], axis=2)
    return np.concatenate([x, valid], axis=2)
