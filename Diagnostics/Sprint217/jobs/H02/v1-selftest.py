from pathlib import Path
from hashlib import sha256
from itertools import product
import patch
def digest(s):
    return sha256(s.encode()).hexdigest()

for name in ("hardware","daylight","clear_dusk","nocturnal","night"):
    p = Path(__file__).resolve().parents[2] / "proof/M03stable" / (name + ".metal")
    src = p.read_text()
    out = patch.apply(src)
    assert out.count(patch.NEW)==1 and out.replace(patch.NEW,patch.OLD)==src
    for key in ("g.sun.w","g.climate.x","g.atmosphere.x","town_sun(",".sample(",".read(","metal::fwidth(","building_eclipse(","nativeAny(","nativeHit("):
        assert src.count(key)==out.count(key)
    for bad in (out,src+" ",src+patch.OLD,src.replace(patch.OLD,"")):
        try: patch.apply(bad)
        except ValueError: pass
        else: raise AssertionError()
    print(p,digest(src),digest(out),"PASS")
# Predicate truth table model, not a simulation of generated machine code.
counts=[0,0,0]
for part,w,dot in product((0,1,3,3.5,4,7,8,9,85,86,89,90,91),[v/2 for v in range(133)],(-1,-.011,-.01,-.001,0,.01,1)):
    unlit=part==4 or (part>=90 and w==4) or (part==3.5 and w in (47,49,51,52,53))
    glass=part==8 or (part==3.5 and w in (32,37,59,63))
    if unlit: counts[0]+=1
    elif glass and dot<-.01:
        assert dot<=0 and max(0,dot)==0 and max(0,dot/.07)==0
        counts[1]+=1
    else: counts[2]+=1
print("predicate rows unlit / dark pane / kept",counts)
