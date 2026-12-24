"""Read-only verification of the archived A6 source and the FMA sensitivity example."""
from fractions import Fraction as Q
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

A6 = Path(__file__).resolve().parents[1]
R2 = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2")
sys.path.insert(0,str(A6))
from selftest import f, band, smooth

if not __debug__:
    raise RuntimeError("Use python3 -B without -O")
for line in (A6/"SHA256SUMS").read_text().splitlines():
    want, name = line.split()
    assert sha256((A6/name).read_bytes()).hexdigest() == want
pins = json.loads((R2/"pins.json").read_text())
summary = {}
for lib in ("daylight","clear_dusk"):
    name = lib + ".metal"
    old = (R2/name).read_bytes()
    assert sha256(old).hexdigest() == pins["libs"][lib]["F"]
    both = (old.decode(), (A6/name).read_text())
    for fn in ("air_fs", "skin_fs"):
        entries = []
        for src in both:
            i = src.index("fragment " + fn + "Output " + fn + "(")
            body = src[i:src.index("\n}\n",i)]
            entries.append({
                "if_count":len(re.findall(r"\bif\s*\(",body)),
                "guard_uniform_mentions":{v:body.count(v) for v in ("g.flap.w","g.seat.w","g.origin.w")},
                "sensitive_calls":re.findall(r"\b(?:noise|band|fwidth|dfdx|dfdy|fuselage_sun|sun_visibility|town_sun|district_shadow|night_air_reflection|sample)\(",body),
                "e443_lines":[line.strip() for line in body.splitlines() if "_e443" in line],
            })
        assert entries[1]["if_count"] == entries[0]["if_count"] + 1
        assert entries[0]["sensitive_calls"] == entries[1]["sensitive_calls"]
        assert entries[0]["e443_lines"] == entries[1]["e443_lines"] and len(entries[0]["e443_lines"]) == 2
        for item in entries:
            del item["sensitive_calls"], item["e443_lines"]
        summary[lib+"."+fn] = {"F":entries[0],"A6":entries[1],"sensitive_call_order_and_e443_unchanged":True}
# Binary64 can exactly represent this particular multiply-add result. Prove that
# with rational arithmetic before rounding it once to binary32.
x,y,ax,ay,grain = map(f,(0.,.001,.001,.075,0.))
detail = f(1.0-smooth(f(.042),f(.178),max(ax,ay)))
seam = max(band(x,.0027,ax),band(y,.0033,ay))
bevel = max(band(f(x-f(.005)),.0025,ax),band(f(y-f(.006)),.0035,ay))
rivet = f(band(f(x-f(.024)),.007,ax)*band(f(y*10.),.064,f(ay*10.)))
relief = f(f(f(f(.156)*bevel)-f(f(.474)*seam))-f(f(.504)*rivet))
base = f(1.0+f(f(.105)*f(grain-.5)))
assert Q(base + relief*detail) == Q(base) + Q(relief)*Q(detail)
separate, fused = f(base + f(relief*detail)), f(base + relief*detail)
bits = lambda v: struct.unpack("<I",struct.pack("<f",v))[0]
assert abs(bits(separate)-bits(fused)) == 1
summary["synthetic_binary32_not_GPU"] = dict(x=x,y=y,ax=ax,ay=ay,grain=grain,base=base,detail=detail,
                                             relief=relief,separate=separate,fused=fused,ulp_difference=1)
print(json.dumps(summary,indent=2))
