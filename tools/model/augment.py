"""Training-fold augmentation for Model A (ML-1).

Applied ONLY to the windows of the training subjects of a fold, never to
the held-out subject and never to the inner validation subject, and only
when the run's --augment is on. It runs on the normalised windows (after
"ทางเอ"), so the Min-Max of a fold is fitted on real rows only.

Four kinds, each given to a window with probability 0.5:
  jitter      + Gaussian noise, sigma 0.03 (in normalised units: 3 % of a
              channel's training range): sensor noise
  scaling     x a factor per window and channel, N(1, 0.1): a heavier or
              lighter person, a sensor a little more or less sensitive
  time warp   the window's time axis stretched and squeezed smoothly
              (4 knots, N(1, 0.2)): walking a little faster or slower
  window shift  (in train_loso.py, not here) each epoch cuts the windows
              from a new random offset in [0, stride) of each run, so the
              model sees each step at different places in the window
"""

from __future__ import annotations

import numpy as np

P = 0.5
JITTER_SIGMA = 0.03
SCALE_SIGMA = 0.1
WARP_KNOTS = 4
WARP_SIGMA = 0.2


def jitter(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return x + rng.normal(0.0, JITTER_SIGMA, x.shape).astype(np.float32)


def scaling(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    f = rng.normal(1.0, SCALE_SIGMA, (x.shape[0], 1, x.shape[2])).astype(np.float32)
    return x * f


def time_warp(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Per window: a smooth random speed curve, integrated to new sample
    positions in [0, T-1], then linear interpolation (vectorised)."""
    n, steps, _ = x.shape
    knots = np.linspace(0, steps - 1, WARP_KNOTS + 2)
    speed = np.clip(rng.normal(1.0, WARP_SIGMA, (n, WARP_KNOTS + 2)), 0.3, None)
    grid = np.arange(steps, dtype=np.float64)
    curve = np.stack([np.interp(grid, knots, s) for s in speed])
    pos = np.cumsum(curve, axis=1)
    pos = (pos - pos[:, :1]) / (pos[:, -1:] - pos[:, :1]) * (steps - 1)
    i0 = np.clip(np.floor(pos).astype(np.int64), 0, steps - 2)
    frac = (pos - i0)[:, :, None].astype(np.float32)
    rows = np.arange(n)[:, None]
    return x[rows, i0] * (1 - frac) + x[rows, i0 + 1] * frac


def augment(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A new array: each window gets each kind with probability P."""
    out = x.copy()
    for fn in (time_warp, scaling, jitter):
        pick = rng.uniform(size=len(out)) < P
        if pick.any():
            out[pick] = fn(out[pick], rng)
    return out
