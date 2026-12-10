# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Make the dummy Model A for the app's model slot (S8A).

The weights are untrained (fixed seed): the file only proves the slot, i.e.
that the app loads a model of the contract's shapes, feeds it the 24
channels in the order of shared/model_input_v4.json and the 12 FSR validity
masks after them (S13), preprocesses them as training does ("ทางเอ",
tools/model/preprocess.py: baseline subtracted, then Min-Max with
normalization.json; a masked FSR written as 0), and runs it fast enough. It
is never a gait result.

DATA-CONTRACT v1.7 §7.1/§7.2 (S13 v4): input [1, 100, 36] float32; outputs gait_probs
[1, 5] (softmax) and gait_embedding [1, 32] (the layer before softmax). The
model is converted with TFLite builtin ops only; the real model must be too
(the app bundles no Flex delegate).

Writes, in mobile/assets/models_dummy/:
  model_a.tflite      the dummy model
  normalization.json  method "baseline-minmax": per-channel min/max over the
                      capture fixture's rows after its baseline (the
                      fixture's calibration trial, per-foot median)
  check.json          the fixture's first 100 rows, that baseline, the
                      masks (one FSR masked), the preprocessed 36-wide
                      window, and this interpreter's outputs
                      for it (the app's on-device check compares against
                      these)

Run from the repo root:  uv run tools/model/make_dummy_model.py
"""

import json
import os
import pathlib
import tempfile

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np  # noqa: E402
import tensorflow as tf  # noqa: E402

import preprocess  # noqa: E402  (tools/model/preprocess.py, beside this file)

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODEL_INPUT = ROOT / "shared" / "model_input_v4.json"
FIXTURE = ROOT / "shared" / "capture_fixture" / "schema3" / "expected.json"
FIXTURE_SESSION = (ROOT / "shared" / "capture_fixture" / "schema3"
                   / "TEST-010_20261110-090000")
OUT = ROOT / "mobile" / "assets" / "models_dummy"
SEED = 20261025
CLASSES = 5
EMBEDDING = 32


def build_model(window: int, channels: int) -> tf.keras.Model:
    tf.keras.utils.set_random_seed(SEED)
    x_in = tf.keras.Input(shape=(window, channels), batch_size=1, name="window")
    x = tf.keras.layers.Conv1D(32, 5, padding="same", activation="relu")(x_in)
    x = tf.keras.layers.MaxPooling1D(2)(x)
    # Unrolled: a looped Keras 3 LSTM needs TensorList ops, which are not
    # TFLite builtins (the converter below refuses them).
    x = tf.keras.layers.LSTM(32, unroll=True)(x)
    emb = tf.keras.layers.Dense(EMBEDDING, activation="relu", name="gait_embedding")(x)
    probs = tf.keras.layers.Dense(CLASSES, activation="softmax", name="gait_probs")(emb)
    return tf.keras.Model(x_in, {"gait_probs": probs, "gait_embedding": emb})


def convert(model: tf.keras.Model) -> bytes:
    # Through Keras's own SavedModel export, which freezes the weights into
    # constants (a tf.function or tf.Module conversion of a Keras 3 model
    # keeps them as resource variables, and the interpreter then reads
    # uninitialised memory). The input shape, batch 1 included, comes from
    # the model's Input.
    with tempfile.TemporaryDirectory() as tmp:
        model.export(tmp)
        converter = tf.lite.TFLiteConverter.from_saved_model(tmp)
        # Builtins only: fail here rather than ship a model the app can't run.
        converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
        return converter.convert()


def main() -> None:
    spec = json.loads(MODEL_INPUT.read_text())
    names = spec["channels"]
    window = spec["windowSamples"]
    channels = len(names)

    fixture = json.loads(FIXTURE.read_text())
    if fixture["channels"] != names:
        raise SystemExit("capture fixture channels differ from model_input.json")
    rows = [[float(v) for v in r] for r in fixture["rows"]]
    if len(rows) < window:
        raise SystemExit(f"capture fixture has {len(rows)} rows, need {window}")

    # The reference preprocessing, so the dummy's files are what training
    # would ship. The fixture is one calibration trial: its own baseline,
    # the per-foot median of its valid rows. Dummy only: the fixture's
    # synthetic IMU breaks the trial-00 rules (S9-2), so session_baseline
    # would refuse it.
    preprocess.load_spec()
    session = preprocess._load_capture().load_session(FIXTURE_SESSION)
    (trial,) = session.trials
    feet = {side: preprocess.foot_baseline([
        [r[c] for c in preprocess.foot_columns(spec, side)]
        for r in trial.rows[side] if r["valid"] == 1]) for side in preprocess.SIDES}
    baseline = preprocess.model_baseline(feet["L"], feet["R"], spec)
    sub = preprocess.subtract(rows, baseline)
    mins = [min(r[c] for r in sub) for c in range(channels)]
    maxs = [max(r[c] for r in sub) for c in range(channels)]
    # Dummy only: a constant fixture channel gets a range of 1.
    maxs = [hi if hi > lo else lo + 1.0 for lo, hi in zip(mins, maxs)]

    masks = [1.0] * len(spec["validityChannels"])
    masks[2] = 0.0  # L fsr2: a masked channel is written as 0 (S13)
    width = channels + len(masks)
    tflite = convert(build_model(window, width))

    raw = rows[:window]
    norm24 = preprocess.apply(raw, baseline, mins, maxs)
    fsr = len(masks) // 2
    per_foot = channels // 2
    for k, m in enumerate(masks):
        if m == 0:
            c = (k // fsr) * per_foot + k % fsr
            for r in norm24:
                r[c] = 0.0
    norm = np.asarray([list(r) + masks for r in norm24], dtype=np.float32)

    interp = tf.lite.Interpreter(model_content=tflite)
    interp.allocate_tensors()
    (inp,) = interp.get_input_details()
    assert list(inp["shape"]) == [1, window, width], inp["shape"]
    interp.set_tensor(inp["index"], norm[np.newaxis])
    interp.invoke()
    outs = {}
    for d in interp.get_output_details():
        outs[tuple(int(v) for v in d["shape"])] = interp.get_tensor(d["index"])[0]
    probs = outs[(1, CLASSES)]
    emb = outs[(1, EMBEDDING)]

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model_a.tflite").write_bytes(tflite)
    (OUT / "normalization.json").write_text(
        json.dumps(
            # Must carry model_input.json's version (the app refuses another).
            preprocess.normalization_json(
                mins, maxs, spec,
                "DUMMY (S8A; 24 channels since S11, 28 in S8D-S10; baseline "
                "+ Min-Max since S9; input v4 with 12 masks since S13): min/max over shared/capture_fixture/"
                "schema3 rows after its calibration baseline, not a training "
                "set. Made by tools/model/make_dummy_model.py."),
            indent=2,
        )
        + "\n"
    )
    (OUT / "check.json").write_text(
        json.dumps(
            {
                "version": spec["version"],
                "about": "The capture fixture's first rows, the baseline, the "
                "masks, the window preprocessed with them and normalization.json "
                "(tools/model/preprocess.py), and the dummy's outputs from "
                f"Python TFLite (tensorflow {tf.__version__}). The app's model "
                "check must reproduce them.",
                "rows": raw,
                "baseline": baseline,
                "masks": masks,
                "window": [[float(v) for v in r] for r in norm],
                "gait_probs": [float(v) for v in probs],
                "gait_embedding": [float(v) for v in emb],
            }
        )
        + "\n"
    )
    print(f"model_a.tflite {len(tflite)} bytes; probs {np.round(probs, 4).tolist()}")


if __name__ == "__main__":
    main()
