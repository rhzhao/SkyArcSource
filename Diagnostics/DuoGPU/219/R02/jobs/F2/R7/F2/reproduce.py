"""Read-only unless given --out. Fresh assemblies under diagnostics jobs only."""
import argparse
from pathlib import Path
import patch
import group_gate
from verify import main, BUILDS


def output_path(base, out):
    allowed = patch.real(base.parent/"jobs")
    out = patch.real(out, strict=False)
    if allowed not in out.parents or "src218" in out.parts:
        raise ValueError("use a dedicated directory under jobs")
    return out


def materialize(base, out):
    out = output_path(base, out)
    for mod, sub, _ in BUILDS.values():
        for mode in ("split", "on"):
            dest = patch.real(out/sub/mode, strict=False)
            outputs = patch.render(base, mode, mod.transform)
            if not dest.exists():
                patch._publish(dest, outputs)
            failed = group_gate.inspect_group(dest, patch.fingerprints(outputs))
            if failed:
                raise ValueError(f"retained mismatched {dest}: {failed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    base = patch.baseline(args.baseline)
    main(base)
    if args.out:
        materialize(base, args.out)
