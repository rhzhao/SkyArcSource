"""One row per original Nora image, retaining the original ID and recorded stream key."""
import argparse
import csv
from pathlib import Path
from verify import NORA,check,read_json


def rows(report):
    seen=set()
    for group in report["groups"].values():
        common=group["common"]
        arms=dict(zip(group["labels"],group["arms"]))
        for shot in NORA:
            record=group["shots"][shot]
            candidates={r["run"]:r for r in record["comparisons"]}
            layers={tuple(r["key"]):r for r in record["layers"]}
            for r in record["observations"]:
                name=r["label"]
                check((name,shot) not in seen,"duplicate frame")
                seen.add((name,shot))
                layer=layers[tuple(r["key"])]
                status=candidates.get(name,{}).get("status",layer["status"])
                check((name in candidates)==(arms[name]!="A"),"lost candidate")
                delta=candidates.get(name,{}).get("delta",{})
                yield [report["build"],common["quality"],common["period"],arms[name],name,
                    shot,record["serial"],*r["key"],len(layer["refs"]),status,
                    *[delta.get(k,"") for k in ("pixels","peak","x","y","channel")],r["sha256"]]
    check(len(seen)==report["totals"]["NORA_INPUT_ONLY"]*len(NORA),"lost image inventory")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    with a.out.open("x",newline="") as f:
        w=csv.writer(f)
        w.writerow("build quality period arm run shot serial streaming cumulative_uploads cumulative_bytes planar same_key_A status pixels peak x y channel png_sha256".split())
        for build in [220,221]:
            w.writerows(sorted(rows(read_json(a.folder/f"{build}.json"))))
