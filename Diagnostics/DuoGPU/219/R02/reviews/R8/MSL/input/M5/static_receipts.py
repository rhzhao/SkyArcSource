"""Prospective static observations only. Cannot replace frozen historical receipts."""
from pathlib import Path
import subprocess
import sys
import gi_protocol as wire
from gi220 import A1
from verify import save,digest,check
from grade_pin import LIBS


def generate(m1,out):
    check(digest(m1)=="2e2809960339000b93a3d12d1e0cf57321a646d1141917d8517e565d987c38d1","wrong check entry")
    out.mkdir()
    tmp=wire.HERE/"tmp"/out.name
    tmp.mkdir(parents=True)
    save(out/"checker.json",{"msl219.py":digest(m1),"grade.py":digest(wire.HERE/"grade.py")})
    for variant,version in (("GI","R2"),("GC3","R3")):
        family=wire.family(variant=variant)
        for plane in (*wire.PLANES,"formal"):
            name=variant+"-"+plane
            src=tmp/name
            src.mkdir()
            hashes={}
            for i,key in enumerate(LIBS,1):
                if plane=="formal":
                    raw=(A1.parents[1]/"jobs"/"02"/version/"G3"/"full"/variant/(key+".metal")).read_bytes()
                    h=family[2][variant][str(i)]
                else:
                    raw=wire.assemble((A1/(key+".metal")).read_bytes(),i,plane,family)
                    h=family[0][plane][str(i)]
                check(wire.sha(raw)==h,"unfrozen source "+key)
                hashes[key]=h
                (src/(key+".metal")).write_bytes(raw)
            pins=tmp/(name+".json")
            save(pins,hashes)
            args=[sys.executable,"-B",m1,"check",A1,src,"on","--frozen",pins,"--json",out/(name+".json")]
            if plane=="formal":
                args+=["--package"]
            proc=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            (out/(name+".log")).write_bytes(proc.stdout)
            print(name,proc.returncode,flush=True)
            check(proc.returncode==0,"M1 rejected "+name)
    check(digest(m1)==__import__("json").loads((out/"checker.json").read_bytes())["msl219.py"],"checker changed")


if __name__=="__main__":
    generate(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
