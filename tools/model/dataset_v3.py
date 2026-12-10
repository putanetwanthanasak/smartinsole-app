"""ML-3 v3 windows and inputs: dataset_v2 with the window length as a
parameter and the random FSR masking hook (augment_v3).

dataset_v2 (frozen by ML-2 v2) fixes the window at model_input.json's 100
samples (2 s) through module constants. v3 (user decision 2026-12-10) also
tries 4 s (200) and 5 s (250) windows on the development data, stride half
the window (50 % overlap, as v2). The functions below are copies of
dataset_v2's `_run_windows`, `window_masked`, `windows`, `exclusion_counts`
and `gather` with `W` / `stride` passed in; every other piece (loading,
baselines, normalisation, neutral values, relative pressure, InputSpec) is
dataset_v2's own. With W = 100, stride = 50 and no random masking they give
exactly dataset_v2's windows and inputs (selftest).
"""

from __future__ import annotations

import numpy as np

import dataset_v2 as dv2
from dataset_v2 import CHANNELS, FOOT_FSR, STAGES, GAITS, Windows, InputSpec  # noqa: F401

WINDOWS = {"2s": 100, "4s": 200, "5s": 250}


def _run_windows(tr, run: np.ndarray, W: int, stride: int, offset_of=None):
    for run_id in np.unique(run[run >= 0]):
        idx = np.flatnonzero(run == run_id)
        first, n = idx[0], len(idx)
        off = offset_of(int(run_id)) if offset_of else 0
        for s in range(first + off, first + n - W + 1, stride):
            yield s


def window_masked(cum: np.ndarray, s: int, W: int) -> np.ndarray:
    return (cum[s + W] - cum[s]) > 0


def windows(subjects, which: list[int], W: int, stride: int, gate: bool = True, max_masked: int = 3,
            offsets: dict | None = None, keep_trial=None) -> Windows:
    out = {k: [] for k in ("subject", "trial", "start", "y", "rules", "masked")}
    for si in which:
        for ti, tr in enumerate(subjects[si].trials):
            if keep_trial and not keep_trial(subjects[si], tr):
                continue
            cum = dv2._nan_cum(tr)
            of = (lambda r, si=si, ti=ti: (offsets or {}).get((si, ti, r), 0))
            for s in _run_windows(tr, tr.run, W, stride, of):
                m = window_masked(cum, s, W)
                if dv2.too_masked(m, max_masked):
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


def window_counts(subjects, W: int, stride: int, max_masked: int = 3, keep_trial=None) -> dict:
    """Per (subject, gait): gap-free windows and windows after the > 3 rule."""
    out = {}
    for s in subjects:
        for g in GAITS:
            out[(s.code, g)] = {"gaps": 0, "masked": 0}
        for tr in s.trials:
            if keep_trial and not keep_trial(s, tr):
                continue
            c = out[(s.code, tr.label)]
            cum = dv2._nan_cum(tr)
            for st in _run_windows(tr, tr.run, W, stride):
                c["gaps"] += 1
                if not dv2.too_masked(window_masked(cum, st, W), max_masked):
                    c["masked"] += 1
    return out


def foot_cols(spec: InputSpec) -> dict[str, list[int]]:
    """Per foot, the columns of the gathered data channels that are its FSR."""
    ch = list(spec.data)
    return {f: [ch.index(i) for i in FOOT_FSR[f] if i in ch] for f in ("L", "R")}


def gather(w: Windows, normed: dict, neutral: np.ndarray, spec: InputSpec, W: int,
           rng: np.random.Generator | None = None, augment_fn=None, mask_fn=None,
           minmax: tuple[np.ndarray, np.ndarray] | None = None,
           neutral_rel: np.ndarray | None = None) -> np.ndarray:
    """dataset_v2.gather with window length W and, for training windows only,
    [mask_fn(masked, rng) -> masked] (augment_v3.random_fsr_mask): applied
    after augment_fn and BEFORE relative pressure and the neutral fill, so a
    random mask is handled exactly as a real one."""
    ch = list(spec.data)
    n = len(w)
    x = np.empty((n, W, len(ch)), dtype=np.float32)
    ar = np.arange(W)
    for k in range(n):
        x[k] = normed[(int(w.subject[k]), int(w.trial[k]))][w.start[k] + ar][:, ch]
    masked = w.masked[:, ch].copy()
    for c in spec.force_masked:
        masked[:, ch.index(c)] = True
    assert not np.isnan(x[np.broadcast_to(~masked[:, None, :], x.shape)]).any()
    if augment_fn is not None:
        x = augment_fn(x, rng)
    if mask_fn is not None:
        masked = mask_fn(masked, rng)
    rel = None
    if spec.rel:
        mins, maxs = minmax
        rel = dv2.relative_pressure(x, ~masked, mins[ch], maxs[ch])
        rfill = np.broadcast_to(masked[:, None, :], rel.shape)
        rel[rfill] = np.broadcast_to(neutral_rel[None, None, :], rel.shape)[rfill]
    fill = np.broadcast_to(masked[:, None, :], x.shape)
    x[fill] = np.broadcast_to(neutral[ch][None, None, :], x.shape)[fill]
    if spec.zero_data:
        x[:] = 0.0
        if rel is not None:
            rel[:] = 0.0
    assert np.isfinite(x).all()
    if not spec.zero_data:
        assert (x[fill] == np.broadcast_to(neutral[ch][None, None, :], x.shape)[fill]).all()
    valid = np.broadcast_to((~masked)[:, None, :].astype(np.float32), x.shape)
    if rel is not None:
        assert np.isfinite(rel).all()
        return np.concatenate([x, rel, valid], axis=2)
    return np.concatenate([x, valid], axis=2)
