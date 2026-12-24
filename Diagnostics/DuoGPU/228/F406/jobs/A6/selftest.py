"""Offline A6 replay. This script writes only beside itself. Run with python3 -B."""
from collections import Counter
from difflib import unified_diff
from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import math
import re
import struct
import sys

from candidate import transform

HERE = Path(__file__).resolve().parent
OLD = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown")
HOST = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/223/Solar01/work/solar225")
HOST_PINS = {
    "graphics/src/apple/scene.rs": "0d13676bfdc426e316f1fa325ab66c656117f34dc3f99ff0025b0b92b578c2a5",
    "graphics/src/apple/inputs.rs": "57068d89a10be32afa9868172d95a6e134e149905881d44e6fc7378c6d19c13b",
    "graphics/src/apple/frame.rs": "bae864c9ff9201cdb143940667d56686dadbd5ba570f121f704dfe75f917567d",
    "graphics/src/world.rs": "eac84cd573a81be2d6a481b6b2bb55fd4957d8f9650bf43574d062b2fea9b24c",
    "crates/sky-view/src/lib.rs": "98d7221dea2558324d9a8a979d7ee7d3291ea9bcb537c56caff37b773d183ac7",
    "graphics/assets/arc09.mesh": "51074107781eb2e5f0ec947371ea9a8a9cd2894bf52278bddec7f0ab5c933e26",
    "graphics/assets/arc09-lod1.mesh": "66fa3b02af02bce7ee2534d83c7deb50c71c75686f00f2a92853706e6c3b93c8",
    "graphics/assets/outfit.mesh": "fd77430ab972a6541fe8b661d4436a6887eb1442fa859d9547b0b42467b50d3c",
}


def digest(data):
    return sha256(data).hexdigest()


def check_source(lib, old, other, new):
    # Independent inverse: inline the scalar, unindent the original 10 lines
    # and check every byte, including the untouched shaders and RT sites.
    restored = new
    for fn, panel, detail in (("air_fs", "panel", "detail_3"),
                              ("skin_fs", "panel_1", "detail_4")):
        start = restored.index(f"fragment {fn}Output {fn}(\n")
        end = restored.index("\n}\n", start)
        body = restored[start:end]
        i = body.index("    const bool a6Exterior")
        j = body.index("    float _e435 = noise(", i)
        block = body[i:j].splitlines(keepends=True)
        assert len(block) == 16 and block[-1] == "    }\n"
        assert block[0] == "    const bool a6Exterior = (_e235 == -3.51f) && (g.flap.w == 0.0)\n"
        assert block[1] == "        && (g.seat.w == 0.0) && (g.origin.w == 0.0);\n"
        assert block[2] == "    float a6Relief = 0.0;\n"
        assert block[3] == f"    if (!a6Exterior || ({panel} && ({detail} != 0.0))) {{\n"
        expr = re.fullmatch(r"        a6Relief = (.+);\n", block[-2]).group(1)
        bands = "".join(line[4:] for line in block[4:-2])
        assert bands.count("band(") == 6 and not re.search("noise|sample|dfdx|dfdy|fwidth|ray", bands)
        assert body[j:].count("a6Relief") == 1
        assert body.index(f"    if ({panel}) {{") < body.index("a6Relief *")
        restored = restored[:start] + body[:i] + bands + body[j:].replace("a6Relief", expr) + restored[end:]
    assert restored == old
    assert new.count("a6Exterior") == 4 and old != new and transform(old, lib) == new
    negatives = {
        "empty": "", "wrong_library": other, "repeat": new,
        "r3": (OLD / "R3" / (lib + ".metal")).read_text(),
        "truncated": old[:-1], "extra_anchor": old + "fragment air_fsOutput air_fs(\n",
        "changed_band": old.replace("band(uv_30.x, 0.0027", "band(uv_30.x, 0.0028", 1),
        "drifting_derivative": old.replace("metal::fwidth(uv_39)", "metal::fwidth(uv_39 * 2.0)", 1),
        "missing_skin": old.replace("fragment skin_fsOutput skin_fs(", "", 1),
        "altered_light": old.replace("town_sun(s_2.p", "town_sun(s_2.n", 1),
    }
    for label, bad in negatives.items():
        assert bad != old
        try:
            transform(bad, lib)
        except ValueError:
            continue
        raise AssertionError(label)
    return {"F": digest(old.encode()), "candidate": digest(new.encode()), "bytes_delta":len(new)-len(old),
            "recovered_F_exactly":True,"rejected":list(negatives)}


def mesh(raw, outfit):
    # Decode the frozen draw partitions just as graphics/src/world.rs does.
    assert raw[:8] == b"ARC09M01"
    pos = 12
    counts = {}
    for part in range(struct.unpack_from("<I", raw, 8)[0]):
        group,nv,ni = struct.unpack_from("<III",raw,pos)
        assert group == part and ni % 3 == 0
        pos += 12
        vertices = []
        for v in struct.iter_unpack("<11f", memoryview(raw)[pos:pos+nv*44]):
            assert all(map(math.isfinite,v)) and v[9] < 100.0
            vertices.append((0.0 if v[10] == 15.0 else v[10],v[9]))
        pos += nv*44
        key = "outfit_file" if outfit else ("opaque" if group < 2 else "glass_excluded" if group == 2 else "gear_optional")
        c = counts.setdefault(key,Counter())
        for inds in struct.iter_unpack("<III", memoryview(raw)[pos:pos+ni*4]):
            values = [vertices[idx] for idx in inds]
            parts = {v[0] for v in values}
            ws = [v[1] for v in values]
            if len(parts) != 1 or (values[0][0] == 0.0 and min(ws) < 2.5 <= max(ws)):
                c["mixed"] += 1
            elif values[0][0] >= 20.0:
                c["early_return"] += 1
            elif values[0][0] == 0.0 and max(ws) < 2.5:
                c["panel"] += 1
            else:
                c["nonpanel"] += 1
        pos += ni*4
    assert pos == len(raw)
    return counts


def f(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]


def smooth(a,b,x):
    t = min(1.0,max(0.0,f(f(x-a)/f(b-a))))
    return f(f(t*t)*f(3.0-f(2.0*t)))


def band(x,w,aa):
    t = f(x + 0.5)
    fract = min(f(1.0-2**-24), f(t-math.floor(t)))
    return f(1.0-smooth(f(w),f(f(w)+aa),abs(f(fract-0.5))))


def check_math():
    # Scalar binary32 model, no assumptions about actual Metal contraction.
    aa_grid = list(map(f,(.001,.006,.02,.042,.055,.1,.157,.177,.1779,.178,.179,.4,2.)))
    uv_grid = list(map(f,(-2.024,-.5,-.024,-.006,0.,.0027,.005,.006,.024,.099,.4999,3.125)))
    cases = Counter()
    example = None
    for x,y,ax,ay in product(uv_grid,uv_grid,aa_grid,aa_grid):
        detail = f(1.0-smooth(f(.042),f(.178),max(ax,ay)))
        seam = max(band(x,.0027,ax),band(y,.0033,ay))
        bevel = max(band(f(x-f(.005)),.0025,ax),band(f(y-f(.006)),.0035,ay))
        rivet = f(band(f(x-f(.024)),.007,ax)*band(f(y*10.),.064,f(ay*10.)))
        relief = f(f(f(f(.156)*bevel)-f(f(.474)*seam))-f(f(.504)*rivet))
        for grain in (0.,.5,1.):
            base = f(1.0+f(f(.105)*f(grain-.5)))
            old = f(base + f(relief*detail))
            trial = f(base + f((relief if detail != 0 else 0.0)*detail))
            assert struct.pack("<f",old) == struct.pack("<f",trial)
            cases["detail_zero" if detail==0 else "detail_nonzero"] += 1
            if 0 < detail < 0.001 and old != base and example is None:
                example = dict(x=x,y=y,ax=ax,ay=ay,grain=grain,detail=detail,F_multiplier=old,
                               wrong_epsilon_multiplier=base)
    assert example is not None
    # Exterior guard rejects every combination of mismatching flags.
    branches = Counter()
    for z,quad,cabin,mirror,p,d in product((f(-3.51),f(-6.0),0.),(0.,1.),(0.,1.),(0.,1.),
                                         (False,True),(0.0,2**-23,1.)):
        eligible = z==f(-3.51) and quad==0 and cabin==0 and mirror==0
        compute = not eligible or (p and d!=0.)
        if not compute:
            assert eligible and (not p or d==0.)
        branches["bands" if compute else "masked"] += 1
    assert branches == {"bands":140,"masked":4}
    return {"scalar_panel_multipliers":dict(cases),"guard_cases":dict(branches),
            "negative_detail_lt_0.001":example}


def main():
    if not __debug__:
        raise RuntimeError("A6 verification requires assertions, omit -O")
    report = {"python":sys.version,"host_pins":HOST_PINS,"mesh":{},"libraries":{}}
    for p,expected in HOST_PINS.items():
        data = (HOST / p).read_bytes()
        assert digest(data) == expected, p
        if p.endswith(".mesh"):
            report["mesh"][p] = mesh(data, p.endswith("outfit.mesh"))
    pins = json.loads((OLD / "R2/pins.json").read_text())
    assert pins["arm"] == "F"
    libraries = {}
    for lib,hashes in pins["libs"].items():
        data = (OLD / "R2" / (lib + ".metal")).read_bytes()
        assert digest(data) == hashes["F"]
        libraries[lib] = data.decode()
    for lib,old in libraries.items():
        new = transform(old, lib)
        if lib not in ("daylight","clear_dusk"):
            assert new == old
            report["libraries"][lib] = {"unchanged":True}
            continue
        other = libraries["daylight" if lib=="clear_dusk" else "clear_dusk"]
        report["libraries"][lib] = check_source(lib,old,other,new)
        filename = lib + ".metal"
        delta = unified_diff(old.splitlines(True),new.splitlines(True),"R2/"+filename,"A6/"+filename)
        (HERE / (filename+".diff")).write_text("".join(delta))
        (HERE / filename).write_text(new)
    report["model"] = check_math()
    report["candidate_py_sha256"] = digest((HERE/"candidate.py").read_bytes())
    (HERE / "evidence.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
