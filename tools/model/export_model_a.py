# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Model A: train the final 24-channel model and export it for the app (ML-1).

  uv run tools/model/export_model_a.py SESSIONS... --from-run RUN_DIR
  uv run tools/model/export_model_a.py SESSIONS... --epochs N

The final model trains on EVERY subject (LOSO already measured how well
this recipe generalises; user decision 2026-12-07, 4a): Min-Max over all
subjects' gait rows after their baselines ("ทางเอ"), no validation subject,
for a fixed number of epochs: --from-run takes the median best epoch of
that LOSO run's matching configuration (both channels, same filter and
augmentation), --epochs sets it by hand. Only the 24-channel model is
exported (the app's input is [1, 100, 24]).

Writes <out-root>/<KIND>-ml1-export-<time>/ (default out-root
~/smartinsole-data/models, never the repo; the files stay outside git
until the consent form and IRB are checked, mobile/CLAUDE.md):
  model_a.tflite      builtin ops only
  normalization.json  method "baseline-minmax", model_input.json version
  check.json          the committed capture fixture's first 100 rows
                      (shared/capture_fixture/schema3, TEST- data, never a
                      participant's), its calibration baseline, the window
                      preprocessed with this normalization.json, and this
                      model's outputs from Python TFLite: the app's
                      on-device check
  export.json         provenance: data kind, subjects, epochs, git commit
then runs verify_export.py on the folder.

The frozen app (1.0.0+9) does not load this model during the study: it
classifies with its rules. Putting the model on a phone needs a separate
post-study build (not decided).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import augment as aug_mod  # noqa: E402
import dataset  # noqa: E402
import model_a  # noqa: E402
import preprocess  # noqa: E402
import train_loso  # noqa: E402
import verify_export  # noqa: E402

ROOT = HERE.parents[1]
FIXTURE = ROOT / "shared" / "capture_fixture" / "schema3" / "expected.json"
FIXTURE_SESSION = ROOT / "shared" / "capture_fixture" / "schema3" / "TEST-010_20261110-090000"


def epochs_from_run(run_dir: Path, filt: str, augment: bool) -> tuple[int, str]:
    tag = f"{filt}_both_aug-{'on' if augment else 'off'}_seed-"
    best = []
    for d in sorted(run_dir.glob(tag + "*")):
        best += json.loads((d / "summary.json").read_text())["best_epochs"]
    if not best:
        raise SystemExit(f"{run_dir}: no {tag}* configuration")
    return max(1, int(round(float(np.median(best))))), f"median best epoch of {len(best)} folds in {run_dir.name}/{tag}*"


def fixture_check(model_input: dict) -> tuple[list, list]:
    """(rows, baseline) of the capture fixture, as make_dummy_model.py
    takes them: the first windowSamples rows and the per-foot median of
    the fixture's calibration rows (its synthetic IMU would fail the
    trial-00 rules, so not session_baseline)."""
    fixture = json.loads(FIXTURE.read_text())
    if fixture["channels"] != model_input["channels"]:
        raise SystemExit("capture fixture channels differ from model_input.json")
    rows = [[float(v) for v in r] for r in fixture["rows"][:model_input["windowSamples"]]]
    session = preprocess._load_capture().load_session(FIXTURE_SESSION)
    (trial,) = session.trials
    feet = {side: preprocess.foot_baseline([
        [r[c] for c in preprocess.foot_columns(model_input, side)]
        for r in trial.rows[side] if r["valid"] == 1]) for side in preprocess.SIDES}
    return rows, preprocess.model_baseline(feet["L"], feet["R"], model_input)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Export the final Model A (ML-1)")
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--out-root", type=Path, default=train_loso.DEFAULT_OUT)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--from-run", type=Path)
    g.add_argument("--epochs", type=int)
    ap.add_argument("--augment", default="on", choices=["on", "off"])
    ap.add_argument("--filter", default="walking", choices=["walking", "all"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--trim-s", type=float, default=3.0)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--rehearsal-baseline", action="store_true")
    a = ap.parse_args(argv)
    out_root = a.out_root.expanduser().resolve()
    if out_root == ROOT or ROOT in out_root.parents:
        raise SystemExit("exported models never go inside the repo")
    augment = a.augment == "on"
    if a.from_run:
        epochs, why = epochs_from_run(a.from_run.expanduser(), a.filter, augment)
    else:
        epochs, why = a.epochs, "set by hand (--epochs)"

    model_input = preprocess.load_json(preprocess.MODEL_INPUT)
    W, stride = model_input["windowSamples"], model_input["strideSamples"]
    sessions = train_loso.find_sessions(a.sessions)
    subjects, kind = dataset.load_subjects(sessions, model_input, a.trim_s, a.rehearsal_baseline)
    every = list(range(len(subjects)))
    ch = dataset.channel_indices("both", model_input)
    mins, maxs = dataset.fit_minmax(subjects, every)
    normed = {(si, ti): dataset.normalize(tr.rows, mins, maxs)
              for si, s in enumerate(subjects) for ti, tr in enumerate(s.trials)}

    print(f"[{kind}] {train_loso.banner(kind)}")
    print(f"training on {len(subjects)} subjects for {epochs} epochs ({why})")
    model_a.seed_everything(a.seed)
    rng = np.random.default_rng([a.seed, 999])
    model = model_a.build(W, len(ch))
    tm = model_a.trainable(model)
    t0 = time.time()
    for epoch in range(1, epochs + 1):
        offsets = None
        if augment:
            offsets = {(si, ti, int(r)): int(rng.integers(0, stride))
                       for si in every for ti, tr in enumerate(subjects[si].trials)
                       for r in np.unique(tr.run[tr.run >= 0])}
        w = dataset.windows(subjects, every, W, stride, offsets, filt=a.filter)
        x = dataset.gather(subjects, w, normed, W, ch)
        if augment:
            x = aug_mod.augment(x, rng)
        perm = rng.permutation(len(w.y))
        r = tm.fit(x[perm], w.y[perm], batch_size=a.batch, epochs=1, verbose=0, shuffle=False)
        print(f"  epoch {epoch}: loss {r.history['loss'][0]:.4f} acc {r.history['accuracy'][0]:.3f}")
    train_s = time.time() - t0
    tflite = model_a.to_tflite(model, W, len(ch))

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = out_root / f"{kind}-ml1-export-{stamp}"
    out.mkdir(parents=True)
    (out / "model_a.tflite").write_bytes(tflite)
    about = (f"[{kind}] Model A (ML-1), trained on {len(subjects)} subjects "
             f"({', '.join(s.code for s in subjects)}): min/max over their gait trials 01-05 "
             f"after each subject's baseline. Made by tools/model/export_model_a.py.")
    if kind != "STUDY":
        about += " " + train_loso.banner(kind)
    norm = preprocess.normalization_json(mins.tolist(), maxs.tolist(), model_input, about)
    (out / "normalization.json").write_text(json.dumps(norm, indent=2) + "\n")

    import tensorflow as tf
    rows, baseline = fixture_check(model_input)
    window = np.asarray(preprocess.apply(rows, baseline, norm["min"], norm["max"]), dtype=np.float32)
    interp = tf.lite.Interpreter(model_content=tflite)
    interp.allocate_tensors()
    probs, emb = verify_export.run(interp, window)
    (out / "check.json").write_text(json.dumps({
        "version": model_input["version"],
        "about": f"[{kind}] The capture fixture's first rows (shared/capture_fixture/schema3, "
                 "TEST- data), its calibration baseline, the window preprocessed with them and "
                 "this normalization.json (tools/model/preprocess.py), and this model's outputs "
                 f"from Python TFLite (tensorflow {tf.__version__}). The app's model check must "
                 "reproduce them.",
        "rows": rows, "baseline": baseline, "window": [[float(v) for v in r] for r in window],
        "gait_probs": [float(v) for v in probs], "gait_embedding": [float(v) for v in emb],
    }) + "\n")
    (out / "export.json").write_text(json.dumps({
        "kind": kind, "banner": train_loso.banner(kind), "git": train_loso.git_commit(),
        "subjects": [{"code": s.code, "baseline": s.baseline_source} for s in subjects],
        "sessions": [str(p) for p in sessions], "epochs": epochs, "epochs_from": why,
        "augment": augment, "filter": a.filter, "seed": a.seed, "trim_s": a.trim_s,
        "train_windows_last_epoch": int(len(w.y)), "train_seconds": round(train_s, 1),
        "parameters": int(model.count_params()), "tflite_bytes": len(tflite),
    }, indent=2) + "\n")

    problems, facts = verify_export.verify(out)
    print(f"{out}\n  {len(tflite)} bytes, {model.count_params()} parameters, trained in {train_s:.0f} s")
    for k in ("laptop_ms_median", "laptop_ms_max", "ops"):
        print(f"  {k}: {facts.get(k)}")
    for p in problems:
        print(f"  FAIL  {p}")
    print("  verify: PASS" if not problems else f"  verify: FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
