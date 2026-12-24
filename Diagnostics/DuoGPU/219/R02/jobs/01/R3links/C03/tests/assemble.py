"""apply -> (parse by caller) ; revert. Uses env D as a fake D whose work/ holds a 220 clone `dyn`."""
import pathlib, sys, os
sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import patch
FD = pathlib.Path(os.environ["D"]); patch.D = FD
W = FD / "work" / os.environ.get("TREE", "dyn")
if sys.argv[1] == "apply":
    for l in patch.apply(W): print(" ", l[:150])
else:
    print(patch.revert(W))
