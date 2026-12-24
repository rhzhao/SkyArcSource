"""M1 to M5 static handoff for this batch only. No path from a receipt is opened."""
import argparse
from collections import Counter
from pathlib import Path

import build_index
import field_review
import grade_pin
import proof
import selection
import text_index
from frozen_inputs import D, parse, sha
from verify import check, save, unique

M1=D/"reviews/R7/MSL/input/M1"
BATCH="regrade-092620"


PEER_PINS={
    "manifest.sha256":"e7923bc074e42e801625933a1784f05ca584fa0184821b05e6e08e95def5d99d",
    "evidence.sha256":"9572ff8e215dd94b0bb18861d7dfb83350693bd55a8f5ae29e4f8fd6bfa79664",
}


def manifest():
    pairs=[]
    for name,pin in PEER_PINS.items():
        raw=build_index.read(M1/name,pin)
        for line in raw.decode().splitlines():
            digest,key=line.split("  ",1)
            pairs.append((key,digest))
    return unique(pairs)


def readout():
    pins=manifest()
    check(all(pins[n]==v for n,v in {**text_index.TOOLS,"libtable.py":selection.LEGACY_PIN}.items()),
          "M1 source manifest drift")
    for n,data in text_index.incoming().items():
        check(sha(data)==pins["evidence/f1-entry-r7/"+n],"entry record manifest drift")
    text_index.check_peer(M1)
    legacy=selection.load(M1/"libtable.py")
    check(grade_pin.verified(M1/"grade.py")==grade_pin.verified(grade_pin.LOCAL),"grade mismatch")
    matrix=build_index.read(M1/"evidence/libtable.json",pins["evidence/libtable.json"])
    check(matrix==(Path(__file__).resolve().parent/"evidence/peer/libtable.json").read_bytes()
          and sha(matrix)=="adc994290f693d293199c4d6b87dd265738e4ebc78d630ef9afbe1ed69930d0a",
          "peer table mismatch")
    tab=parse(matrix)
    check(tab==legacy.rows() and len(tab)==96,"peer table content")
    for row in tab:
        allowed,why=legacy.expected(*(row[k] for k in ("period","quality","weather","nocturnal_loaded")))
        check(sorted(allowed)==row["libraries"] and why==row["why"], "M5 table divergence")
    seals={}
    outcomes=[]
    path=M1/"evidence"/BATCH
    for b in (220,221):
        external=build_index.package(b)
        for role,tag in (("adm","F"),("adm","FS"),("adm","F2"),("adm","G"),("adm","GS"),
                         ("diag","GP"),*(("plane",k) for k in build_index.PLANES)):
            stem=str(b)+"-"+tag+".json"
            src=("read-plane" if role=="plane" else "read")+stem
            name=role+stem
            files=[]
            for key in (name,src):
                p=path/key
                check(p.resolve()==p and p.is_file(),"linked or missing check")
                raw=build_index.read(p,pins[str(p.relative_to(M1))])
                seals[key]=sha(raw)
                files.append(raw)
            raw,first=files
            slots=external["planes" if role=="plane" else "arms"][tag]
            r=parse(raw)
            check(r["tool_build"]=="R7" and r["package"] is (role=="adm") and
                  field_review.assess(first)=="无效","wrong check role")
            directory=(Path("tmp")/BATCH/("planes"+str(b))/tag if role=="plane" else
                       D/"packages"/external["package"]/"proof/src/graphics/src/apple/bench219"/tag)
            check(r["cand_dir"]==str(directory),"wrong source path for build, arm or plane")
            view=proof.classify(r,slots,role=="adm",tag,first)
            check(view["static_grade"]==field_review.assess(raw) and not view["external_seal_verified"],
                  "unexpected static outcome")
            outcomes.append(dict(file=name,source=src,grade=view["static_grade"],build=b,
                                 manifest=external["manifest"],scope=view["evidence_class"],
                                 arm="GP" if role=="plane" else tag,plane=tag if role=="plane" else None))
    check(set(seals)=={p.name for p in path.glob("*.json")},"wrong handoff inventory")
    text_index.check_peer(M1)
    return dict(batch=BATCH, peer_manifests=PEER_PINS,tools=text_index.TOOLS,selection=selection.LEGACY_PIN,table_rows=len(tab),
                entries_checked=14, first_pass_count=20, hashes=seals,records=outcomes,
                totals=dict(Counter(row["grade"] for row in outcomes)),external_seals_verified=0,
                historical_replacement=False,release_approved=False,package_approved=False)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    report=readout()
    save(args.out,report)
    print(report["totals"])
