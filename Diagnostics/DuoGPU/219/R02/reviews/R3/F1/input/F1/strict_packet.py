"""M1 R3 package-format static check. Never install, compile, launch or time."""
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
from assemble import BASE, D, ROOT, LIBS
from release import release_packages as packages

M = ROOT/"evidence/m1-release/tools"
sys.path.insert(0,str(M))
import apply219
import msl219 as m


def main():
    folder=ROOT/"evidence/final"
    folder.mkdir(exist_ok=True)
    for line in (M.parent/"inputs.sha256").read_text().splitlines():
        h,name=line.split(None,1)
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h
    scratch=Path(tempfile.mkdtemp(dir=ROOT/"tmp",prefix="static-"))
    for label,mod,root in packages():
        path=Path(mod.__file__)
        for mode in ("split","on"):
            key=label+"-"+mode
            out=scratch/key
            js=folder/(key+".freeze.json")
            with (folder/(key+".apply.log")).open("w") as log,redirect_stdout(log):
                result=apply219.main(["apply219.py",str(path),mode,str(BASE),str(out),
                                      "--json",str(js),"--package"])
            assert result==0,key
            assert all((out/(k+".metal")).read_bytes()==(root/mode/(k+".metal")).read_bytes()
                       for k in LIBS)
            report=json.loads(js.read_text())
            assert report["package"] and report["written"]
            assert report["patch_sha256"]==sha256(path.read_bytes()).hexdigest()
            assert not any(report[n] for n in ("waive","allow_missing","allow_bind","allow_ray_kernel"))
            with (folder/(key+".check.log")).open("w") as log,redirect_stdout(log):
                result=m.main(["msl219.py","check",str(BASE),str(root/mode),mode,
                               "--package","--frozen",str(js)])
            assert result==0,key
            print("PASS",key,"5/5 full, strict package format and frozen SHA",flush=True)


if __name__=="__main__":
    main()
