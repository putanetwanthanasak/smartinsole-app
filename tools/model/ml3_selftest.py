# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3", "scipy<1.17", "matplotlib<3.11"]
# ///
"""ML-3 selftest on SYNTHETIC sessions only (never study data).

  uv run --offline tools/model/ml3_selftest.py --synthetic ~/smartinsole-data/synthetic \\
      --baselines SYN_BASELINES.json --tmp SCRATCH_DIR

Checks:
  1. dataset_v3 at W 100 / stride 50 without random masking gives exactly
     dataset_v2's windows and inputs (with v2's augmentation, same seed).
  2. train_ml3.train_model (v2_rel_ref: W 100, masking off) gives exactly
     train_ml2.train_model's weights and validation history (2 epochs).
  3. W 200 and 250: input shapes, a model builds and trains one epoch.
  4. Random masking: training inputs never exceed 3 masked FSR per foot;
     masked channels hold the neutral value, validity 0, neutral relative
     pressure; inputs gathered without the hook (validation / test) equal
     the windows' own masks.
  5. Trial votes: majority with a tie, mean probability.
  6. Guard: at the dev stage a session coded SI-999 (a synthetic session
     copied and recoded) is refused before loading; the dev config loads.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

OK = True


def check(name: str, cond) -> None:
    global OK
    print(("PASS " if cond else "FAIL ") + name, flush=True)
    OK &= bool(cond)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", type=Path, required=True)
    ap.add_argument("--baselines", type=Path, required=True)
    ap.add_argument("--tmp", type=Path, required=True, help="scratch folder outside the repo")
    a = ap.parse_args(argv)
    import train_ml2 as t2
    import train_ml3 as t3
    import augment
    import augment_v3
    import dataset_v2 as dv2
    import dataset_v3 as dv3
    t2._tf(4)

    data = {"clean_v2": str(a.synthetic), "baselines": str(a.baselines), "index": None}
    cfg = t3.config_template("dev")
    subjects, kind = t2.load(cfg, data)
    check(f"synthetic data loads ({kind}, {len(subjects)} subjects)", kind == "SYNTHETIC")
    spec = t2.input_spec(cfg, "v2_rel_ref")
    keep = t2.keep_trial_fn(cfg, "v2_rel_ref")
    S = len(subjects)
    train, val = list(range(2, S)), 1

    # 1. windows and inputs at W 100
    w2 = dv2.windows(subjects, train, False, 3, keep_trial=keep)
    w3 = dv3.windows(subjects, train, 100, 50, False, 3, keep_trial=keep)
    same = all(np.array_equal(getattr(w2, k), getattr(w3, k)) for k in ("subject", "trial", "start", "y", "masked"))
    check(f"W 100 windows equal dataset_v2's ({len(w2)})", same)
    mins, maxs, _ = dv2.fit_minmax(subjects, train + [val])
    normed = {(si, ti): dv2.normalize(tr.rows, mins, maxs) for si, s in enumerate(subjects)
              for ti, tr in enumerate(s.trials)}
    neutral = dv2.neutral_values(normed, train + [val])
    nrel = dv2.rel_neutral(normed, train + [val], mins, maxs)
    x2 = dv2.gather(w2, normed, neutral, spec, np.random.default_rng(7), augment.augment, (mins, maxs), nrel)
    x3 = dv3.gather(w3, normed, neutral, spec, 100, np.random.default_rng(7), augment.augment, None,
                    (mins, maxs), nrel)
    check("W 100 inputs (with v2 augmentation) equal dataset_v2's bit for bit", np.array_equal(x2, x3))

    # 2. training equivalence, two epochs, one fold
    c2 = json.loads(json.dumps(t2.COMMON))
    c2["variants"] = {"v2_rel": dict(t2.CANDIDATES["v2_rel"])}
    c2["model"]["max_epochs"] = 2
    c3 = t3.config_template("dev")
    c3["model"]["max_epochs"] = 2
    m2, h2, b2, _ = t2.train_model(c2, subjects, train, val, t2.input_spec(c2, "v2_rel"), False,
                                   t2.keep_trial_fn(c2, "v2_rel"), [1, 0])
    m3, h3, b3, _ = t3.train_model(c3, "v2_rel_ref", subjects, train, val, spec, False, keep, [1, 0])
    wsame = all(np.array_equal(p, q) for p, q in zip(m2.get_weights(), m3.get_weights()))
    check("train_ml3 (v2_rel_ref) equals train_ml2 (v2_rel): weights", wsame)
    check("... and history", [h["val_loss"] for h in h2] == [h["val_loss"] for h in h3] and b2 == b3)

    # 3. longer windows
    for v in ("v3_w4", "v3_w5"):
        W, stride = t3.win(c3, v)
        c1 = json.loads(json.dumps(c3))
        c1["model"]["max_epochs"] = 1
        sp = t2.input_spec(c1, v)
        m, h, b, nrm = t3.train_model(c1, v, subjects, train, val, sp, False, t2.keep_trial_fn(c1, v), [1, 0])
        wt = dv3.windows(subjects, [0], W, stride, False, 3, keep_trial=t2.keep_trial_fn(c1, v))
        xt = t3.gather_fold(wt, nrm, sp, W)
        pr = t2.predict(m, xt)
        check(f"{v}: window {W}, stride {stride}, input {xt.shape[1:]}, {len(wt)} test windows, probs sum 1",
              xt.shape[1:] == (W, 36) and np.allclose(pr.sum(1), 1, atol=1e-5))

    # 4. random masking invariants
    rng = np.random.default_rng(3)
    cols = dv3.foot_cols(spec)
    rm = c3["random_fsr_mask"]
    seen = {}

    def hook(mk, r):
        out = augment_v3.random_fsr_mask(mk, cols, r, rm["p"], rm["max_masked_fsr_per_foot"])
        seen["before"], seen["after"] = mk, out
        return out
    xm = dv3.gather(w3, normed, neutral, spec, 100, rng, augment.augment, hook, (mins, maxs), nrel)
    valid = xm[:, 0, 24:36] > 0.5
    mk = ~valid
    check("training masks = the hook's output", np.array_equal(mk, seen["after"]))
    check(f"random masks added ({int(seen['after'].sum() - seen['before'].sum())} cells)",
          seen["after"].sum() > seen["before"].sum())
    check("never more than 3 masked FSR per foot", (mk[:, :6].sum(1) <= 3).all() and (mk[:, 6:].sum(1) <= 3).all())
    fill = np.broadcast_to(mk[:, None, :], (len(xm), 100, 12))
    check("masked channels hold the neutral value", np.array_equal(
        xm[:, :, :12][fill], np.broadcast_to(neutral[list(spec.data)][None, None, :], fill.shape)[fill]))
    check("masked relative pressure holds its neutral value", np.array_equal(
        xm[:, :, 12:24][fill], np.broadcast_to(nrel[None, None, :], fill.shape)[fill]))
    xv = dv3.gather(w3, normed, neutral, spec, 100, None, None, None, (mins, maxs), nrel)
    check("no hook (validation / test): masks are the windows' own", np.array_equal(xv[:, 0, 24:36] < 0.5,
                                                                                    w3.masked[:, list(spec.data)]))

    # 5. trial votes
    subj = np.array([0, 0, 0, 0, 1, 1])
    tri = np.array([0, 0, 0, 0, 2, 2])
    y = np.array([1, 1, 1, 1, 3, 3])
    probs = np.array([[0, .9, .1, 0, 0], [0, .2, .8, 0, 0], [0, .6, .4, 0, 0], [0, .1, .9, 0, 0],
                      [0, 0, 0, .4, .6], [0, 0, 0, .9, .1]], dtype=float)
    tv = t3.trial_votes(subj, tri, y, probs)
    check("trial votes: a 2-2 tie goes to the higher mean probability; mean-probability vote",
          tv["majority"].tolist() == [2, 3] and tv["mean_prob"].tolist() == [2, 3] and tv["y"].tolist() == [1, 3])

    # 6. guard and dev config
    tmp = Path(a.tmp)
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    dev = t3.freeze("dev", tmp / "dev.json")
    cfg_l, dig = t3.load_config(tmp / "dev.json")
    check("dev config freezes and loads", dig == dev["sha256"] and cfg_l["stage"] == "dev")
    fake = tmp / "data"
    fake.mkdir()
    src = sorted(Path(a.synthetic).glob("SYN-001_*"))[0]
    shutil.copytree(src, fake / src.name)
    shutil.copytree(src, fake / src.name.replace("SYN-001", "SI-999"))
    d = tmp / "data.json"
    d.write_text(json.dumps({"clean_v2": str(fake), "baselines": str(a.baselines), "index": None}))
    try:
        t3.main(["prep", "--config", str(tmp / "dev.json"), "--data", str(d), "--out-root", str(tmp / "out")])
        refused = False
    except SystemExit as e:
        refused = "outside the development set" in str(e)
    check("dev prep refuses a session coded SI-999 before loading", refused)
    print("selftest: " + ("PASS" if OK else "FAIL"))
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
