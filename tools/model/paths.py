"""Output-path guards shared by the ML-2 scripts (spec review, report 049).

Study outputs hold subject codes and results, so none may land in the repo,
and a script never silently replaces an earlier output.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def outside_repo(path: Path, what: str = "output") -> Path:
    """[path] resolved; refuses a path inside the repo."""
    p = Path(path).expanduser().resolve()
    if p == ROOT or ROOT in p.parents:
        raise SystemExit(f"{what} never goes inside the repo: {p}")
    return p


def new_file(path: Path, what: str = "output") -> Path:
    """[path] resolved, outside the repo and not existing yet."""
    p = outside_repo(path, what)
    if p.exists():
        raise SystemExit(f"{what} already exists (never overwritten): {p}")
    return p


def selftest() -> bool:
    import tempfile
    ok = True
    for bad in (ROOT / "x.md", ROOT, ROOT / "docs" / "y.json"):
        try:
            outside_repo(bad)
            print(f"FAIL accepted {bad}")
            ok = False
        except SystemExit:
            print(f"PASS refused {bad.relative_to(ROOT.parent)}")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "a.json"
        new_file(f)
        f.write_text("{}")
        try:
            new_file(f)
            print("FAIL overwrote an existing file")
            ok = False
        except SystemExit:
            print("PASS refused an existing file")
    return ok


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
