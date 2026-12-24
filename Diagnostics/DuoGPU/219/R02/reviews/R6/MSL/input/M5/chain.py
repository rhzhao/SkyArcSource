#!/usr/bin/env python3
"""JM-01 offline experiment. Bidirectional line edits from a single frozen hardware source."""
from difflib import SequenceMatcher
from hashlib import sha256


def tag(data):
    return sha256(data.encode()).hexdigest()


def make(base, result):
    a,b=base.splitlines(True),result.splitlines(True)
    edits=[[i,j,"".join(a[i:k]),"".join(b[j:m])]
           for op,i,k,j,m in SequenceMatcher(None,a,b).get_opcodes() if op!="equal"]
    return dict(parent=tag(base),child=tag(result),edits=edits)


def replay(src, delta, reverse=False):
    a,b=("child","parent") if reverse else ("parent","child")
    if tag(src)!=delta[a]:
        raise ValueError("wrong parent for patch")
    lines=src.splitlines(True)
    for i,j,old,new in reversed(delta["edits"]):
        if reverse:
            i,old,new=j,new,old
        n=len(old.splitlines(True))
        if "".join(lines[i:i+n])!=old:
            raise ValueError("wrong patch span")
        lines[i:i+n]=new.splitlines(True)
    result="".join(lines)
    if tag(result)!=delta[b]:
        raise ValueError("wrong result for patch")
    return result


def reconstruct(hardware, chain, arm, lib, reverse=False):
    from patch import frozen, LIBS
    row=next(v for v in frozen("sources.json")["variants"].values()
             if v["arm"]==arm and v["library"]==LIBS.index(lib)+1)
    target, source = row["M5-ID"], frozen("fingerprints.json")["1"]["A"]
    if reverse:
        source,target=target,source
    if tag(hardware)!=source:
        raise ValueError("unregistered initial source")
    path=[chain[arm]["parent"],chain[arm]["probe"]]
    if lib!="hardware":
        path.append(chain[arm]["libraries"][lib])
    for link in (reversed(path) if reverse else path):
        hardware=replay(hardware,link,reverse)
    if tag(hardware)!=target:
        raise ValueError("unregistered final source")
    return hardware


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    import zlib
    import patch
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("hardware",type=Path)
    ap.add_argument("archive",type=Path)
    ap.add_argument("arm",choices=("A","G","GS","F","FS","F2","M3"))
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    hw=args.hardware.read_bytes().decode()
    overlays=json.loads(zlib.decompress(args.archive.read_bytes()))
    emit={}
    for lib in patch.LIBS:
        text=reconstruct(hw,overlays,args.arm,lib)
        if reconstruct(text,overlays,args.arm,lib,reverse=True)!=hw:
            raise ValueError("reversal failed")
        emit[lib]=text
    args.out.mkdir()
    for lib,text in emit.items():
        (args.out/(lib+".metal")).write_text(text)
        print(tag(text),lib)
