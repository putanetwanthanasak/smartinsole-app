# /// script
# requires-python = "==3.12.*"
# dependencies = ["numpy<2.3"]
# ///
"""ML-2 final results (participants 11+) in one command, against a pinned lock.

  uv run --offline tools/model/final_ml2.py final --data FINAL_DATA.json
  uv run --offline tools/model/final_ml2.py check --data FINAL_DATA.json   (all checks, no training)

Runs, with the frozen final config only:
  1. PRIMARY  train_ml2.py holdout: train on the development subjects (the
     subjects of the dev round that chose the config), test on every other
     subject in the data; fixed_epochs; seeds 1-3.
  2. SECONDARY train_ml2.py prep + run (primary and shortcut_masks_only x
     seeds 1-3) + summarize: LOSO on all N (it includes the development
     subjects; disclosed). G2 is read from the summary.
No subject list, epoch count, variant or seed is an argument.

Why this exists (report 049 / 050, the config-lock gaps): train_ml2.py
checks a config against the .sha256 file NEXT TO IT and its code hashes,
but nothing said WHICH final config is the one; a second `freeze` (or an
edited config with a regenerated .sha256) would pass. `holdout` took any
--train-codes / --test-codes, so the test set could be picked, and the
development subjects' data could be rebuilt differently without notice.
This tool refuses unless:
  - the final config's canonical digest equals FINAL_CONFIG_SHA256 below
    and train_ml2.load_config accepts it (its .sha256 and code hashes);
  - the lock file (written once by `lock`, outside the repo) has the
    SHA-256 pinned in LOCK_SHA256 below;
  - tools/, shared/ have no uncommitted change (git), so the pins and the
    un-hashed scripts (this one, report_ml2.py) are what is committed;
  - every development subject is in the data with byte-identical clean_v2
    session files, identical baseline_v2 entries and identical index.csv
    rows (the dev clean_v2 folder itself is re-hashed against the lock);
  - there is at least one new subject, and each new subject's completed
    rotated_foot trials record a rotation (out_toeing by protocol; an
    in_toeing trial is excluded by the frozen config and listed);
  - a ledger (frozen/final-runs.jsonl, append-only) has no earlier final
    run on the same data, unless --rerun-reason says why (kept in the
    ledger).
Every final run is appended to the ledger with its output folders.
Changing a pin is a visible commit. Outputs never go in the repo.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import train_ml2  # noqa: E402

ROOT = HERE.parents[1]
FROZEN = Path.home() / "smartinsole-data" / "models" / "frozen"
FINAL_CONFIG = FROZEN / "ml2v2-final-config.json"
LOCK = FROZEN / "ml2v2-final-lock.json"
LEDGER = FROZEN / "final-runs.jsonl"

# The pins. Change only by a commit that says why.
FINAL_CONFIG_SHA256 = "1857ae8d3eceee39b2d8f25b65497efc818bd8b587a8411e8eb8b12dded4fc9e"
LOCK_SHA256 = "80a42769d8f590bbd4c584e7dd840dec6a313a91f67f301ff42bf40b726651bf"
ALLOWED_ROTATIONS = {"out_toeing", "in_toeing"}       # in_toeing: excluded by the frozen config
GIT_CLEAN_PATHS = ["tools", "shared"]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canon(x) -> str:
    return sha(json.dumps(x, sort_keys=True, separators=(",", ":")).encode())


def session_dirs(clean_v2: Path) -> dict[str, Path]:
    out = {}
    for p in train_ml2.session_dirs(clean_v2):
        code = p.name.split("_")[0]
        if code in out:
            raise SystemExit(f"two sessions for {code} in {clean_v2}")
        out[code] = p
    return out


def dir_hashes(d: Path) -> dict[str, str]:
    return {f.name: sha(f.read_bytes()) for f in sorted(d.iterdir()) if f.is_file()}


def index_rows(index: Path, codes: set[str]) -> dict[str, str]:
    with Path(index).expanduser().open(newline="", encoding="utf-8") as f:
        return {r["file"].split("/", 1)[1]: canon(r) for r in csv.DictReader(f) if r["subject"] in codes}


def baseline_entries(path: Path, codes: set[str]) -> dict[str, str]:
    subj = json.loads(Path(path).expanduser().read_text())["subjects"]
    return {c: canon(subj[c]) for c in sorted(codes) if c in subj}


def dev_facts(data: dict, codes: list[str]) -> dict:
    """The development subjects' inputs, as hashes."""
    dirs = session_dirs(Path(data["clean_v2"]).expanduser())
    missing = [c for c in codes if c not in dirs]
    if missing:
        raise SystemExit(f"development subjects missing from {data['clean_v2']}: {missing}")
    return {"sessions": {c: {"dir": dirs[c].name, "files": dir_hashes(dirs[c])} for c in codes},
            "baselines": baseline_entries(data["baselines"], set(codes)),
            "index": index_rows(data["index"], set(codes))}


def git_dirty() -> list[str]:
    r = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", *GIT_CLEAN_PATHS],
                       capture_output=True, text=True, check=True)
    return [l for l in r.stdout.splitlines() if l.strip()]


def load_final() -> tuple[dict, str]:
    cfg, digest = train_ml2.load_config(FINAL_CONFIG)       # .sha256 next to it + code hashes
    if digest != FINAL_CONFIG_SHA256:
        raise SystemExit(f"final config refused: digest {digest} is not the pinned {FINAL_CONFIG_SHA256}")
    if cfg.get("stage") != "final":
        raise SystemExit("final config refused: stage is not 'final'")
    return cfg, digest


# --- lock (once) --------------------------------------------------------------------------

def cmd_lock(a) -> int:
    cfg, digest = load_final()
    out = train_ml2.paths.new_file(a.out or LOCK, "the lock")
    dev_run = Path(cfg["selection"]["dev_run"])
    run = json.loads((dev_run / "run.json").read_text())
    if run["config_sha256"] != cfg["selection"]["dev_config_sha256"]:
        raise SystemExit("the dev run does not carry the dev config named in the final config")
    train_ml2.check_data(run)                                 # dev data unchanged since the dev round
    codes = [s["code"] for s in run["subjects"]]
    lock = {"what": "ML-2 v2 final lock: the final config, the development subjects and their inputs",
            "made": datetime.now().isoformat(timespec="seconds"), "git": train_ml2.git_commit(),
            "final_config": str(FINAL_CONFIG), "final_config_sha256": digest,
            "dev_run": str(dev_run), "dev_data": run["data"], "dev_data_sha256": run["data_sha256"],
            "dev_subjects": codes, "dev": dev_facts(run["data"], codes)}
    out.write_text(json.dumps(lock, indent=2) + "\n")
    out.chmod(0o444)
    print(out)
    print(f"pin LOCK_SHA256 = \"{sha(out.read_bytes())}\"")
    return 0


# --- checks -------------------------------------------------------------------------------

def preflight(data_path: Path) -> dict:
    dirty = git_dirty()
    if dirty:
        raise SystemExit("uncommitted changes under tools/ or shared/ (commit first):\n  " + "\n  ".join(dirty))
    if LOCK_SHA256 == "PENDING":
        raise SystemExit("LOCK_SHA256 is not pinned yet: run `lock`, then commit the pin")
    if not LOCK.exists() or sha(LOCK.read_bytes()) != LOCK_SHA256:
        raise SystemExit(f"lock refused: {LOCK} is missing or not the pinned file")
    lock = json.loads(LOCK.read_text())
    cfg, digest = load_final()
    if lock["final_config_sha256"] != digest:
        raise SystemExit("the lock names another final config")
    # The dev folder itself is unchanged (it is the reference the lock was made from).
    dev_codes = lock["dev_subjects"]
    if dev_facts(lock["dev_data"], dev_codes) != lock["dev"]:
        raise SystemExit("the development data folder changed since the lock")
    data = json.loads(Path(data_path).read_text())
    now = dev_facts(data, dev_codes)
    bad = []
    for c in dev_codes:
        want, got = lock["dev"]["sessions"][c], now["sessions"][c]
        if want != got:
            diff = sorted(k for k in set(want["files"]) | set(got["files"])
                          if want["files"].get(k) != got["files"].get(k))
            bad.append(f"{c} session files differ: {diff or [got['dir']]}")
        if lock["dev"]["baselines"].get(c) != now["baselines"].get(c):
            bad.append(f"{c} baseline entry differs")
    if lock["dev"]["index"] != now["index"]:
        bad.append("index.csv rows of the development subjects differ")
    if bad:
        raise SystemExit("development subjects' inputs differ from the lock:\n  " + "\n  ".join(bad))
    allc = sorted(session_dirs(Path(data["clean_v2"]).expanduser()))
    new = [c for c in allc if c not in dev_codes]
    if not new:
        raise SystemExit("no subject beyond the development subjects in the data")
    base = json.loads(Path(data["baselines"]).expanduser().read_text())["subjects"]
    no_base = [c for c in new if c not in base]
    if no_base:
        raise SystemExit(f"no baseline_v2 entry for {no_base}")
    with Path(data["index"]).expanduser().open(newline="", encoding="utf-8") as f:
        idx = [r for r in csv.DictReader(f) if r["subject"] in new]
    rot = [(r["subject"], r["rotation"]) for r in idx
           if r["gait_label"] == "rotated_foot" and r["completed_walk"] == "1"]
    odd = [x for x in rot if x[1] not in ALLOWED_ROTATIONS]
    if odd:
        raise SystemExit(f"rotated_foot trials of new subjects without a recorded rotation: {odd}")
    return {"cfg": cfg, "digest": digest, "data": data, "data_path": str(Path(data_path).resolve()),
            "data_sha256": train_ml2.data_hashes(data), "dev": dev_codes, "new": new,
            "in_toeing_new": sorted({c for c, r in rot if r == "in_toeing"}),
            "rotated_new": len(rot)}


def ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]


def cmd_check(a) -> int:
    p = preflight(a.data)
    earlier = [e for e in ledger() if e["data_sha256"] == p["data_sha256"]]
    print(json.dumps({"config_sha256": p["digest"], "dev_subjects": len(p["dev"]), "new_subjects": len(p["new"]),
                      "new_in_toeing_excluded": p["in_toeing_new"], "earlier_final_runs_on_this_data":
                      len(earlier), "git": train_ml2.git_commit()}, indent=2))
    print("checks PASS")
    return 0


# --- final --------------------------------------------------------------------------------

def uv(args: list[str], log: Path) -> str:
    cmd = ["uv", "run", "--offline", str(HERE / "train_ml2.py"), *args]
    with log.open("w") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"failed ({r.returncode}): {' '.join(cmd)}; see {log}")
    lines = [l.strip() for l in log.read_text().splitlines() if l.startswith("/") and Path(l.strip()).is_dir()]
    return lines[-1] if lines else ""


def cmd_final(a) -> int:
    p = preflight(a.data)
    earlier = [e for e in ledger() if e["data_sha256"] == p["data_sha256"]]
    if earlier and not a.rerun_reason:
        raise SystemExit(f"{len(earlier)} final run(s) on this data already in {LEDGER}; "
                         "pass --rerun-reason to run again (it is recorded)")
    cfg = p["cfg"]
    n = len(p["dev"]) + len(p["new"])
    label = f"final N={n}"
    logs = train_ml2.paths.outside_repo(a.out_root, "results") / \
        f"final-N{n}-ml2-logs-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    logs.mkdir(parents=True)
    entry = {"started": datetime.now().isoformat(timespec="seconds"), "git": train_ml2.git_commit(),
             "config_sha256": p["digest"], "lock_sha256": LOCK_SHA256, "data": p["data_path"],
             "data_sha256": p["data_sha256"], "dev_subjects": len(p["dev"]), "new_subjects": len(p["new"]),
             "new_in_toeing_excluded": p["in_toeing_new"], "rerun_reason": a.rerun_reason, "logs": str(logs)}
    with LEDGER.open("a") as f:                                     # recorded before any result exists
        f.write(json.dumps({**entry, "status": "started"}) + "\n")
    t0 = time.time()
    common = ["--data", p["data_path"], "--out-root", str(a.out_root)]
    hold = uv(["holdout", "--config", str(FINAL_CONFIG), "--label", f"{label} holdout",
               "--train-codes", ",".join(p["dev"]), "--test-codes", ",".join(p["new"]), *common],
              logs / "holdout.txt")
    prep = uv(["prep", "--config", str(FINAL_CONFIG), "--label", f"{label} loso", *common], logs / "prep.txt")
    run_root = Path(prep)
    variants = json.loads((run_root / "run.json").read_text())["variants"]
    jobs = [(v, s) for v in variants for s in cfg["seeds"]]
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        list(pool.map(lambda j: uv(["run", "--run-root", str(run_root), "--variant", j[0], "--seed", str(j[1])],
                                   logs / f"run_{j[0]}_{j[1]}.txt"), jobs))
    uv(["summarize", "--run-root", str(run_root)], logs / "summarize.txt")
    summary = (run_root / "summary.md").read_text() if (run_root / "summary.md").exists() else ""
    g2 = "TRIGGERED" if "G2 TRIGGERED" in summary else ("not triggered" if "G2 shortcut check" in summary
                                                         else "not found")
    done = {**entry, "status": "done", "holdout": hold, "loso": str(run_root), "g2": g2,
            "minutes": round((time.time() - t0) / 60, 1)}
    with LEDGER.open("a") as f:
        f.write(json.dumps(done) + "\n")
    print(json.dumps({k: done[k] for k in ("holdout", "loso", "g2", "minutes")}, indent=2))
    if g2 != "not triggered":
        print(f"G2 {g2}: stop before reporting (config g2 rule)")
        return 1
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lk = sub.add_parser("lock", help="once: write the lock from the final config's dev run")
    lk.add_argument("--out", type=Path, default=None)
    c = sub.add_parser("check")
    c.add_argument("--data", type=Path, required=True)
    f = sub.add_parser("final")
    f.add_argument("--data", type=Path, required=True, help="JSON: clean_v2, baselines, index (final N)")
    f.add_argument("--out-root", type=Path, default=train_ml2.DEFAULT_OUT)
    f.add_argument("--jobs", type=int, default=3)
    f.add_argument("--rerun-reason", default="")
    a = ap.parse_args(argv)
    return {"lock": cmd_lock, "check": cmd_check, "final": cmd_final}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
