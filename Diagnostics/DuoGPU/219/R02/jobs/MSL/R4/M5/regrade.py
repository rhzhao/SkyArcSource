"""Consolidate offline observations. Input data and static receipts are read-only."""
import argparse
from collections import Counter
from pathlib import Path

import gi_protocol as wire
import proof
from verify import NORA, check, digest, read_json, save


def diagnostics(path):
    report=read_json(path)
    frames=report["frames"]
    check(report["release_approved"] is False and report["package_approved"] is False and
          len(report["timeline"])==690 and len(frames)==34,"wrong diagnostic coverage")
    rows=[r for r in frames.values() if "rays" in r and r["status"]!="INVALID"]
    check(len(report["static_receipts"])==4 and all(
          not set(f["proved"]).intersection(f["missing"]) for f in report["timeline"]),
          "missing receipt set or contradictory frame")
    out=dict(report_sha256=digest(path),status=report["status"],grade=report["evidence_grade"],
             invalid=report["invalid"],reject=report["reject"],states=dict(Counter(
             f["status"] for f in report["timeline"])),dispatch_drift_rows=report["dispatch_variation_rows"],
             compared=len(rows),archive_matched=sum("archive_pair_agrees" in r["proved"] for r in rows),
             output_compared=sum("rgba" in r for r in rows),
             word_differences=sum(r["pixels"] for r in rows),
             rgba_different_frames=sum(any(x["pixels"] for x in r.get("rgba",[])) for r in rows),
             per_arm={arm:dict(rays=sum(r["rays"][arm] for r in rows),
                        winners=sum(r["winners"][arm] for r in rows),
                        min_winners=min(r["winners"][arm] for r in rows))
                       for arm in ("A",report["variant"])})
    for shot,row in frames.items():
        if row["status"]!="INVALID":
            continue
        probes={}
        for run in report["runs"]:
            name=shot+".gp219.json"
            source=Path(run["dir"])/name
            check(digest(source)==run["files"][name],"changed sidecar")
            probes[run["plane"]]=read_json(source)["inputs"]
        out.setdefault("conflicts",{})[shot]=dict(serial=row["serial"],planes=list(probes),
            inputs_sha256=row["observed_input_digests"],dispatch=row["dispatch_differences"],
            uploads=[p["uploads"] for p in probes.values()],
            changed_input_fields=sorted(k for k in probes["A-E"]
              if len(set(wire.fingerprint(o[k]) for o in probes.values()))>1))
    return out


def color(path):
    report=read_json(path)
    check(report["release_approved"] is False and set(report["shots"])==set(NORA),
          "wrong color coverage")
    return dict(report_sha256=digest(path),status=report["status"],runs=[r["label"] for r in report["runs"]],
                shots={k:dict(grade=r["evidence_grade"],floor_pixels=r["floor"]["pixels"],
                          peak=r["floor"]["peak"],cross=[dict(outside=c["outside"]["pixels"],
                          novel=c["novel"],changed_any=c["changed_any"]) for c in r["cross"]])
                       for k,r in report["shots"].items()})


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("evidence",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    base=a.evidence
    data=dict(package_approved=False,release_approved=False,static={},diagnostic={},color={})
    for variant,build in wire.BUILDS.items():
        planes,_,prod=wire.family(variant=variant)
        folder=base/"receipts"
        receipts=proof.planes(folder,variant,planes)
        receipts["formal"]=proof.receipt(folder/(variant+"-formal.json"),proof.named(prod[variant]),True)
        data["static"][variant]=receipts
        for p,job in [(1,"01-GP-d1q1"),(0,"02-GP-d0q1")]:
            key=f"{build}-{p}"
            data["diagnostic"][key]=diagnostics(base/"real"/f"{build}-{job}"/"report.json")
            data["color"][key]=color(base/"color"/key/"report.json")
    save(a.out,data)


if __name__=="__main__":
    main()
