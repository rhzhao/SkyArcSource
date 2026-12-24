"""Offline contract checks and fingerprints for all five libraries. No compiler."""
from hashlib import sha256
import json
import re
import runpy
import patch


def require(x, why):
    if not x:
        raise ValueError(why)


def fingerprints():
    g1 = runpy.run_path(str(patch.G1))
    results = {}
    for n, name in enumerate(g1["LIBS"], 1):
        src = (patch.D/"baseline/A1"/(name+".metal")).read_text()
        require(patch.transform(src, "off") == src, name+" off")
        split = patch.transform(src,"split")
        require(split == g1["transform"](src,"split"), name+" GP interface")
        on = patch.transform(src)
        for bad in (on, split, src+" ", src.replace("candidate < index", "candidate > index")):
            try:
                patch.transform(bad)
            except ValueError:
                pass
            else:
                raise ValueError(name+" accepted stale or duplicate source")
        require(on.count("m5_keep(") == 5 and on.count("m5_begin(") == 3, name+" missing paths")
        for token in ("tracer.intersect(", "opaque.intersect(", "query.reset(",
                      "query.next()", "distance == closest && candidate < index",
                      "forced_opacity::non_opaque","accept_any_intersection(true)",
                      "return metal::float2(closest, float(index));","6.0, nativeRelief",
                      "commit_triangle_intersection(", "gp219_pack(gp, g.direction.w, ", "[[color(1)]]"):
            require(on.count(token) == split.count(token), name+" changed "+token)
        require(re.findall(r"\[\[.*?\]\]",on) == re.findall(r"\[\[.*?\]\]",src), name+" ABI")
        require(on.count("gp219_pack(gp, g.direction.w, ") > 0 and
                "if (mode != 219.0f) return color;" in on, name+" replay gate")
        require("gp.candidate = index;\n    return metal::float2(closest" in on and
                on.count("gp.candidate = hit.primitive_id;") == 2, name+" raw ID lost")
        for symbol in ("airHit","air_intersection","flying","reliefHit"):
            require(all(v.startswith(("gp, ","m5Depth, ","\n    thread GP219& gp,"))
                        for v in on.split(symbol+"(")[1:]), "unwired "+symbol)
        results[str(n)] = {"lib":name, **{key:sha256(s.encode()).hexdigest() for key,s in
                          [("A",src),("split",split),("G1",g1["transform"](src)),("M5-ID",on)]}}
    return results


if __name__ == "__main__":
    print(json.dumps(fingerprints(), indent=2))
