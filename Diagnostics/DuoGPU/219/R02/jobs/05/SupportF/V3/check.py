"""Light CPU fixtures. Never issue a release receipt or invoke a live archive."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
import runpy
from types import SimpleNamespace

here = Path(__file__).resolve().parent
g = SimpleNamespace(**runpy.run_path(str(here/"guard.py")))
c = g.tool(g.C/"compare219.py",g.C01)
v = g.tool(g.I/"duo-dynamic.py",g.I2)
parent = g.parent(v)
samples = g.C/"samples"
denied = []


def blocked(label, action):
    try:
        action()
    except (ValueError,KeyError,OSError):
        denied.append(label)
    else:
        raise AssertionError(label)


def load(name):
    return c.load((samples/name).read_text(),name)


def mock_report(arm,mode,rows):
    # In-memory adapter exercises fingerprint logic only. No I2 archive/success stub.
    p = 1
    stable = g.RESTORE.get(mode,mode)
    content = g.BASE[1] if stable=="base" else g.fingerprint(stable)[:16]
    shots = [r for r in rows if r["kind"]=="shot"]
    frames = []
    for i,(s,a) in enumerate(zip(shots,g.active(rows)),1):
        s["serial"] = i-1
        frames.append(dict(file=f"DYN-{i:02}.png",gpu_status=4,publication=s["pub"],crc32=s["crc32"],
            states=s["obs"],uniform_digest=s["uniforms"],in_frustum=s["in_frustum"],uploads=a["uploaded"][0],
            uploaded_bytes=a["uploaded"][1],library_sha256=parent["libs"][arm]["clear_dusk"],
            pose_sha256=g.fingerprint(s["pose"]),input_size=[1536,1081],output_size=[2853,2007],
            sha256=g.fingerprint([stable,i])))
    return dict(mode=mode,arm=arm,lab=dict(resources=g.BASE[0],content=content,seal=arm+content,libs=arm,
                rt="fixture",post="fixture"),run="cpu-"+arm+"-"+mode,parent=v.PARENT,
                stream=dict(digest_in="in",digest_out=stable),publication_sha256=g.published(rows)[0],
                source="fixture",lock="fixture",exe="fixture",signed_exe="fixture",build=222,os="fixture",
                product="fixture",osBuild="fixture",gpu="fixture",devicePin="fixture",period=p,q=1,
                frames=frames,hashes={"launch.log":g.fingerprint(rows)})


def run():
    saved = json.loads((here/"parent.json").read_text())
    g.need(saved["proof"]==parent and saved["parent"]==g.fingerprint(parent),"frozen parent")
    print("221 anchors",saved["parent"],"15 library files, 24 screen runs, 16 opening references")
    counts = Counter()
    base = load("base.log")
    for name,case in json.loads((samples/"manifest.json").read_text())["cases"].items():
        verdict = c.compare(base,load(name),load(case["like"]) if "like" in case else None)
        g.need(verdict.verdict()==case["verdict"] and all(verdict.has(*pair) for pair in case["must"]),name)
        counts[verdict.verdict()]+=1
    print("C01 published fixtures, no device or PNG",dict(counts))
    g.need(g.published(base)==g.published(load("undo.log"))==g.published(load("reject.log")) and
           g.published(load("move.log"))==g.published(load("redo.log")) and
           base[-1]["pub"]!=load("undo.log")[-1]["pub"], "raw seal vs semantic digest")
    altered = deepcopy(base)
    next(x for x in altered if x["kind"]=="claimed")["values"] = [999]
    g.need(g.published(base)==g.published(altered),"claimed")
    next(x for x in altered if x["kind"]=="content")["regions"]["rest"]["n"]+=1
    blocked("out-of-region residue",lambda:g.region_counts(altered))
    for name in ("claimed-only","no-mirror"):
        blocked(name,lambda:g.published(load(name+".log")))
    groups = {}
    for arm in ("A","F"):
        groups[arm]={}
        reports=[]
        for mode in g.MODES:
            rows = load(mode+".log")
            r = mock_report(arm,mode,rows)
            groups[arm][mode] = g.snapshot(r,rows,parent)
            reports.append(r)
        g.need(v.cohort(reports)["intake"]=="accepted","fixture cohort")
        for key,value in (("arm","FS"),("period",0),("q",2),("devicePin","other"),("lock","other")):
            mixed=deepcopy(reports)
            mixed[4][key]=value
            blocked(arm+" I2 mixed "+key,lambda:v.cohort(mixed))
        g.need(not any(g.check_links(groups[arm]).values()),arm)
    for mode in g.MODES:
        g.need(not g.compare_pair(groups["A"][mode],groups["F"][mode],True),mode)
    print("Synthetic adapter only: A/F x 8 edits x 6 views, paired input and restore links")
    group = groups["F"]
    for key in g.MODES:
        blocked("missing "+key,lambda:g.check_links({k:v for k,v in group.items() if k!=key}))
    for field in ("scene","execution","frames","run","receipt"):
        broken = deepcopy(group)
        broken["redo"][field] = group["base" if field in ("scene","execution","frames") else "move"][field]
        blocked("redo "+field,lambda:g.check_links(broken))
    diff = deepcopy(group)
    diff["undo"]["images"][2]="different"
    g.need(g.check_links(diff)["undo"]==["DYN-03"],"PNG hold")
    for reason in ("failed GPU","mixed pub","wrong library","pending","missing stream","swapped file",
                   "counters","late CRC","stale mirror","uniform drift","resident drift","period","mixed q"):
        rows = load("undo.log")
        r = mock_report("F","undo",rows)
        f = r["frames"][0]
        if reason=="failed GPU": f["gpu_status"]=5
        if reason=="mixed pub": f["publication"]={}
        if reason=="wrong library": f["library_sha256"]=parent["libs"]["A"]["clear_dusk"]
        if reason=="pending": g.active(rows)[0]["pending"]=True
        if reason=="missing stream": rows.remove(g.active(rows)[1])
        if reason=="swapped file": f["file"]="DYN-02.png"
        if reason=="counters": f["uploads"]+=1
        if reason=="late CRC": f["crc32"]="00000000"
        if reason=="stale mirror":
            next(x for x in rows if x.get("ch")=="mirror" and x["kind"]=="content")["all"]["n"]+=1
            r["publication_sha256"]=g.published(rows)[0]
        if reason=="uniform drift": f["uniform_digest"]["h"]="1"*16
        if reason=="resident drift": g.active(rows)[0]["all"]["h"]="a"*16
        if reason=="period": r["period"]=0
        if reason=="mixed q": r["q"]=2
        blocked(reason,lambda:g.compare_pair(group["base"],g.snapshot(r,rows,parent)))
    b = g.Batch()
    b.reserve("FAIL-1",["f"*64])
    blocked("failed label",lambda:b.reserve("fail-1",[]))
    blocked("relabeled failure",lambda:b.reserve("other",["f"*64]))
    blocked("first failure",lambda:b.consume(lambda _:g.need(False,"bad batch")))
    blocked("late retry",lambda:b.consume(lambda _:True))
    blocked("duplicate JSON",lambda:v.obj('{"sealed":true,"sealed":true}'))
    blocked("parent drift",lambda:g.pinned(here/"parent.json","0"*64))
    print("Supplemental refusals",len(denied),denied)
    print("Unobserved: sealed 222 receipt and production end-to-end comparison. No runtime permission.")


if __name__=="__main__":
    run()
