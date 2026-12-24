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
    if prior is not None:
        delta = []
        for name in ("patch.py", *patch.FILES, "slope.py"):
            p = prior / name
            old = p.read_text() if p.is_file() else None
            delta.append(diff(name, old, (HERE / name).read_text()))
        (HERE / "r1-to-r2.diff").write_text("".join(delta))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prior", type=Path, help="explicitly include an author-to-author diff")
    materialize(parser.parse_args().prior)
