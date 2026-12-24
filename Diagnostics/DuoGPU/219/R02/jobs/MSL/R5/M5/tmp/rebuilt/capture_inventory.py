"""Inventory unpaired GP and color runs without replacing any locked judge."""
import argparse
from collections import Counter
from pathlib import Path
import gi220
import gi_protocol as wire
from verify import digest, read_json, save


def inventory(root,variant):
    eligible=[]
    selected={}
    counts=Counter()
    build=wire.BUILDS[variant]
    table=wire.family(variant=variant)[0]
    for path in sorted(root.glob("*/*/run.json")):
        meta=read_json(path)
        arm,mode=meta["arm"],meta["mode"]
        counts[arm+"/"+mode]+=1
        d=path.parent
        if mode not in ("photos","nora-photos") or arm not in ("A","GP","G","GS"):
            continue
        k=str(d.relative_to(root))
        row=dict(arm=arm,mode=mode,period=meta["period"],quality=meta["quality"],
                 run_sha256=digest(path),complete=(d/"complete.json").is_file())
        if arm=="G":
            eligible.append(k)
        if arm=="GS":
            row["excluded"]="different arm"
        if mode=="photos" and arm=="A":
            row["has_photos219"]=(d/"data/photos219.json").is_file()
            row["png_count"]=len(list((d/"data").glob("*.png")))
        if mode=="photos" and arm=="GP":
            row.update(plane=meta["plane"],shots=meta["ids"],missing=["four_plane_pair"])
            try:
                run=gi220.run(d,meta["plane"],meta["ids"],False,set(),variant)
                row["frames"]={}
                for shot in meta["ids"]:
                    _,header=gi220.read_frame(run,shot,table)
                    row["frames"][shot]={k:header[k] for k in
                        ("library_sha256","inputs_sha256","serial","payload_crc32")}
                row["grade"]="SINGLE_PLANE_ONLY"
            except (OSError,ValueError,KeyError,TypeError) as exc:
                row.update(grade="INCOMPLETE",reason=str(exc))
        selected[k]=row
    return dict(root=str(root),run_counts=counts,candidate_G=eligible,selected=selected,
                package_approved=False,release_approved=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    save(a.out,{k:inventory(a.frames/f"b{build}"/"images",k) for k,build in wire.BUILDS.items()})
