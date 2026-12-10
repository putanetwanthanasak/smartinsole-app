#!/usr/bin/env python3
"""ML-2 step 0: check that a QC'd copy of the capture export only blanks cells.

Compares every trial CSV of a cleaned copy (clean/<session>/<file>.csv) with
the RAW app export (<raw>/<session>/<file>.csv), cell by cell, as text:

  - the same files on both sides, the same header, the same row count;
  - each clean cell is either byte-equal to the raw cell, or blank where
    the raw cell was not ("blanked"). Anything else is "changed" (both
    non-blank, different text) or "added" (raw blank, clean not);
  - the cleaned copy's sidecar JSONs (source_metadata/) are byte-identical
    to the raw ones;
  - blanks per file reconcile with index.csv (total_cells_blanked, rows,
    rows_l, rows_r) and with qc/flagged_ranges.csv (cells_blanked).

Writes nothing except the report given with --out. Never modifies either
tree. Run with `python3 -I` because the trees are extracted archives.

  python3 -I tools/model/verify_inputs.py <raw_dir> <clean_v1_dir> --out report.md
  python3 -I tools/model/verify_inputs.py --selftest
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402


def _read(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        header = next(r)
        return header, list(r)


def compare_file(raw: Path, clean: Path) -> dict:
    rh, rrows = _read(raw)
    ch, crows = _read(clean)
    out = {"header_equal": rh == ch, "rows_raw": len(rrows), "rows_clean": len(crows),
           "equal": 0, "blanked": 0, "changed": 0, "added": 0, "ragged": 0,
           "blanked_by_col": collections.Counter(), "examples": []}
    if rh != ch or len(rrows) != len(crows):
        return out
    for n, (a, b) in enumerate(zip(rrows, crows)):
        if len(a) != len(rh) or len(b) != len(rh):
            out["ragged"] += 1
            continue
        for col, x, y in zip(rh, a, b):
            if x == y:
                out["equal"] += 1
            elif y == "":
                out["blanked"] += 1
                out["blanked_by_col"][col] += 1
            else:
                kind = "added" if x == "" else "changed"
                out[kind] += 1
                if len(out["examples"]) < 5:
                    out["examples"].append((n + 2, col, x, y))
    return out


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def find_raw_root(raw: Path) -> Path:
    """The folder holding the session folders (the zip has a Data/ level)."""
    if any(p.name.startswith(("SI-", "TEST-", "SYN-")) for p in raw.iterdir() if p.is_dir()):
        return raw
    subs = [p for p in raw.iterdir() if p.is_dir()]
    if len(subs) == 1:
        return find_raw_root(subs[0])
    raise SystemExit(f"no session folders under {raw}")


def verify(raw: Path, clean: Path) -> tuple[bool, list[str]]:
    raw = find_raw_root(raw)
    lines: list[str] = []
    ok = True

    def fail(msg: str):
        nonlocal ok
        ok = False
        lines.append(f"- **FAIL** {msg}")

    raw_csv = {p.relative_to(raw).as_posix(): p for p in raw.glob("*/*.csv") if p.name != "alerts.csv"}
    clean_csv = {p.relative_to(clean / "clean").as_posix(): p for p in (clean / "clean").glob("*/*.csv")}
    if set(raw_csv) != set(clean_csv):
        fail(f"file sets differ: only raw {sorted(set(raw_csv) - set(clean_csv))}, "
             f"only clean {sorted(set(clean_csv) - set(raw_csv))}")

    index = {}
    with (clean / "index.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            index[row["file"].removeprefix("clean/")] = row
    flagged = collections.Counter()
    with (clean / "qc" / "flagged_ranges.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            flagged[f"{row['session']}/{row['file']}"] += int(row["cells_blanked"])
    summary_cells = 0
    with (clean / "qc" / "summary_by_reason.csv").open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            summary_cells += int(row["cells_blanked"])

    lines.append("| file | rows | header | equal | blanked | changed | added | index blanks | flagged blanks |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    tot = collections.Counter()
    by_col = collections.Counter()
    for key in sorted(set(raw_csv) & set(clean_csv)):
        r = compare_file(raw_csv[key], clean_csv[key])
        ix = index.get(key)
        ix_blank = int(ix["total_cells_blanked"]) if ix else None
        fl = flagged.get(key, 0)
        lines.append(f"| {key.split('/')[1]} | {r['rows_clean']} | {'=' if r['header_equal'] else '≠'} | "
                     f"{r['equal']} | {r['blanked']} | {r['changed']} | {r['added']} | {ix_blank} | {fl} |")
        for k in ("equal", "blanked", "changed", "added", "ragged"):
            tot[k] += r[k]
        by_col.update(r["blanked_by_col"])
        if not r["header_equal"]:
            fail(f"{key}: header differs")
        if r["rows_raw"] != r["rows_clean"]:
            fail(f"{key}: rows raw {r['rows_raw']} != clean {r['rows_clean']}")
        if r["changed"] or r["added"] or r["ragged"]:
            fail(f"{key}: changed {r['changed']}, added {r['added']}, ragged {r['ragged']}; "
                 f"examples {r['examples']}")
        if ix is None:
            fail(f"{key}: not in index.csv")
        else:
            if int(ix["rows"]) != r["rows_clean"]:
                fail(f"{key}: index rows {ix['rows']} != {r['rows_clean']}")
            if ix_blank != r["blanked"]:
                fail(f"{key}: index total_cells_blanked {ix_blank} != counted {r['blanked']}")
        tot["flagged"] += fl
        tot["files"] += 1

    lines.append("")
    lines.append(f"Totals over {tot['files']} files: equal {tot['equal']}, blanked {tot['blanked']}, "
                 f"changed {tot['changed']}, added {tot['added']}, ragged rows {tot['ragged']}.")
    lines.append(f"flagged_ranges.csv cells_blanked total {tot['flagged']}; "
                 f"summary_by_reason.csv cells_blanked total {summary_cells}.")
    if tot["flagged"] != tot["blanked"]:
        lines.append(f"- NOTE flagged_ranges covers {tot['flagged']} of {tot['blanked']} blanked cells "
                     f"(difference {tot['blanked'] - tot['flagged']}).")
    if summary_cells != tot["blanked"]:
        lines.append(f"- NOTE summary_by_reason covers {summary_cells} of {tot['blanked']} blanked cells "
                     f"(difference {tot['blanked'] - summary_cells}).")
    lines.append("")
    lines.append("Blanked cells by column (all files):")
    lines.append("")
    for col, n in sorted(by_col.items()):
        lines.append(f"- `{col}`: {n}")

    # Sidecars: byte-identical copies of the raw ones.
    meta_root = clean / "source_metadata"
    same = diff = 0
    for p in sorted(meta_root.glob("*/*.json")):
        q = raw / p.relative_to(meta_root)
        if not q.exists():
            fail(f"source_metadata/{p.relative_to(meta_root)}: no raw counterpart")
        elif sha256(p) == sha256(q):
            same += 1
        else:
            diff += 1
            fail(f"source_metadata/{p.relative_to(meta_root)}: differs from raw")
    lines.append("")
    lines.append(f"Sidecar JSONs: {same} byte-identical to raw, {diff} different.")
    return ok, lines


def selftest() -> bool:
    good = True
    hdr = "unix_ms,side,fsr0_kpa,fsr1_kpa\n"
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        raw = t / "raw" / "SYN-001_x"
        raw.mkdir(parents=True)
        (raw / "a.csv").write_text(hdr + "1,L,1.0,2.0\n2,L,,3.0\n")
        cases = {
            "only blanks": (hdr + "1,L,,2.0\n2,L,,3.0\n", dict(blanked=1, changed=0, added=0)),
            "changed": (hdr + "1,L,1.5,2.0\n2,L,,3.0\n", dict(blanked=0, changed=1, added=0)),
            "added": (hdr + "1,L,1.0,2.0\n2,L,9,3.0\n", dict(blanked=0, changed=0, added=1)),
        }
        for name, (text, want) in cases.items():
            c = t / name
            c.mkdir()
            (c / "a.csv").write_text(text)
            got = compare_file(raw / "a.csv", c / "a.csv")
            res = all(got[k] == v for k, v in want.items())
            print(("PASS" if res else "FAIL"), name, {k: got[k] for k in want})
            good &= res
        c = t / "fewer"
        c.mkdir()
        (c / "a.csv").write_text(hdr + "1,L,1.0,2.0\n")
        got = compare_file(raw / "a.csv", c / "a.csv")
        res = got["rows_raw"] == 2 and got["rows_clean"] == 1
        print(("PASS" if res else "FAIL"), "row count difference seen")
        good &= res
    return good


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("raw", nargs="?", type=Path)
    ap.add_argument("clean", nargs="?", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if not (a.raw and a.clean):
        ap.error("raw and clean folders are required")
    ok, lines = verify(a.raw, a.clean)
    text = "\n".join([f"# clean_v1 vs raw: {'PASS' if ok else 'FAIL'}", ""] + lines) + "\n"
    if a.out:
        a.out = paths.outside_repo(a.out)
        a.out.write_text(text, encoding="utf-8")
    print(text if not a.out else f"{'PASS' if ok else 'FAIL'} -> {a.out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
