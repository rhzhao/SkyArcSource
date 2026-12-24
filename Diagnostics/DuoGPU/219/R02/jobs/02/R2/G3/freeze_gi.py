"""Build a standalone GI family registry and exact frozen A1 deltas for G1."""
import json
from difflib import SequenceMatcher, unified_diff
import check
import inplace
import patch


def main():
    hashes = {k:{} for k in ("A-E","G-E","A-C","G-C")}
    sha = check.HASH((check.JOB/"inplace.py").read_text())
    prod = {k:{} for k in ("A","GIS","GI")}
    data = {"adapter_sha256":sha,"lines":{},"edits":{}}
    for i, name in enumerate(patch._RT, 1):
        a = (check.A1/name).read_text()
        for mode, tag in (("off","A"),("split","GIS"),("on","GI")):
            b = inplace.transform(a,mode)
            prod[tag][str(i)] = check.HASH(b)
            if name == "hardware.metal" and b!=a:
                (check.JOB/(tag+".hardware.diff")).write_text("".join(unified_diff(
                    a.splitlines(True), b.splitlines(True),"A/"+name,tag+"/"+name)))
        for plane, registry in hashes.items():
            s = inplace.diagnostic(a, plane[0], "M5-ID" if plane.endswith("E") else "G3-MAT")
            registry[str(i)] = check.HASH(s)
            ops=[]
            lines=a.splitlines(True)
            output=s.splitlines(True)
            for kind,l,r,u,v in SequenceMatcher(None,lines,output).get_opcodes():
                if kind!="equal":
                    sub="".join(output[u:v])
                    code=check.HASH(sub)
                    data["lines"][code]=sub
                    ops.append([l,r,code])
            for l,r,code in reversed(ops):
                lines[l:r]=[data["lines"][code]]
            assert "".join(lines)==s
            data["edits"].setdefault(plane,{})[str(i)]=ops
    for name, pack in (("gi.json",hashes), ("gi_deltas.json",data),
                       ("gi_production.json",{"inplace":sha,"patch":inplace.PATCH,"production":prod})):
        body = json.dumps(pack,indent=1 if name.endswith("_deltas.json") else 2)+"\n"
        path=check.JOB/name
        if path.exists() and path.read_text()!=body:
            raise ValueError("refuse to replace frozen GI registry "+name)
        path.write_text(body)
        print(name, check.HASH(body))
    print("inplace.py", sha)


if __name__=="__main__":
    main()
