"""Materialize the I1-only 218 view and diffs for review. Not used to install."""
from difflib import unified_diff
from pathlib import Path
import argparse
import patch

HERE = Path(__file__).resolve().parent


def diff(name, old, new):
    return "".join(unified_diff((old or "").splitlines(True), new.splitlines(True),
                                "/dev/null" if old is None else "a/" + name, "b/" + name))


def materialize(prior):
    baseline = patch.D / "baseline/src218" / patch.APPLE
    target = HERE / "full" / patch.APPLE
    (target / "meter").mkdir(parents=True, exist_ok=True)
    changes = []
    for name, data in patch.payload().items():
        (target / name).write_bytes(data)
        changes.append(diff(str(patch.APPLE/name), None, data.decode()))
    for name in patch.PIN:
        original = (baseline / name).read_text()
        patch.frozen(name, original)
        new = patch.transform(name, original)
        if patch.transform(name, new, True) != original:
            raise ValueError("non-reversible " + name)
        (target / name).write_text(new)
        changes.append(diff(str(patch.APPLE/name), original, new))
    (HERE / "changes.patch").write_text("".join(changes))
    import lean_patch
    lean = HERE / 'lean/full' / patch.APPLE
    for name in patch.PIN:
        (lean / name).write_bytes((target / name).read_bytes())
    pins = ''.join(f"{patch.sha((HERE/root/patch.APPLE/n).read_bytes())}  {root}/{patch.APPLE}/{n}\n"
                   for root in ('full','lean/full') for n in patch.FILES)
    (HERE/'lean/runtime.sha256').write_text(pins)
    normal, trial = lean_patch.pairs(vars(patch))
    (HERE/'lean/changes.patch').write_text(''.join(
        diff(str(patch.APPLE/n),normal[n].decode(),trial[n].decode()) for n in lean_patch.CHANGED))
    if prior is not None:
        delta = []
        for name in ("patch.py", *patch.FILES, "slope.py", "residency.py"):
            p = prior / name
            old = p.read_text() if p.is_file() else None
            delta.append(diff(name, old, (HERE / name).read_text()))
        (HERE / "r5-to-r6.diff").write_text("".join(delta))
        overlay_delta = []
        paths = [Path("lean_patch.py"),Path("lean/runtime.sha256")]
        paths.extend((Path("lean/full") / patch.APPLE / n) for n in (*patch.FILES,*patch.PIN))
        for rel in paths:
            overlay_delta.append(diff(str(rel),(prior/rel).read_text(),(HERE/rel).read_text()))
        (HERE / "lean/r5-to-r6.diff").write_text("".join(overlay_delta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, help="explicitly include an author-to-author diff")
    materialize(parser.parse_args().prior)
