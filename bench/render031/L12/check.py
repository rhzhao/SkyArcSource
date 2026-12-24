"""L12 · light CPU reconciliation of dyn_lamp_rebuild / LIGHT09 regression output.

python3 -B check.py lamp <SKYARC_LAMP_OUT>          -> <out>/readiness.json
python3 -B check.py regress <LIGHT09 out> <new out> -> <new>/regress.json

lamp: every gate, BLAS row, identity row and equal-pair must pass, both
negative controls must have failed to build, rebuilds and A2 must be equal,
and failures.txt must be empty. Nothing is called ready otherwise.
regress: the LIGHT09 test on the L12 copy must reproduce every frame hash and
the same failures as the LIGHT09 run (L12 must not change that path).
Standard library only; refuses to overwrite its own output.
"""
import csv
import json
import sys
from pathlib import Path


def rows(path):
    p = Path(path)
    return list(csv.DictReader(open(p))) if p.is_file() else []


def write(path, data):
    path = Path(path)
    if path.exists():
        raise SystemExit(f"refuse to overwrite {path}")
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: data[k] for k in ("ready",) if k in data} | {"file": str(path)}))


def lamp(out):
    out = Path(out)
    fails = [x for x in (out / "failures.txt").read_text().splitlines() if x.strip()] if (out / "failures.txt").is_file() else ["no failures.txt"]
    pairs = rows(out / "pairs.csv")
    equal_bad = [r for r in pairs if r["expect"] == "equal" and r["pass"] != "true"]
    identity = [r for r in pairs if r["check"].startswith("identity:")]
    gates = rows(out / "gates.csv")
    blas = rows(out / "blas.csv")
    summary = rows(out / "summary.csv")
    scenes = rows(out / "scenes.csv")
    rollback = {r["case"] for r in scenes if r["scene"] == "rollback"}
    cases = {}
    for r in summary:
        cases[r["case"]] = {
            "shell": r["shell"], "view": r["view"], "owned": r["owned"], "seen": r["seen"], "sole": r["sole"],
            "view_px": int(r["view_px"]), "wall_px": int(r["wall_px"]), "dusk_px": int(r["dusk_px"]),
            "rt_delta": r["rt_delta"], "substitute": r["substitute"],
            "gates": {g["gate"]: g["pass"] == "true" for g in gates if g["case"] == r["case"]},
            "blas": next(({k: b[k] for k in ("selected", "retired", "covered", "census", "rt_delta", "cells_mismatched", "pass")}
                          for b in blas if b["case"] == r["case"]), None),
        }
    shells = {(c["shell"], c["view"]) for c in cases.values()}
    rebuilt = sorted({r["check"].split("=")[0] for r in pairs if r["check"].startswith("R") and "=" in r["check"]})
    checks = {
        "failures_empty": not fails,
        "equal_pairs": not equal_bad,
        "identity": bool(identity) and all(r["pass"] == "true" for r in identity),
        "gates": bool(gates) and all(g["pass"] == "true" for g in gates),
        "blas": bool(blas) and all(b["pass"] == "true" for b in blas),
        "negative_controls": {"invalid-lit", "invalid-lamp"} <= rollback,
        "one_building": len(shells) == 1,
        "rebuilt": rebuilt,
        "a2": any(r["check"] == "A2=A" for r in pairs) and not any(r["check"] == "A2=A" and r["pass"] != "true" for r in pairs),
    }
    ready = all(v for k, v in checks.items() if k != "rebuilt") and len(cases) == 5
    write(out / "readiness.json", {"ready": ready, "checks": checks, "cases": cases, "failures": fails,
                                   "equal_failures": [f'{r["check"]} {r["shot"]}' for r in equal_bad]})


def regress(old, new):
    old, new = Path(old), Path(new)
    key = lambda r: (r["scene"], r["shot"])
    a = {key(r): (r["color"], r["mirror"]) for r in rows(old / "frames.csv")}
    b = {key(r): (r["color"], r["mirror"]) for r in rows(new / "frames.csv")}
    common = sorted(set(a) & set(b))
    differ = [f"{s}:{t}" for s, t in common if a[(s, t)] != b[(s, t)]]
    fa = (old / "failures.txt").read_text().splitlines() if (old / "failures.txt").is_file() else None
    fb = (new / "failures.txt").read_text().splitlines() if (new / "failures.txt").is_file() else None
    ready = bool(common) and not differ and set(a) == set(b) and fa == fb
    write(new / "regress.json", {"ready": ready, "frames_compared": len(common), "frames_differ": differ,
                                 "only_old": sorted(map(":".join, set(a) - set(b))), "only_new": sorted(map(":".join, set(b) - set(a))),
                                 "failures_old": fa, "failures_new": fb})


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "lamp":
        lamp(sys.argv[2])
    elif mode == "regress":
        regress(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit("usage: check.py lamp <out> | regress <old> <new>")
