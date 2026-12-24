#!/usr/bin/env python3
"""Offline source guards, ID generation and JM-01 two-way reproduction. No builds."""
import argparse
import json
from pathlib import Path
import re
import zlib
import chain
import patch
from hostcheck import check as hostcheck


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def guards(src,split,on,arm):
    check(patch.transform(src,"off")==src,"off mode")
    for bad,mode in ((on,"on"),(split,"split"),(src+" ","on"),(src,"other"),
                     (src.replace("candidate < index","candidate > index"),"on")):
        try:
            patch.transform(bad,mode)
        except ValueError:
            continue
        raise ValueError("drift, stack, unknown mode or tie mutation accepted")
    extra={"G":3,"GS":2,"M3":2}.get(arm,0)
    check(on.count("m5_keep(")==5+extra and on.count("m5_begin(")==3+int(extra>0),"missing paths")
    for token in ("tracer.intersect(", "opaque.intersect(", "query.reset(", "query.next()",
                  "distance == closest && candidate < index","forced_opacity::non_opaque",
                  "accept_any_intersection(true)","return metal::float2(closest, float(index));",
                  "6.0, nativeRelief","commit_triangle_intersection(", "[[color(1)]]",
                  "hit.distance - 0.002f", "hit.distance + 0.002f"):
        check(src.count(token)==on.count(token)==split.count(token),"ray drift "+token)
    for text in (split,on):
        check(re.findall(r"\[\[.*?\]\]",text)==re.findall(r"\[\[.*?\]\]",src),"ABI")
        check(text.count("gp219_pack(gp, g.direction.w, ")>0 and
              "if (mode != 219.0f) return color;" in text and text.count("// duo219 ")==1,
              "replay gate or marker")
        # All functions touching gp must have a thread parameter or a fragment-local seed.
        for block in text.split("\n}"):
            if re.search(r"\bgp\b", block) and not ("GP219& gp" in block or "GP219 gp = {};" in block):
                raise ValueError("unwired call in "+block[:95])
    check("gp.candidate = index;\n    return metal::float2(closest" in on and
          on.count("gp.candidate = hit.primitive_id;")==2,"raw ID lost")
    check(on.count("gp219_pack(gp, g.direction.w, ")==split.count("gp219_pack(gp, g.direction.w, "),
          "return packing")


def generate(a1,proof,m3,out):
    hostcheck(proof)
    hardware=(a1/"hardware.metal").read_text()
    mapping={}
    rows=patch.frozen("sources.json")["variants"]
    out.mkdir()
    variants=proof/"graphics/src/apple/bench219"
    roots={"A":a1,**{k:variants/k for k in ("G","GS","F","FS","F2")}}
    if m3:
        roots["M3"]=m3
    for arm,path in roots.items():
        (out/arm).mkdir()
        for n,lib in enumerate(patch.LIBS,1):
            name=lib+".metal"
            src=(path/name).read_bytes().decode()
            row=rows[patch.sha(src)]
            check((row["arm"],row["library"])==(arm,n),"misnamed library")
            split=patch.transform(src,"split")
            on=patch.transform(src)
            guards(src,split,on,arm)
            if lib=="hardware":
                canonical=on
                mapping[arm]=dict(parent=chain.make(hardware,src),probe=chain.make(src,on),libraries={})
            else:
                mapping[arm]["libraries"][lib]=chain.make(canonical,on)
            check(chain.reconstruct(hardware,mapping,arm,lib)==on and
                  chain.reconstruct(on,mapping,arm,lib,True)==hardware,"reversible patch")
            (out/arm/name).write_text(on)
        print(arm,"5/5 off, split, ID, input/output SHA, ABI, tie guards, forward & reverse")
    data=zlib.compress(json.dumps(mapping,separators=(",",":")).encode(),9)
    (out/"chain.json.zlib").write_bytes(data)
    print("chain.json.zlib",len(data),"bytes",chain.sha256(data).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("a1","proof","out"):
        p.add_argument("--"+arg,required=True,type=Path)
    p.add_argument("--m3",type=Path)
    generate(**vars(p.parse_args()))
