"""apply / revert on <fake D>/work/<TREE> (a dev221c clone). Env: D (fake D), TREE, C05 (dir)."""
import os, pathlib, sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import patch
FD = pathlib.Path(os.environ["D"]); patch.D = FD
W = FD / "work" / os.environ.get("TREE", "w221")
c05 = os.environ.get("C05") or None
if sys.argv[1] == "apply":
    for l in patch.apply(W, c05=c05): print(" ", l[:150])
else:
    print(patch.revert(W, c05=c05))
