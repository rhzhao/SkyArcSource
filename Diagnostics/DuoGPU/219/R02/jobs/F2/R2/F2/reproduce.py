"""Default read-only. Explicit --out is confined to SkyArc diagnostics jobs."""
import argparse
from pathlib import Path
import patch
import pow_patch
import group_gate
from verify import main


def output_path(base, out):
    out = Path(out).expanduser().absolute()
    allowed = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs")
    if (allowed.resolve(strict=True)!=allowed or out.resolve()!=out or allowed not in out.parents
            or base==out or base in out.parents or "src218" in out.parts):
        raise ValueError("specify an independent output under your assigned diagnostics job")
    return out


def materialize(base,out):
    out = output_path(base,out)
    for mod,sub in ((patch,Path(".")),(pow_patch,Path("JF2-01"))):
        for mode in ("split","on"):
            dest = out/sub/mode
            if dest.resolve()!=dest:
                raise ValueError("redirected output")
            outputs = patch.render(base,mode,mod.transform)
            if not dest.exists():
                patch._publish(dest,outputs)
            failed = group_gate.inspect_group(dest,patch.fingerprints(outputs))
            if failed:
                raise ValueError(f"retained mismatched {dest}: {failed}")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    base=patch.baseline(args.baseline)
    main(base)
    if args.out:
        materialize(base,args.out)
