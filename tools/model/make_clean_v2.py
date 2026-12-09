#!/usr/bin/env python3
"""ML-2 step 2: build clean_v2 from a QC'd copy (clean_v1) and the RAW export.

clean_v2 = clean_v1 plus two scripted, documented changes, both driven by a
spec JSON kept with the data (it names subject codes, so it never lives in
the repo):

  a. MASK: whole-trial faulty FSR channels (all-zero, review_retained.csv)
     over the spec's ranges are blanked (_adc and _kpa) and flagged
     fsrK_masked = 1. A range is (side, channel, from [code, trial],
     to [code, trial or null = every trial]), inclusive, ordered by subject
     code then trial number, every attempt included.
  b. RESTORE: cells clean_v1 blanked with the spec's restore reason on the
     spec's channels (fsr5 heel ceiling: real loading clipped by the
     sensor) are copied back from RAW and flagged fsrK_clipped = 1. A
     restored cell must be blank in clean_v1 and inside a flagged range of
     that reason (file, side, connection, unix_ms); the restored count must
     equal the range's observations. MASK wins over RESTORE.

Every other clean_v1 blank stays blank. Output per session folder: trial
CSVs (clean_v1 columns + fsr{0..5}_clipped + fsr{0..5}_masked), the trial
sidecars from RAW with `columns` extended and a `clean_v2` provenance key,
and session.json from RAW (no manifest: load with verify=False). Top level:
CHANGES.csv, mask_table.md, spec.json (copy), provenance.json.

  python3 -I tools/model/make_clean_v2.py --spec <spec.json> --raw <raw> \\
      --clean-v1 <clean_v1> --out <clean_v2>
  python3 -I tools/model/make_clean_v2.py --selftest

Spec:
  {"restore": {"reason": "adc_at_or_near_observed_ceiling",
               "channels": ["fsr5"], "sides": ["L", "R"]},
   "mask": [{"side": "L", "channel": "fsr2", "from": ["SUBJ-006", 5],
             "to": ["SUBJ-010", null], "why": "..."}],
   "keep": [{"side": "R", "channel": "fsr5", "subject": "SUBJ-003",
             "trials": [5], "why": "..."}]}
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FSR = 6
SIDES = ("L", "R")
FLAG_COLUMNS = [f"fsr{k}_clipped" for k in range(FSR)] + [f"fsr{k}_masked" for k in range(FSR)]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@dataclass
class FileInfo:
    key: str            # <session>/<file>.csv
    subject: str
    trial: int
    attempt: int
    gait: str


@dataclass
class Spec:
    reason: str
    restore_channels: list[str]
    restore_sides: list[str]
    mask: list[dict]
    keep: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "Spec":
        d = json.loads(path.read_text(encoding="utf-8"))
        r = d["restore"]
        return cls(r["reason"], r["channels"], r["sides"], d["mask"], d.get("keep", []))

    def masked(self, side: str, channel: str, subject: str, trial: int) -> dict | None:
        for m in self.mask:
            if m["side"] != side or m["channel"] != channel:
                continue
            lo = (m["from"][0], m["from"][1] if m["from"][1] is not None else -1)
            hi = (m["to"][0], m["to"][1] if m["to"][1] is not None else math.inf)
            if lo <= (subject, trial) <= hi:
                return m
        return None

    def kept(self, side: str, channel: str, subject: str, trial: int) -> dict | None:
        for k in self.keep:
            if (k["side"], k["channel"], k["subject"]) == (side, channel, subject) and trial in k["trials"]:
                return k
        return None


def find_raw_root(raw: Path) -> Path:
    dirs = [p for p in raw.iterdir() if p.is_dir()]
    if any((p / "session.json").exists() for p in dirs):
        return raw
    if len(dirs) == 1:
        return find_raw_root(dirs[0])
    raise SystemExit(f"no session folders under {raw}")


def read_index(clean_v1: Path) -> dict[str, FileInfo]:
    out = {}
    with (clean_v1 / "index.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = row["file"].removeprefix("clean/")
            out[key] = FileInfo(key, row["subject"], int(row["trial"]), int(row["attempt"]), row["gait_label"])
    return out


def read_ranges(clean_v1: Path, reason: str) -> dict[str, list[dict]]:
    """flagged_ranges.csv rows of [reason], by <session>/<file>."""
    out = collections.defaultdict(list)
    with (clean_v1 / "qc" / "flagged_ranges.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["reason"] == reason:
                row["cols"] = row["columns_blanked"].split("|")
                row["hits"] = 0
                out[f"{row['session']}/{row['file']}"].append(row)
    return out


def read_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        return next(r), list(r)


class Changes:
    """CHANGES.csv rows aggregated by (file, side, channel, action, reason)."""

    def __init__(self):
        self.rows: dict[tuple, dict] = {}

    def add(self, key: str, side: str, channel: str, action: str, reason: str,
            t_s: float, kpa_raw: str):
        k = (key, side, channel, action, reason)
        e = self.rows.setdefault(k, {"rows": 0, "first_s": t_s, "last_s": t_s,
                                     "kpa_min": math.inf, "kpa_max": -math.inf, "kpa_blank": 0})
        e["rows"] += 1
        e["first_s"], e["last_s"] = min(e["first_s"], t_s), max(e["last_s"], t_s)
        if kpa_raw == "":
            e["kpa_blank"] += 1
        else:
            v = float(kpa_raw)
            e["kpa_min"], e["kpa_max"] = min(e["kpa_min"], v), max(e["kpa_max"], v)

    def write(self, path: Path):
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["session", "file", "side", "channel", "action", "reason", "rows",
                        "first_trial_s", "last_trial_s", "raw_kpa_min", "raw_kpa_max", "raw_kpa_blank"])
            for (key, side, ch, action, reason), e in sorted(self.rows.items()):
                s, fn = key.split("/")
                fmt = (lambda v: "" if math.isinf(v) else f"{v:.3f}")
                w.writerow([s, fn, side, ch, action, reason, e["rows"], f"{e['first_s']:.3f}",
                            f"{e['last_s']:.3f}", fmt(e["kpa_min"]), fmt(e["kpa_max"]), e["kpa_blank"]])

    def totals(self) -> collections.Counter:
        c = collections.Counter()
        for (_, side, ch, action, _), e in self.rows.items():
            c[(action, side, ch)] += e["rows"]
        return c


def build_file(info: FileInfo, raw_csv: Path, clean_csv: Path, sidecar: dict, spec: Spec,
               ranges: list[dict], changes: Changes) -> tuple[list[str], list[list[str]]]:
    rh, rrows = read_csv(raw_csv)
    ch, crows = read_csv(clean_csv)
    if rh != ch or len(rrows) != len(crows):
        raise SystemExit(f"{info.key}: raw and clean_v1 differ in header or rows (run verify_inputs.py)")
    col = {c: i for i, c in enumerate(ch)}
    start_ms = float(sidecar["startUnixMs"])
    masks = {(s, k): spec.masked(s, f"fsr{k}", info.subject, info.trial) for s in SIDES for k in range(FSR)}
    out = []
    for n, (rr, cr) in enumerate(zip(rrows, crows)):
        for c in ("unix_ms", "side", "seq", "i", "conn_session"):
            if rr[col[c]] != cr[col[c]]:
                raise SystemExit(f"{info.key} row {n + 2}: key column {c} differs")
        side = cr[col["side"]]
        t_ms = float(cr[col["unix_ms"]])
        t_s = (t_ms - start_ms) / 1000
        row = list(cr)
        clipped = [0] * FSR
        masked = [0] * FSR
        # b. restore from RAW
        if side in spec.restore_sides:
            for rg in ranges:
                if (rg["side"] != side or rg["connection"] != cr[col["conn_session"]]
                        or not float(rg["first_unix_ms"]) <= t_ms <= float(rg["last_unix_ms"])):
                    continue
                for chan in spec.restore_channels:
                    if f"{chan}_kpa" not in rg["cols"]:
                        continue
                    k = int(chan[3:])
                    for c in (f"{chan}_adc", f"{chan}_kpa"):
                        if row[col[c]] != "":
                            raise SystemExit(f"{info.key} row {n + 2}: {c} not blank in clean_v1 "
                                             f"inside a {spec.reason} range")
                        row[col[c]] = rr[col[c]]
                    clipped[k] = 1
                    rg["hits"] += 1
                    changes.add(info.key, side, chan, "restore", spec.reason, t_s, rr[col[f"{chan}_kpa"]])
        # a. mask (wins over restore)
        for k in range(FSR):
            m = masks[(side, k)]
            if m is None:
                continue
            if clipped[k]:
                clipped[k] = 0
                changes.add(info.key, side, f"fsr{k}", "restore_overridden_by_mask", spec.reason,
                            t_s, rr[col[f"fsr{k}_kpa"]])
            changes.add(info.key, side, f"fsr{k}", "mask", m.get("why", ""), t_s, rr[col[f"fsr{k}_kpa"]])
            row[col[f"fsr{k}_adc"]] = ""
            row[col[f"fsr{k}_kpa"]] = ""
            masked[k] = 1
        out.append(row + [str(v) for v in clipped + masked])
    for rg in ranges:
        if any(f"{c}_kpa" in rg["cols"] for c in spec.restore_channels) and rg["side"] in spec.restore_sides:
            if rg["hits"] != int(rg["observations"]):
                raise SystemExit(f"{info.key}: {spec.reason} range at {rg['first_unix_ms']} restored "
                                 f"{rg['hits']} rows, flagged_ranges says {rg['observations']}")
    return ch + FLAG_COLUMNS, out


def channel_stats(raw_csv: Path) -> dict[tuple[str, int], dict]:
    """Per (side, fsr k): rows, % ADC == 0, p99 ADC, max kPa, from RAW."""
    h, rows = read_csv(raw_csv)
    col = {c: i for i, c in enumerate(h)}
    vals = collections.defaultdict(list)
    kpa = collections.defaultdict(float)
    for r in rows:
        s = r[col["side"]]
        for k in range(FSR):
            a = r[col[f"fsr{k}_adc"]]
            if a != "":
                vals[(s, k)].append(int(a))
            v = r[col[f"fsr{k}_kpa"]]
            if v != "":
                kpa[(s, k)] = max(kpa[(s, k)], float(v))
    out = {}
    for key, v in vals.items():
        v.sort()
        out[key] = {"rows": len(v), "zero_pct": 100 * sum(1 for x in v if x == 0) / len(v),
                    "p99_adc": v[min(len(v) - 1, int(0.99 * len(v)))], "max_kpa": kpa[key]}
    return out


def mask_table(index: dict[str, FileInfo], raw_root: Path, clean_v1: Path, spec: Spec) -> list[str]:
    retained = set()
    with (clean_v1 / "qc" / "review_retained.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            retained.add((f"{row['session']}/{row['file']}", row["side"], row["channel"]))
    combos = sorted({(m["side"], m["channel"]) for m in spec.mask} | {(k["side"], k["channel"]) for k in spec.keep})
    subjects = set()
    for m in spec.mask:
        subjects |= {i.subject for i in index.values()
                     if m["from"][0] <= i.subject <= m["to"][0]}
    subjects |= {k["subject"] for k in spec.keep}
    # Also every subject with a review_retained entry, so nothing listed there is out of view.
    subjects |= {index[k].subject for (k, _, _) in retained if k in index}
    lines = ["| side | channel | file | gait | rows | ADC = 0 % | p99 ADC | max kPa | review_retained | action |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    stats_cache: dict[str, dict] = {}
    for side, chan in combos:
        k = int(chan[3:])
        for key in sorted(index, key=lambda x: (index[x].subject, index[x].trial, index[x].attempt)):
            info = index[key]
            if info.subject not in subjects:
                continue
            if key not in stats_cache:
                stats_cache[key] = channel_stats(raw_root / key)
            st = stats_cache[key].get((side, k), {"rows": 0, "zero_pct": float("nan"), "p99_adc": "", "max_kpa": float("nan")})
            m, kp = spec.masked(side, chan, info.subject, info.trial), spec.kept(side, chan, info.subject, info.trial)
            action = "**MASK**" if m else (f"keep: {kp['why']}" if kp else "–")
            lines.append(f"| {side} | {chan} | {key.split('/')[1].removesuffix('.csv')} | {info.gait} | {st['rows']} | "
                         f"{st['zero_pct']:.1f} | {st['p99_adc']} | {st['max_kpa']:.1f} | "
                         f"{'yes' if (key, side, chan) in retained else 'no'} | {action} |")
    return lines


def git_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def build(spec_path: Path, raw: Path, clean_v1: Path, out: Path) -> dict:
    out = out.resolve()
    if ROOT in out.parents or out == ROOT:
        raise SystemExit("refusing to write inside the repo")
    if out.exists():
        raise SystemExit(f"{out} exists: clean_v2 is built once into a new folder")
    spec = Spec.load(spec_path)
    raw_root = find_raw_root(raw)
    index = read_index(clean_v1)
    ranges = read_ranges(clean_v1, spec.reason)
    changes = Changes()
    out.mkdir(parents=True)
    for key in sorted(index):
        info = index[key]
        session, fname = key.split("/")
        sdir = out / session
        sdir.mkdir(exist_ok=True)
        if not (sdir / "session.json").exists():
            (sdir / "session.json").write_bytes((raw_root / session / "session.json").read_bytes())
        sidecar = json.loads((raw_root / session / fname).with_suffix(".json").read_text(encoding="utf-8"))
        header, rows = build_file(info, raw_root / key, clean_v1 / "clean" / key, sidecar, spec,
                                  ranges.get(key, []), changes)
        with (sdir / fname).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)
        if sidecar["columns"] + FLAG_COLUMNS != header:
            raise SystemExit(f"{key}: sidecar columns do not match the CSV")
        sidecar["columns"] = header
        sidecar["clean_v2"] = {"from": "clean_v1 + make_clean_v2.py", "spec_sha256": sha256(spec_path),
                               "flags": FLAG_COLUMNS}
        (sdir / fname).with_suffix(".json").write_text(json.dumps(sidecar, indent=2, ensure_ascii=False) + "\n",
                                                        encoding="utf-8")
    changes.write(out / "CHANGES.csv")
    (out / "spec.json").write_bytes(spec_path.read_bytes())
    table = mask_table(index, raw_root, clean_v1, spec)
    tot = changes.totals()
    summary = [f"- {a} {s} {c}: {n} rows" for (a, s, c), n in sorted(tot.items())]
    (out / "mask_table.md").write_text("\n".join(
        ["# clean_v2 mask table (interim N=10)", "",
         "Statistics from RAW. ADC = 0 % and p99 ADC over the side's rows of the file.", ""]
        + table + ["", "## Changes applied (CHANGES.csv totals)", ""] + summary) + "\n", encoding="utf-8")
    prov = {"script": "tools/model/make_clean_v2.py", "git": git_commit(),
            "spec_sha256": sha256(spec_path), "raw": str(raw_root), "clean_v1": str(clean_v1),
            "files": len(index), "changes_sha256": sha256(out / "CHANGES.csv"),
            "totals": {f"{a} {s} {c}": n for (a, s, c), n in sorted(tot.items())}}
    (out / "provenance.json").write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
    return prov


# --- selftest ------------------------------------------------------------------

def selftest() -> bool:
    ok = True

    def expect(cond, what):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS" if cond else "FAIL"), what)

    hdr = ["unix_ms", "side", "conn_session", "seq", "i"] + \
          [f"fsr{k}_adc" for k in range(FSR)] + [f"fsr{k}_kpa" for k in range(FSR)]

    def row(t, side, fsr5_adc="100", fsr5_kpa="50.0", fsr2="10", fsr3="30"):
        adc = ["1", "1", fsr2, fsr3, "1", fsr5_adc]
        kpa = ["1.0", "1.0", fsr2, fsr3, "1.0", fsr5_kpa]
        return [f"{t}.000", side, "1", str(t), "1"] + adc + kpa

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        raw = t / "raw"
        v1 = t / "v1"
        for sub, trial in (("SYN-001", 1), ("SYN-002", 1), ("SYN-003", 5)):
            session = f"{sub}_x"
            fname = f"{sub}_0{trial}_normal_a1.csv"
            (raw / session).mkdir(parents=True, exist_ok=True)
            (v1 / "clean" / session).mkdir(parents=True, exist_ok=True)
            (raw / session / "session.json").write_text("{}")
            (raw / session / fname.replace(".csv", ".json")).write_text(
                json.dumps({"startUnixMs": 0, "columns": hdr}))
            rr = [row(1000, "L", "4095", "300.0"), row(1020, "L", "4095", "300.0"),
                  row(1040, "L", fsr3="9999"), row(1000, "R", "4095", "533.1")]
            cr = [list(r) for r in rr]
            for r in cr[:2] + [cr[3]]:  # ceiling blanks
                r[hdr.index("fsr5_adc")] = r[hdr.index("fsr5_kpa")] = ""
            cr[2][hdr.index("fsr3_adc")] = cr[2][hdr.index("fsr3_kpa")] = ""  # another reason
            for base, rows in ((raw / session, rr), (v1 / "clean" / session, cr)):
                with (base / fname).open("w", newline="") as f:
                    csv.writer(f).writerows([hdr] + rows)
        (v1 / "qc").mkdir()
        with (v1 / "index.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["file", "subject", "trial", "attempt", "gait_label"])
            for sub, trial in (("SYN-001", 1), ("SYN-002", 1), ("SYN-003", 5)):
                w.writerow([f"clean/{sub}_x/{sub}_0{trial}_normal_a1.csv", sub, trial, 1, "normal"])
        with (v1 / "qc" / "flagged_ranges.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["session", "file", "side", "connection", "first_unix_ms", "last_unix_ms",
                        "columns_blanked", "reason", "observations"])
            for sub, trial in (("SYN-001", 1), ("SYN-002", 1), ("SYN-003", 5)):
                fn = f"{sub}_0{trial}_normal_a1.csv"
                w.writerow([f"{sub}_x", fn, "L", "1", "1000.000", "1020.000", "fsr5_adc|fsr5_kpa", "ceil", 2])
                w.writerow([f"{sub}_x", fn, "R", "1", "1000.000", "1000.000", "fsr5_adc|fsr5_kpa", "ceil", 1])
                w.writerow([f"{sub}_x", fn, "L", "1", "1040.000", "1040.000", "fsr3_adc|fsr3_kpa", "other", 1])
        with (v1 / "qc" / "review_retained.csv").open("w", newline="") as f:
            csv.writer(f).writerow(["session", "file", "side", "channel"])
        spec = t / "spec.json"
        spec.write_text(json.dumps({
            "restore": {"reason": "ceil", "channels": ["fsr5"], "sides": ["L", "R"]},
            "mask": [{"side": "L", "channel": "fsr2", "from": ["SYN-002", 1], "to": ["SYN-003", None], "why": "zero"},
                     {"side": "R", "channel": "fsr5", "from": ["SYN-002", 1], "to": ["SYN-003", 4], "why": "zero"}],
            "keep": [{"side": "R", "channel": "fsr5", "subject": "SYN-003", "trials": [5], "why": "plausible"}]}))
        out = t / "v2"
        build(spec, raw, v1, out)

        def load(sub, trial):
            h, rows = read_csv(out / f"{sub}_x" / f"{sub}_0{trial}_normal_a1.csv")
            return {c: i for i, c in enumerate(h)}, rows

        c, r1 = load("SYN-001", 1)
        expect(r1[0][c["fsr5_kpa"]] == "300.0" and r1[0][c["fsr5_clipped"]] == "1", "ceiling restored from RAW, clipped=1")
        expect(r1[2][c["fsr3_kpa"]] == "" and r1[2][c["fsr5_clipped"]] == "0", "a blank of another reason stays NaN")
        expect(r1[0][c["fsr2_masked"]] == "0" and r1[0][c["fsr2_kpa"]] == "10", "outside the range: not masked")
        c, r2 = load("SYN-002", 1)
        expect(all(r[c["fsr2_kpa"]] == "" and r[c["fsr2_masked"]] == "1" for r in r2 if r[c["side"]] == "L"),
               "inside the range: masked")
        rr = [r for r in r2 if r[c["side"]] == "R"][0]
        expect(rr[c["fsr5_kpa"]] == "" and rr[c["fsr5_masked"]] == "1" and rr[c["fsr5_clipped"]] == "0",
               "mask wins over restore")
        c, r3 = load("SYN-003", 5)
        rr = [r for r in r3 if r[c["side"]] == "R"][0]
        expect(rr[c["fsr5_kpa"]] == "533.1" and rr[c["fsr5_masked"]] == "0", "range ending at trial 4 keeps trial 5")
        expect(all(r[c["fsr2_masked"]] == "1" for r in r3 if r[c["side"]] == "L"), "'to' trial null = every trial")
        sc = json.loads((out / "SYN-001_x" / "SYN-001_01_normal_a1.json").read_text())
        expect(sc["columns"] == hdr + FLAG_COLUMNS and "clean_v2" in sc, "sidecar columns extended")
        try:
            build(spec, raw, v1, out)
            expect(False, "refuses an existing output folder")
        except SystemExit:
            expect(True, "refuses an existing output folder")
        try:
            build(spec, raw, v1, ROOT / "tmp_clean_v2")
            expect(False, "refuses the repo")
        except SystemExit:
            expect(True, "refuses the repo")
    return ok


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--raw", type=Path)
    ap.add_argument("--clean-v1", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if not (a.spec and a.raw and a.clean_v1 and a.out):
        ap.error("--spec, --raw, --clean-v1 and --out are required")
    prov = build(a.spec, a.raw, a.clean_v1, a.out)
    print(json.dumps(prov, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
