#!/usr/bin/env python3
"""The app's rule-based gait classifier, replayed offline (ML-1).

The baseline Model A is compared against: what the frozen app (1.0.0+9)
shows on the Gait tab when no model is loaded. A port of

  mobile/lib/rules/walking_gate.dart     (preprocess.WalkingGate, reused)
  mobile/lib/rules/step_detector.dart    StepDetector
  mobile/lib/rules/alert_engine.dart     _FootRules: gate + steps per foot,
                                         reset on a new connection or lost
                                         packets; walkingRecently
  mobile/lib/gait/gait_estimator.dart    the walk list (newest
                                         gait.ruleSteps steps, cleared after
                                         a pause longer than maxStanceMs);
                                         a stride classifies only while both
                                         feet walk
  mobile/lib/gait/rule_based_classifier.dart   the rules themselves

with every value from shared/thresholds.json as shipped (the app is
frozen; its gait.* keys are provisional and were never tuned). The rules
never say rotated_foot (six FSR cannot tell how the foot is turned), and
they say nothing until each foot has gait.ruleSteps steps in the current
walk.

Checked by --selftest against cases transcribed from the app's
test/rules/step_detector_test.dart and test/gait/rule_based_classifier_test.dart.
Standard library only.

  python3 tools/model/rules_baseline.py --selftest
"""

from __future__ import annotations

import bisect
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import preprocess  # noqa: E402

ROOT = HERE.parents[1]
GAITS = ["normal", "antalgic", "toe_walking", "heel_walking", "rotated_foot"]  # §7.2
NO_RESULT = -1
FSR_COLUMNS = preprocess.FSR_COLUMNS
ACCEL_COLUMNS = preprocess.ACCEL_COLUMNS


def load_rule_thresholds(path: Path = preprocess.THRESHOLDS) -> dict:
    t = preprocess.load_json(path)
    return {
        "contactKpa": t["steps"]["contactKpa"], "minStanceMs": t["steps"]["minStanceMs"],
        "maxStanceMs": t["steps"]["maxStanceMs"], "mergeGapMs": t["steps"]["mergeGapMs"],
        "walkingWindowMs": t["motion"]["walkingWindowMs"],
        "walkingAccelG": t["motion"]["walkingAccelG"],
        "ruleSteps": t["gait"]["ruleSteps"], "toeHeelPtiPct": t["gait"]["toeHeelPtiPct"],
        "heelForefootPtiPct": t["gait"]["heelForefootPtiPct"],
        "stanceAsymmetryPct": t["gait"]["stanceAsymmetryPct"],
    }


def load_regions(path: Path = ROOT / "shared" / "sensor_layout.json") -> list[str]:
    """Each FSR zone's region in channel order (forefoot / lateral / heel)."""
    sites = sorted(preprocess.load_json(path)["sites"], key=lambda s: s["index"])
    return [s["region"] for s in sites]


@dataclass
class Step:
    start_ms: float
    end_ms: float
    peak_kpa: list[float]
    pti_kpa_ms: list[float]

    @property
    def duration_ms(self) -> float:
        return self.end_ms - self.start_ms


class StepDetector:
    """mobile/lib/rules/step_detector.dart, line for line."""

    def __init__(self, contact_kpa: float, min_stance_ms: int, max_stance_ms: int,
                 merge_gap_ms: int):
        self.contact_kpa = contact_kpa
        self.min_stance_ms = min_stance_ms
        self.max_stance_ms = max_stance_ms
        self.merge_gap_ms = merge_gap_ms
        self._in_stance = False
        self._start_ms = 0.0
        self._prev_ms = 0.0
        self._prev_kpa: list[float] = []
        self._peaks: list[float] = []
        self._pti: list[float] = []
        self._walked = False
        self._end_ms: float | None = None
        self._end_peaks: list[float] = []
        self._end_pti: list[float] = []
        self._end_walked = False

    def add(self, unix_ms: float, kpa: list[float], walking: bool) -> Step | None:
        total = 0.0
        for k in kpa:
            total += k
        loaded = total > self.contact_kpa
        done = None
        end = self._end_ms
        if end is not None and unix_ms - end >= self.merge_gap_ms:
            done = self._finish()
        if not self._in_stance:
            if not loaded:
                return done
            self._in_stance = True
            self._start_ms = unix_ms
            self._peaks = list(kpa)
            self._pti = [0.0] * len(kpa)
            self._walked = walking
            self._prev_ms = unix_ms
            self._prev_kpa = kpa
            return done
        dt = unix_ms - self._prev_ms
        for c in range(min(len(kpa), len(self._pti))):
            self._pti[c] += (self._prev_kpa[c] + kpa[c]) * 0.5 * dt
            if kpa[c] > self._peaks[c]:
                self._peaks[c] = kpa[c]
        self._walked = self._walked or walking
        self._prev_ms = unix_ms
        self._prev_kpa = kpa
        if loaded:
            self._end_ms = None
            return done
        if self._end_ms is not None:
            return done
        self._end_ms = unix_ms
        self._end_peaks = list(self._peaks)
        self._end_pti = list(self._pti)
        self._end_walked = self._walked
        return self._finish() if self.merge_gap_ms <= 0 else done

    def _finish(self) -> Step | None:
        end = self._end_ms
        self._end_ms = None
        self._in_stance = False
        duration = end - self._start_ms
        if not self._end_walked or duration < self.min_stance_ms or duration > self.max_stance_ms:
            return None
        return Step(self._start_ms, end, self._end_peaks, self._end_pti)

    def reset(self) -> None:
        self._in_stance = False
        self._end_ms = None


def pai_percent(left: float, right: float) -> float:
    """|L - R| / ((L + R) / 2) x 100 (contract §8.2; asymmetry.dart)."""
    return abs(left - right) * 100 / ((left + right) * 0.5)


def classify(left: list[Step], right: list[Step], t: dict, regions: list[str]) -> int:
    """rule_based_classifier.dart classifyNow: a GAITS index, or NO_RESULT."""
    n = t["ruleSteps"]
    if len(left) < n or len(right) < n:
        return NO_RESULT
    left, right = left[-n:], right[-n:]
    whole = heel = forefoot = 0.0
    for step in left + right:
        for c in range(min(len(step.pti_kpa_ms), len(regions))):
            v = step.pti_kpa_ms[c]
            whole += v
            if regions[c] == "heel":
                heel += v
            elif regions[c] == "forefoot":
                forefoot += v
    if whole <= 0:
        return NO_RESULT
    if heel * 100 / whole < t["toeHeelPtiPct"]:
        return GAITS.index("toe_walking")
    if forefoot * 100 / whole < t["heelForefootPtiPct"]:
        return GAITS.index("heel_walking")
    mean_l = sum(s.duration_ms for s in left) / len(left)
    mean_r = sum(s.duration_ms for s in right) / len(right)
    if pai_percent(mean_l, mean_r) > t["stanceAsymmetryPct"]:
        return GAITS.index("antalgic")
    return GAITS.index("normal")


@dataclass
class FootReplay:
    """One foot of a trial run through the engine's per-foot rules: the
    times of its samples and, in order, each step with the time of the
    sample that completed it (or a None step: a new connection, which
    forgets the latest step)."""
    sample_ms: list[float] = field(default_factory=list)
    events: list[tuple[float, Step | None]] = field(default_factory=list)


def replay_foot(rows: list[dict], t: dict) -> FootReplay:
    """Feeds one foot's capture rows (all of them, as the app saw them) to
    the walking gate and the step detector, resetting both as _FootRules
    does on a new connection or lost packets."""
    out = FootReplay()
    gate = preprocess.WalkingGate(t["walkingWindowMs"], t["walkingAccelG"])
    det = StepDetector(t["contactKpa"], t["minStanceMs"], t["maxStanceMs"], t["mergeGapMs"])
    session = None
    for r in rows:
        if r["conn_session"] != session:
            if session is not None:
                out.events.append((r["unix_ms"], None))
            session = r["conn_session"]
            gate = preprocess.WalkingGate(t["walkingWindowMs"], t["walkingAccelG"])
            det.reset()
        elif r["missing_before"] > 0:
            gate = preprocess.WalkingGate(t["walkingWindowMs"], t["walkingAccelG"])
            det.reset()
        walking = gate.add(r["unix_ms"], [r[c] for c in ACCEL_COLUMNS])
        step = det.add(r["unix_ms"], [r[c] for c in FSR_COLUMNS], walking)
        out.sample_ms.append(r["unix_ms"])
        if step is not None:
            out.events.append((r["unix_ms"], step))
    return out


class _FootState:
    def __init__(self, replay: FootReplay, t: dict):
        self.r = replay
        self.t = t
        self.next = 0
        self.walk: list[Step] = []
        self.latest: Step | None = None

    def advance(self, now: float) -> None:
        ev = self.r.events
        while self.next < len(ev) and ev[self.next][0] <= now:
            step = ev[self.next][1]
            self.next += 1
            if step is None:
                self.latest = None
                continue
            self.latest = step
            if self.walk and step.start_ms - self.walk[-1].end_ms > self.t["maxStanceMs"]:
                self.walk.clear()
            self.walk.append(step)
            if len(self.walk) > self.t["ruleSteps"]:
                self.walk.pop(0)

    def walking_recently(self, now: float) -> bool:
        k = bisect.bisect_right(self.r.sample_ms, now)
        if self.latest is None or k == 0:
            return False
        return self.r.sample_ms[k - 1] - self.latest.end_ms <= self.t["maxStanceMs"]


def evaluate(left_rows: list[dict], right_rows: list[dict], query_ms: list[float],
             t: dict | None = None, regions: list[str] | None = None
             ) -> tuple[list[bool], list[int]]:
    """At each query time (ascending unix ms, the window's last left
    sample): (both feet walking, the rules' class or NO_RESULT). The class
    is NO_RESULT whenever the feet are not both walking, as the estimator
    shows nothing then."""
    t = t or load_rule_thresholds()
    regions = regions or load_regions()
    feet = [_FootState(replay_foot(left_rows, t), t), _FootState(replay_foot(right_rows, t), t)]
    walking, classes = [], []
    last = -float("inf")
    for q in query_ms:
        if q < last:
            raise ValueError("query times must be ascending")
        last = q
        for f in feet:
            f.advance(q)
        both = all(f.walking_recently(q) for f in feet)
        walking.append(both)
        classes.append(classify(feet[0].walk, feet[1].walk, t, regions) if both else NO_RESULT)
    return walking, classes


# --- Self-test: cases transcribed from the app's Dart tests -------------------

def selftest() -> bool:
    ok = True

    def expect(cond: bool, what: str):
        nonlocal ok
        print(("ok    " if cond else "FAIL  ") + what)
        ok = ok and cond

    t = load_rule_thresholds()
    regions = load_regions()
    expect(regions == ["forefoot"] * 4 + ["lateral", "heel"], "zone regions (v1.7)")

    def det(merge=None):
        return StepDetector(t["contactKpa"], t["minStanceMs"], t["maxStanceMs"],
                            t["mergeGapMs"] if merge is None else merge)
    pad = t["mergeGapMs"] // 20

    def stance(d, n, kpa, walking=True, start=0.0):
        out = None
        for i in range(n + pad + 1):
            s = d.add(start + i * 20, kpa if i < n else [0.0] * len(kpa), walking)
            if s is not None:
                out = s
        return out

    # step_detector_test.dart
    s = stance(det(), 63, [0, 64, 0, 0, 0, 32])
    expect(s is not None and s.duration_ms == 1260 and s.peak_kpa == [0, 64, 0, 0, 0, 32]
           and s.pti_kpa_ms[1] == 80000 and s.pti_kpa_ms[5] == 40000,
           "walking stance: duration, peaks, PTI")
    expect(stance(det(), 63, [0, 64, 0, 0, 0, 0], walking=False) is None, "standing is not a step")
    d, out = det(), None
    for i in range(30 + pad + 1):
        r = d.add(i * 20.0, [50, 0, 0, 0, 0, 0] if i < 30 else [0] * 6, i == 0)
        out = out or r
    expect(out is not None, "gate on at one sample is enough")
    heel = [0, 0, 0, 0, 0, 60]
    expect(stance(det(), 13, heel) is not None and stance(det(), 12, heel) is None,
           "minStanceMs 250: 260 ms yes, 240 ms no")
    expect(stance(det(), 125, heel) is not None and stance(det(), 126, heel) is None,
           "maxStanceMs 2500: 2500 ms yes, 2520 ms no")
    at = t["contactKpa"]
    expect(stance(det(), 30, [at, 0, 0, 0, 0, 0]) is None
           and stance(det(), 30, [at + 0.5, 0, 0, 0, 0, 0]) is not None,
           "contact is above contactKpa")
    d = det()
    for i in range(20):
        d.add(i * 20.0, heel, True)
    d.reset()
    expect(d.add(400, [0] * 6, True) is None, "reset drops a stance in progress")

    def feed(d, parts):
        loaded = [on for on, n in parts for _ in range(n)]
        out = []
        for i, on in enumerate(loaded):
            r = d.add(i * 20.0, heel if on else [0] * 6, True)
            if r is not None:
                out.append((r, i * 20.0))
        return out
    dip = t["mergeGapMs"] // 20 - 1
    st = feed(det(), [(True, 8), (False, dip), (True, 15), (False, pad + 1)])
    expect(len(st) == 1 and st[0][0].start_ms == 0
           and st[0][0].duration_ms == (8 + dip + 15) * 20, "a short dip is part of the stance")
    st = feed(det(), [(True, 15), (False, pad), (True, 15), (False, pad + 1)])
    expect(len(st) == 2 and st[0][0].duration_ms == 300 and st[1][0].start_ms == (15 + pad) * 20,
           "a gap of mergeGapMs is a swing: two steps")
    st = feed(det(), [(True, 30), (False, pad * 3)])
    expect(len(st) == 1 and st[0][0].end_ms == 600 and st[0][1] - st[0][0].end_ms == t["mergeGapMs"],
           "the step comes mergeGapMs after its end")
    a = feed(det(0), [(True, 30), (False, 1)])[0][0]
    b = feed(det(), [(True, 30), (False, pad + 1)])[0][0]
    expect((a.start_ms, a.end_ms, a.peak_kpa, a.pti_kpa_ms) == (b.start_ms, b.end_ms, b.peak_kpa, b.pti_kpa_ms),
           "a step that waits out the window keeps its figures at its end")

    # rule_based_classifier_test.dart
    n = t["ruleSteps"]

    def steps(pti=(10,) * 6, duration=600.0, count=n):
        return [Step(1000.0 * (i + 1) - duration, 1000.0 * (i + 1), [50.0] * 6,
                     [v * 1000 for v in pti]) for i in range(count)]

    def cls(left, right):
        return classify(left, right, t, regions)
    expect(cls(steps(count=n - 1), steps()) == NO_RESULT
           and cls(steps(), steps(count=n - 1)) == NO_RESULT, "too few steps: no result")
    expect(cls(steps(), steps()) == 0, "even load: normal")

    def heel_for(pct):
        return 50 * pct / (100 - pct)
    below, at_ = heel_for(t["toeHeelPtiPct"] - 0.5), heel_for(t["toeHeelPtiPct"])
    expect(cls(steps([10] * 5 + [below]), steps([10] * 5 + [below])) == 2
           and cls(steps([10] * 5 + [at_]), steps([10] * 5 + [at_])) == 0,
           "toe walking: heel share below gait.toeHeelPtiPct")
    expect(cls(steps([10, 10, 10, 10, 60, 0]), steps([10, 10, 10, 10, 60, 0])) == 2,
           "a loaded lateral midfoot is not heel")

    def fore_for(pct):
        return 35 * pct / (100 - pct) / 4
    below, at_ = fore_for(t["heelForefootPtiPct"] - 0.5), fore_for(t["heelForefootPtiPct"])
    expect(cls(steps([below] * 4 + [10, 25]), steps([below] * 4 + [10, 25])) == 3
           and cls(steps([at_] * 4 + [10, 25]), steps([at_] * 4 + [10, 25])) == 0,
           "heel walking: forefoot share below gait.heelForefootPtiPct")

    def short_for(pct):
        return 600 * (200 - pct) / (200 + pct)
    expect(cls(steps(), steps(duration=short_for(t["stanceAsymmetryPct"] + 1))) == 1
           and cls(steps(), steps(duration=short_for(t["stanceAsymmetryPct"] - 0.1))) == 0,
           "antalgic: stance PAI above gait.stanceAsymmetryPct")
    expect(cls(steps([10, 10, 10, 10, 10, 0]) + steps(), steps()) == 0,
           "only the newest ruleSteps steps count")
    expect(all(cls(steps(p), steps(p)) != 4 for p in ([30, 5, 5, 30, 20, 10], [5, 30, 30, 5, 20, 10])),
           "never rotated_foot")

    # The replay: a steady synthetic walk is walking, and stops being so
    # maxStanceMs after the last step.
    def walk_rows(n_samples, period=50, stance=30, offset=0.0, session=1):
        rows = []
        for i in range(n_samples):
            on = (i % period) < stance
            rows.append({"unix_ms": offset + i * 20.0, "conn_session": session, "missing_before": 0,
                         **{c: (0.0 if not on else (60.0 if c == "fsr5_kpa" else 20.0))
                            for c in FSR_COLUMNS},
                         "accel_x_g": 0.0, "accel_y_g": 0.0,
                         "accel_z_g": 1.0 if on else 1.6})
        return rows
    left = walk_rows(1000)
    right = walk_rows(1000, offset=3.0)
    q = [left[k]["unix_ms"] for k in (100, 400, 999)]
    walking, classes = evaluate(left, right, q, t, regions)
    expect(walking == [True, True, True] and classes[1] == 0, "replay: steady walk is walking, normal")
    still = left + [{**left[-1], "unix_ms": left[-1]["unix_ms"] + 20 * (k + 1), "accel_z_g": 1.0,
                     **{c: 20.0 for c in FSR_COLUMNS}} for k in range(200)]
    end = still[-1]["unix_ms"]
    walking, _ = evaluate(still, right, [end], t, regions)
    expect(walking == [False], "replay: standing after the walk stops 'walking'")
    print("PASS" if ok else "FAIL")
    return ok


def main(argv: list[str]) -> int:
    if argv == ["--selftest"]:
        return 0 if selftest() else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
