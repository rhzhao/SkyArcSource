"""In-memory anchors only. No shared writes or builds."""
from pathlib import Path
from runpy import run_path
from hashlib import sha256
import patch


def check():
    g1=run_path(str(patch.G1))
    i2,v1,c03=[run_path(str(patch.D/"jobs"/name/"patch.py")) for name in
               ("01/R1/I2","05/R1/V1","01/R1/C03")]
    root=patch.D/"baseline/src218"
    names={edit[0] for edit in g1["host_edits"]()}
    src={n:(root/"graphics/src/apple"/n).read_text() for n in names}
    for n in ("trial.rs","render.rs"):
        src[n]=i2["transform"]("graphics/src/apple/"+n,src[n])
    _,src["scene.rs"]=v1["transform"]((root/v1["GEOM"]).read_text(),src["scene.rs"])
    for path,old,new in c03["_edits"]():
        name=Path(path).name
        if name in src:
            src[name]=patch.one(src[name],old,new)
    out=g1["host_sources"](src)
    for n,needle in (("pipeline.rs","struct GP219 {"),("gp219.rs","MTLPixelFormat::RG32Float"),
                     ("gp219.rs","GP219v1 "),("scene.rs","u.direction[3] = 219.")):
        if needle not in out[n]:
            raise ValueError(f"{n} missing {needle}")
    return {n:sha256(body.encode()).hexdigest() for n,body in sorted(out.items())}


if __name__=="__main__":
    import json
    print(json.dumps(check(),indent=2))
