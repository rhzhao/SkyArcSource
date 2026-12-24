"""02/M3 R4msl · coplanar restoration interface for M1 / M5 (read-only tool).

    restore(candidate_rh: str, frozen_rh: str) -> dict
    python3 -B coplanar.py FROZEN.metal CANDIDATE.metal      exit 0 ok, 1 reject

Rule (M4-R2-03 / M4-R3-02 adapted, same code as check_msl.py): a changed
reflectedHit is accepted only if, after removing diagnostic-only lines
(statements that only write gp./obs. state, or the diagnostic thread param),
its comment-stripped text equals the frozen one verbatim, AND the ordered
skeleton / two-return / no commit-goto-break-continue checks pass. Any wrap
(`if (false) {...}`), loop exit, interval clearing or extra write fails the
verbatim test because it is not a diagnostic-only line.
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_msl as C  # noqa: E402

HEAD = "__attribute__((noinline)) metal::float2 reflectedHit"


def _fn(src):
    import patch
    return patch.function(src, HEAD)


def restore(candidate_rh: str, frozen_rh: str) -> dict:
    removed = [l.strip() for l in candidate_rh.split("\n") if C._diag_only(l)]
    restored = C._restore(candidate_rh)
    verbatim = restored == C._restore(frozen_rh)
    structure = C._rh_structure(candidate_rh)
    return {"ok": verbatim and not structure, "verbatim": verbatim,
            "structure_errors": structure, "removed_diagnostic_lines": removed}


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    res = restore(_fn(Path(argv[2]).read_text()), _fn(Path(argv[1]).read_text()))
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
