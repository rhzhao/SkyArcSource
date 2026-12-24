"""Conditional mask model only. Values stand for fragment inputs, not vertices or measured samples."""
import csv
import itertools
import json
import sys
from pathlib import Path
from boundary import adjacent
from verify import fn
import patch

def main():
    root=Path(__file__).resolve().parent
    cfg=json.loads((root/"dynamic_fixture.json").read_text())
    a=fn((patch.baseline()/"A1/clear_dusk.metal").read_text(),"landscape")
    z=fn((root/"generated/entry/on/clear_dusk.metal").read_text(),"f2_facade_landscape")
    tags=(47,49,51,52,53)
    rows=csv.writer(sys.stdout,lineterminator="\n")
    rows.writerow(("tag","incoming","synthetic_gate_first","A_direct_calls","R6_direct_calls","mixed_cases","masks_changed_if_early"))
    for tag in tags:
        values=cfg["objects"][f"Quad{tag}"]["corners"]
        low,exact,high=adjacent(float(tag))
        assert values==[exact,low,high,exact]
        token=f"s_22.paint.w == {tag}.0"
        for src in (a,z):
            assert src.index("flight_sun(")<src.index("crown_sun(")<src.index("district_shadow(")<src.index(token)
        mixed=changed=0
        # Assume non-night, direct sun, surviving lanes, ordinary fixed 3.5 entry.
        # Exhaust all nonempty incoming masks, including partial clip coverage.
        for quad in itertools.product((low,exact,high),repeat=4):
            for mask in range(1,16):
                after=mask & sum((v not in tags)<<i for i,v in enumerate(quad))
                active={v==exact for i,v in enumerate(quad) if mask & (1<<i)}
                if len(active)==2:
                    mixed+=1
                    changed+=int(0<after<mask)
        assert mixed==changed and mixed>0
        early="".join(str(int(v not in tags)) for v in values)
        assert early=="0110"
        rows.writerow((tag,"1111",early,"1111","1111",mixed,changed))

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
