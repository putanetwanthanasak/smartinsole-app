"""Random FSR channel masking for ML-3 v3 (training windows only).

v3 = ML-2 v2_rel with v2's augmentation unchanged (augment.py: noise, gain,
time warp, window shift) plus this one addition (user decision
2026-12-10): during training, some FSR channels of a window are treated
exactly like a real masked channel, i.e. validity input 0, the training
neutral value as input, left out of the foot's relative-pressure sum. The
target is the study's main problem: dead or faulty sensors.

Rule, per training window and per foot, independently:
  with probability P the foot gets extra masks: k is drawn uniformly from
  1 .. (MAX_PER_FOOT - channels already masked on that foot), and k of the
  foot's still-valid FSR channels, chosen uniformly, are masked.
  A foot already at MAX_PER_FOOT gets none. No window is added or removed,
  so window counts (and participants) are unchanged.

Never applied to the inner-validation, held-out or holdout-test windows
(train_ml3.py passes it only when gathering training windows).
"""

from __future__ import annotations

import numpy as np

P = 0.5
MAX_PER_FOOT = 3


def random_fsr_mask(masked: np.ndarray, foot_cols: dict[str, list[int]], rng: np.random.Generator,
                    p: float = P, max_per_foot: int = MAX_PER_FOOT) -> np.ndarray:
    """[masked]: [n, C] bool over the gathered data channels. [foot_cols]:
    per foot, the column indexes of its FSR channels. Returns a new array
    with the extra masks; the input is not changed."""
    out = masked.copy()
    n = len(out)
    if n == 0:
        return out
    for side in sorted(foot_cols):
        cols = np.asarray(foot_cols[side], dtype=np.int64)
        sub = out[:, cols]
        room = max_per_foot - sub.sum(axis=1)
        pick = (rng.uniform(size=n) < p) & (room > 0)
        k = np.zeros(n, dtype=np.int64)
        if pick.any():
            k[pick] = rng.integers(1, room[pick] + 1)
        # Uniform choice among the still-valid channels: random keys, masked
        # channels pushed last, the k lowest keys are masked.
        keys = rng.uniform(size=sub.shape)
        keys[sub] = np.inf
        rank = np.argsort(np.argsort(keys, axis=1), axis=1)
        add = rank < k[:, None]
        out[:, cols] = sub | add
    return out


def selftest() -> bool:
    rng = np.random.default_rng(0)
    cols = {"L": list(range(6)), "R": list(range(6, 12))}
    base = np.zeros((20000, 12), dtype=bool)
    base[:5000, [0, 1]] = True          # L already has 2 masked
    base[5000:6000, 6:9] = True         # R already at 3
    m = random_fsr_mask(base, cols, rng)
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name)
        ok &= bool(cond)
    check("input unchanged", not base[:5000, 2:].any() and base[:5000, :2].all())
    check("existing masks kept", (m | ~base).all())
    check("never more than 3 per foot", (m[:, :6].sum(1) <= 3).all() and (m[:, 6:].sum(1) <= 3).all())
    check("a full foot gets none", (m[5000:6000, 6:12].sum(1) == 3).all())
    extra = m[6000:, :6].sum(1)
    frac = np.mean(extra > 0)
    check(f"about P of feet get masks ({frac:.3f})", abs(frac - P) < 0.02)
    ks = np.bincount(extra[extra > 0], minlength=4)[1:]
    check(f"k uniform in 1..3 ({ks.tolist()})", ks.min() > 0.9 * ks.max() * 0.9)
    per_ch = m[6000:, :6].mean(0)
    check(f"channels chosen uniformly ({np.round(per_ch, 3).tolist()})", per_ch.max() - per_ch.min() < 0.02)
    m2 = random_fsr_mask(base, cols, np.random.default_rng(0))
    check("seeded: same result", (m == m2).all())
    check("p = 0 changes nothing", (random_fsr_mask(base, cols, rng, p=0.0) == base).all())
    return ok


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
