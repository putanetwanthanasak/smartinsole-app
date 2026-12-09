# /// script
# requires-python = "==3.12.*"
# dependencies = ["tensorflow-cpu==2.20.*", "numpy<2.3"]
# ///
"""Checks an exported Model A folder the way the app would load it (ML-1).

  uv run tools/model/verify_export.py DIR [--imu-invariant]
  uv run tools/model/verify_export.py --selftest

--imu-invariant (ML-2): also checks that the 12 IMU inputs cannot change
the outputs (the pressure-only model behind a fixed IMU-zeroing layer).

DIR holds model_a.tflite, normalization.json and check.json. A Python
mirror of the app's checks (the app itself is frozen at 1.0.0+9 and never
loads a trained model during the study):

  normalization.json   mobile/lib/gait/model_spec.dart Normalization.parse:
                       version = model_input.json's (3), method
                       "baseline-minmax", the 24 channels in model order,
                       min/max of that length, every max above its min
  model_a.tflite       mobile/lib/gait/tflite_classifier.dart _checkShapes:
                       one input [1, 100, 24] float32; exactly two float32
                       outputs, one [1, 5] and one [1, 32]; plus what the
                       app cannot check at runtime: builtin ops only (no
                       Flex / custom ops; the app bundles no Flex delegate)
                       and the contract §7.5 size limit (10 MB)
  check.json           the app's on-device check (Researcher › Diagnostics ›
                       "Gait model"): the rows preprocessed with its
                       baseline and normalization.json must give its window
                       (tolerance 1e-6, gait_timing.dart), and the model on
                       that window its gait_probs / gait_embedding (1e-4)

Also reports the Python TFLite inference time (a laptop figure, not the
phone's; §7.5 asks <= 100 ms on a mid-range phone; the S8A dummy took
3.1 ms median on the Note 10).

--selftest: the committed dummy (mobile/assets/models_dummy/, which the
app accepted in S8A) must pass, and tampered copies of it must fail.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np  # noqa: E402
import tensorflow as tf  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import preprocess  # noqa: E402

ROOT = HERE.parents[1]
DUMMY = ROOT / "mobile" / "assets" / "models_dummy"
MAX_BYTES = 10 * 1024 * 1024
WINDOW_TOL = 1e-6   # mobile/lib/gait/gait_timing.dart checkWindowTolerance
OUTPUT_TOL = 1e-4   # checkOutputTolerance
CLASSES, EMBEDDING = 5, 32


def check_normalization(norm: dict, spec: dict) -> list[str]:
    p = []
    if norm.get("version") != spec["version"]:
        p.append(f"normalization.json version is {norm.get('version')}, model_input.json {spec['version']}")
    if norm.get("method") != preprocess.METHOD:
        p.append(f"normalization.json method is {norm.get('method')}, the app does {preprocess.METHOD}")
    ch = norm.get("channels", [])
    if ch != spec["channels"]:
        p.append("normalization.json channels differ from model_input.json (count or order)")
    mins, maxs = norm.get("min", []), norm.get("max", [])
    if len(mins) != len(ch) or len(maxs) != len(ch):
        p.append("normalization.json min/max length differs from its channels")
    else:
        for c, lo, hi in zip(ch, mins, maxs):
            if not hi > lo:
                p.append(f"normalization.json max of {c} is {hi}; it must be above its min {lo}")
    return p


def model_ops(content: bytes) -> list[str]:
    """The ops in the file, from an interpreter without the default
    (XNNPACK) delegate, which would otherwise show as a DELEGATE node; a
    Flex op would not even resolve here."""
    interp = tf.lite.Interpreter(
        model_content=content,
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
    interp.allocate_tensors()
    return sorted({d["op_name"] for d in interp._get_ops_details()})  # noqa: SLF001


def check_tflite(content: bytes, spec: dict) -> tuple[list[str], tf.lite.Interpreter | None]:
    p = []
    if len(content) > MAX_BYTES:
        p.append(f"model_a.tflite is {len(content)} bytes, over the 10 MB limit (§7.5)")
    try:
        interp = tf.lite.Interpreter(model_content=content)
        interp.allocate_tensors()
    except Exception as e:  # noqa: BLE001
        return p + [f"model_a.tflite could not be loaded: {e}"], None
    ins = interp.get_input_details()
    want_in = [1, spec["windowSamples"], len(spec["channels"])]
    if len(ins) != 1:
        p.append(f"model has {len(ins)} inputs, expected 1")
    elif list(ins[0]["shape"]) != want_in or ins[0]["dtype"] != np.float32:
        p.append(f"input is {list(ins[0]['shape'])} {ins[0]['dtype']}, expected {want_in} float32")
    outs = interp.get_output_details()
    shapes = [list(o["shape"]) for o in outs]
    ok = (len(outs) == 2 and all(o["dtype"] == np.float32 for o in outs)
          and shapes.count([1, CLASSES]) == 1 and shapes.count([1, EMBEDDING]) == 1)
    if not ok:
        p.append(f"outputs are {shapes}, expected [[1, 5], [1, 32]] float32")
    odd = sorted(o for o in model_ops(content) if o.startswith("Flex") or o in ("CUSTOM", "DELEGATE"))
    if odd:
        p.append(f"non-builtin ops {odd} (the app bundles no Flex delegate)")
    return p, interp


def run(interp: tf.lite.Interpreter, window: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    inp = interp.get_input_details()[0]
    interp.set_tensor(inp["index"], window[np.newaxis].astype(np.float32))
    interp.invoke()
    out = {}
    for d in interp.get_output_details():
        out[d["shape"][-1]] = interp.get_tensor(d["index"])[0]
    return out[CLASSES], out[EMBEDDING]


def verify(folder: Path, quiet: bool = False) -> tuple[list[str], dict]:
    """(problems, facts) for an export folder; no problems = the app's
    loader and on-device check would accept it."""
    spec = preprocess.load_json(preprocess.MODEL_INPUT)
    problems, facts = [], {}
    for f in ("model_a.tflite", "normalization.json", "check.json"):
        if not (folder / f).exists():
            problems.append(f"{f} missing")
    if problems:
        return problems, facts
    norm = json.loads((folder / "normalization.json").read_text())
    check = json.loads((folder / "check.json").read_text())
    content = (folder / "model_a.tflite").read_bytes()
    problems += check_normalization(norm, spec)
    p, interp = check_tflite(content, spec)
    problems += p
    facts["bytes"] = len(content)
    if interp is None or problems:
        return problems, facts
    # The on-device check: preprocess the rows as the app does.
    window = np.asarray(preprocess.apply(check["rows"], check["baseline"], norm["min"], norm["max"]),
                        dtype=np.float32)
    want = np.asarray(check["window"], dtype=np.float32)
    # The app's _maxDiff: a length mismatch is an infinite difference (no
    # numpy broadcasting).
    dw = float(np.max(np.abs(window - want))) if want.shape == window.shape else float("inf")
    if dw > WINDOW_TOL:
        problems.append(f"check.json window differs by {dw} (> {WINDOW_TOL})")
    probs, emb = run(interp, window)
    def max_diff(got: np.ndarray, want: list) -> float:
        w = np.asarray(want, dtype=np.float64)
        return float(np.max(np.abs(got - w))) if w.shape == got.shape else float("inf")
    dp = max_diff(probs, check["gait_probs"])
    de = max_diff(emb, check["gait_embedding"])
    if dp > OUTPUT_TOL or de > OUTPUT_TOL:
        problems.append(f"check.json outputs differ by {max(dp, de)} (> {OUTPUT_TOL})")
    if abs(float(np.sum(probs)) - 1) > 1e-4:
        problems.append(f"gait_probs sum to {np.sum(probs)}, not 1")
    times = []
    for _ in range(300):
        t0 = time.perf_counter()
        run(interp, window)
        times.append((time.perf_counter() - t0) * 1000)
    facts.update({"window_diff": dw, "output_diff": max(dp, de),
                  "laptop_ms_median": float(np.median(times)), "laptop_ms_max": float(np.max(times)),
                  "ops": model_ops(content)})
    return problems, facts


def imu_invariance(content: bytes, spec: dict, n: int = 50, seed: int = 0) -> tuple[list[str], float]:
    """ML-2's deployable model must ignore the 12 IMU inputs: windows whose
    FSR channels are fixed and whose IMU channels are replaced (random,
    zeros, +-1e6, a constant) must give bit-identical outputs. Returns
    (problems, the largest output difference seen)."""
    interp = tf.lite.Interpreter(model_content=content)
    interp.allocate_tensors()
    names = spec["channels"]
    imu = [i for i, c in enumerate(names) if "_fsr" not in c]
    rng = np.random.default_rng(seed)
    worst = 0.0
    for _ in range(n):
        base = rng.uniform(-0.5, 1.5, (spec["windowSamples"], len(names))).astype(np.float32)
        p0, e0 = run(interp, base)
        for variant in ("random", "zeros", "huge", "constant"):
            x = base.copy()
            if variant == "random":
                x[:, imu] = rng.normal(0, 50, (len(x), len(imu)))
            elif variant == "zeros":
                x[:, imu] = 0
            elif variant == "huge":
                x[:, imu] = rng.choice([-1e6, 1e6], (len(x), len(imu)))
            else:
                x[:, imu] = 0.5
            p1, e1 = run(interp, x)
            worst = max(worst, float(np.max(np.abs(p1 - p0))), float(np.max(np.abs(e1 - e0))))
    return ([] if worst == 0.0 else [f"IMU inputs change the outputs (max difference {worst})"]), worst


def selftest() -> bool:
    ok = True

    def expect(cond: bool, what: str):
        nonlocal ok
        print(("ok    " if cond else "FAIL  ") + what)
        ok = ok and cond

    problems, facts = verify(DUMMY)
    expect(not problems, f"the S8A dummy passes ({facts.get('bytes')} bytes) {problems}")

    def tampered(edit) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for f in DUMMY.iterdir():
                if f.is_file():
                    shutil.copy(f, d / f.name)
            edit(d)
            return verify(d)[0]

    def norm_edit(fn):
        def e(d: Path):
            n = json.loads((d / "normalization.json").read_text())
            fn(n)
            (d / "normalization.json").write_text(json.dumps(n))
        return e
    expect(any("version" in p for p in tampered(norm_edit(lambda n: n.update(version=2)))),
           "an older normalization.json version is refused")
    expect(any("method" in p for p in tampered(norm_edit(lambda n: n.update(method="zscore")))),
           "a z-score method is refused")
    expect(any("channels" in p for p in tampered(norm_edit(
        lambda n: n.update(channels=n["channels"][1:2] + n["channels"][:1] + n["channels"][2:])))),
           "swapped channels are refused")
    expect(any("above its min" in p for p in tampered(norm_edit(
        lambda n: n["max"].__setitem__(3, n["min"][3])))), "a max not above its min is refused")
    expect(any("window differs" in p for p in tampered(norm_edit(
        lambda n: n["max"].__setitem__(0, n["max"][0] * 2)))), "another min/max fails the check window")

    def short_check(d: Path):
        c = json.loads((d / "check.json").read_text())
        c["window"] = c["window"][:1]
        c["gait_probs"] = c["gait_probs"][:1]
        (d / "check.json").write_text(json.dumps(c))
    expect(any("window differs" in p for p in tampered(short_check)),
           "a check.json of the wrong length fails (no broadcasting)")

    def drop(d: Path):
        (d / "check.json").unlink()
    expect(any("check.json missing" in p for p in tampered(drop)), "a missing check.json is reported")
    leak, worst = imu_invariance((DUMMY / "model_a.tflite").read_bytes(),
                                 preprocess.load_json(preprocess.MODEL_INPUT), n=3)
    expect(bool(leak) and worst > 0, f"a model that reads the IMU fails the invariance check ({worst:.3g})")
    print("PASS" if ok else "FAIL")
    return ok


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        return 0 if selftest() else 1
    imu_check = "--imu-invariant" in argv
    argv = [a for a in argv if a != "--imu-invariant"]
    if len(argv) != 1:
        print(__doc__)
        return 2
    problems, facts = verify(Path(argv[0]).expanduser())
    if imu_check and not problems:
        p, worst = imu_invariance((Path(argv[0]).expanduser() / "model_a.tflite").read_bytes(),
                                  preprocess.load_json(preprocess.MODEL_INPUT))
        problems += p
        facts["imu_invariance_max_diff"] = worst
    for k, v in facts.items():
        print(f"{k}: {v}")
    for p in problems:
        print(f"FAIL  {p}")
    print("PASS: the app's loader and on-device check would accept this folder" if not problems
          else f"FAIL ({len(problems)})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
