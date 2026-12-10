"""Model A: the CNN-LSTM gait classifier (ML-1), and its TFLite export.

DATA-CONTRACT v1.7 §7.1/§7.2: input [1, 100, 24] float32 (the app's
model); outputs gait_probs [1, 5] (softmax, §7.2 class order) and
gait_embedding [1, 32] (the layer before softmax, Model B's future input).
The ablation models (pressure only, IMU only) have 12 input channels and
are never exported.

Architecture (single branch, small enough for the phone; §7.5 limits:
.tflite <= 10 MB, inference <= 100 ms on a mid-range phone):

  window [100, C]
  Conv1D 32, kernel 5, ReLU   local shape of each sensor's curve (~0.1 s)
  MaxPool 2                   50 steps
  Conv1D 64, kernel 5, ReLU   combinations across sensors
  MaxPool 2                   25 steps
  LSTM 64 (unrolled)          order in time: heel -> toe roll, L vs R
  Dropout 0.3                 (training only)
  Dense 32, ReLU              gait_embedding
  Dense 5, softmax            gait_probs

The LSTM is unrolled because a looped Keras 3 LSTM needs TensorList ops,
which are not TFLite builtins; the app bundles no Flex delegate
(make_dummy_model.py found this in S8A).
"""

from __future__ import annotations

import os
import tempfile

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
# oneDNN's reordered float sums make CPU runs differ in the last bits:
# off, so a seed reproduces a run exactly.
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import tensorflow as tf  # noqa: E402

CLASSES = 5
EMBEDDING = 32


def seed_everything(seed: int) -> None:
    tf.keras.utils.set_random_seed(seed)  # Python, numpy and TF
    tf.config.experimental.enable_op_determinism()


def build(window: int, channels: int, batch_size: int | None = None) -> tf.keras.Model:
    """The model with both outputs. Layer names are fixed so weights move
    between a training build (batch None) and the export build (batch 1)."""
    x_in = tf.keras.Input(shape=(window, channels), batch_size=batch_size, name="window")
    x = tf.keras.layers.Conv1D(32, 5, padding="same", activation="relu", name="conv1")(x_in)
    x = tf.keras.layers.MaxPooling1D(2, name="pool1")(x)
    x = tf.keras.layers.Conv1D(64, 5, padding="same", activation="relu", name="conv2")(x)
    x = tf.keras.layers.MaxPooling1D(2, name="pool2")(x)
    x = tf.keras.layers.LSTM(64, unroll=True, name="lstm")(x)
    x = tf.keras.layers.Dropout(0.3, name="dropout")(x)
    emb = tf.keras.layers.Dense(EMBEDDING, activation="relu", name="gait_embedding")(x)
    probs = tf.keras.layers.Dense(CLASSES, activation="softmax", name="gait_probs")(emb)
    return tf.keras.Model(x_in, {"gait_probs": probs, "gait_embedding": emb}, name="model_a")


def trainable(model: tf.keras.Model, learning_rate: float = 1e-3) -> tf.keras.Model:
    """A view of [model] with only gait_probs as output (shared layers),
    compiled for sparse labels."""
    m = tf.keras.Model(model.input, model.output["gait_probs"])
    m.compile(optimizer=tf.keras.optimizers.Adam(learning_rate),
              loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return m


def to_tflite(model: tf.keras.Model, window: int, channels: int) -> bytes:
    """Batch-1 copy of [model], converted with TFLite builtin ops only
    (through Keras's SavedModel export, which freezes the weights; see
    make_dummy_model.py)."""
    export = build(window, channels, batch_size=1)
    export.set_weights(model.get_weights())
    with tempfile.TemporaryDirectory() as tmp:
        export.export(tmp, verbose=False)
        converter = tf.lite.TFLiteConverter.from_saved_model(tmp)
        converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
        return converter.convert()
