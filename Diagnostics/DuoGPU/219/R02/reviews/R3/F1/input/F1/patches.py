"""Create and replay small source patches without touching R2 or any work tree."""
import difflib
import hashlib
import re
import csv
import io
import json
from pathlib import Path
from assemble import write, ROOT, R2, LIBS, KEYS, module
from release import release_packages as packages
from check_msl import m


def replay(old,diff):
    before=old.splitlines(True)
    out=[]
    pos=0
    for line in diff.splitlines(True)[2:]:
        if line.startswith("@@ "):
            a,b=map(int,re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)",line).groups())
            start=max(a-1,0)
            assert pos<=start
            out.extend(before[pos:start])
            assert len(out)==max(0,b-1)
            pos=start
            continue
        assert line[0] in "+- "
        if line[0] in " -":
            assert before[pos]==line[1:]
            pos+=1
        if line[0] in " +":
            out.append(line[1:])
    out.extend(before[pos:])
    return "".join(out)


def minimal(out,entries):
    lines=[]
    for name,old,new in entries:
        left=old.read_text()
        right=new.read_text()
        diff="".join(difflib.unified_diff(left.splitlines(True),right.splitlines(True),
                                           "a/"+name,"b/"+name,n=3))
        assert diff and replay(left,diff)==right
        lines.append(diff)
    write(ROOT/out,"".join(lines))
    print("PASS",out,"byte replay",len(entries),"sources")


def main():
    minimal("minimal.patch",[("patch.py",R2/"patch.py",ROOT/"patch.py")])
    minimal("jf1.patch",[("patch.py",ROOT/"patch.py",ROOT/"jf1_patch.py")])
    minimal("page/from-r2.patch",[(k,R2/k,ROOT/k) for k in ("page_patch.py","host.py","jf1_caps.rs")])
    for key in KEYS:
        minimal("jf1/"+key+"/minimal.patch",[("patch.py",ROOT/"patch.py",ROOT/"jf1"/key/"patch.py")])
    table=io.StringIO()
    w=csv.writer(table,lineterminator="\n")
    w.writerow("family selector selector_sha mode library source_sha bytes".split())
    modules=list(packages())
    for label,mod,root in modules:
        data=(root/"delta.diff").read_text()
        chunks=re.split(r"(?m)(?=^--- a/split/)",data)[1:]
        assert len(chunks)==len(LIBS)==5
        for chunk,lib in zip(chunks,LIBS):
            name=lib+".metal"
            assert chunk.startswith("--- a/split/"+name+"\n+++ b/on/"+name+"\n")
            assert replay((root/"split"/name).read_text(),chunk)==(root/"on"/name).read_text()
        path=Path(mod.__file__)
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        for mode in ("off","split","on"):
            if mode!="off":
                stamp=json.loads((ROOT/f"evidence/final/{label}-{mode}.freeze.json").read_text())
                assert stamp["patch_sha256"]==digest and stamp["package"] and not stamp["waive"]
                h,n=[m.Unit((root/mode/(k+".metal")).read_text()) for k in ("hardware","night")]
                for f in h.fns:
                    if f.startswith("f1_") or f=="facade_fs":
                        a,b=h.fns[f].text,n.fns[f].text
                        assert a==b,(label,mode,f)
            for lib in LIBS:
                name=lib+".metal"
                value=(root/mode/name).read_bytes()
                sha=hashlib.sha256(value).hexdigest()
                if mode!="off":
                    assert sha==stamp["cand_sha256"][lib]
                w.writerow((label,path.relative_to(ROOT),digest,mode,lib,sha,len(value)))
        print("PASS",label,"five FS→F diffs, selector and frozen SHA, night forms")
    assert sorted((ROOT/"selection.csv").read_text().splitlines()) == sorted(table.getvalue().splitlines())
    print("PASS all added helper bodies identical between hardware and night")
    n=0
    for _,source,folder in modules:
        for _,other,_ in modules:
            for mode in ("split","on"):
                try:
                    other.transform((folder/mode/"hardware.metal").read_text())
                except ValueError:
                    n+=1
                    continue
                raise AssertionError("accepted combination")
    assert n==98
    print("PASS",n,"cross-selector negative controls")


if __name__=="__main__":
    main()
