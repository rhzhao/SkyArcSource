"""Read completed FX11 CPU benchmark outputs. Group by thermal state and route."""
from collections import Counter, defaultdict
from csv import DictReader, writer
from pathlib import Path
from statistics import mean, median
import sys
root=Path(sys.argv[1] if len(sys.argv)>1 else "out")
with (root/"decisions.csv").open() as f:
    rows=list(DictReader(f))
assert len(rows)==3543
matches=0
for r in rows:
    assert len({r[a] for a in ("stock_hidden","mode0","mode1","mode2")})==1
    if r["host_skip_if_recorded"] != "-1":
        with_fade = r["stock_hidden"]=="1" and float(r["y"]) < 1050
        assert with_fade == (r["host_skip_if_recorded"] == "1")
        matches+=1
assert matches==698
print("decisions",len(rows),"host comparisons",matches)
print("hidden",Counter((r["group"],r["aspect_id"]) for r in rows if r["mode1"]=="1"))
if not (root/"slots.csv").exists():
    sys.exit(0)
with (root/"slots.csv").open() as f:
    blocks=defaultdict(list)
    for r in DictReader(f):
        blocks[(r["set"],int(r["rep"]),r["pair"])].append(r)
assert len(blocks)==60
valid=defaultdict(lambda:defaultdict(list))
counts=Counter()
with (root/"blocks.csv").open("w") as f:
    w=writer(f)
    w.writerow("set rep pair order heat left_ns right_ns left_drift right_drift valid".split())
    for (group,rep,pair),rows in sorted(blocks.items()):
        assert [r["slot"] for r in rows]==list("0123")
        order="".join(r["arm"] for r in rows)
        assert order==["ABBA","BAAB"][rep%2] and all(r["order"]==order for r in rows)
        assert all(r["mode"]==str(int(pair[int(r["arm"]=="B")]=="B")) for r in rows)
        assert len({(r["n"],r["hidden"]) for r in rows})==1
        heats={int(r[k]) for r in rows for k in ("heat0","heat1")}
        heat=next(iter(heats)) if len(heats)==1 else -1
        values=[[float(r["batch_ns_per_call"]) for r in rows if r["arm"]==a] for a in "AB"]
        drift=[max(v)/min(v)-1 for v in values]
        ok=heat>=0 and max(drift)<.10
        x,y=map(mean,values)
        w.writerow([group,rep,pair,order,heat,x,y,*drift,int(ok)])
        counts[(group,pair)]+=int(ok)
        if ok:
            valid[(group,heat)][pair].append((order,x,y))
print("valid out of 4",dict(counts))
for key,pairs in sorted(valid.items()):
    def qualified(pair):
        return len(pairs[pair])>=3 and len(set(t[0] for t in pairs[pair]))==2
    if not pairs["AB"]:
        print(key,"no usable AB")
        continue
    x=median(x for _,x,y in pairs["AB"])
    y=median(y for _,x,y in pairs["AB"])
    change=median(x-y for _,x,y in pairs["AB"])
    aa=max((abs(x-y) for _,x,y in pairs["AA"]),default=float("inf"))
    print(key,"AB median us %.3f %.3f | paired gain %.3f us | AA max %.3f us | sufficient AA/AB orders %s | all-positive %s"%(x/1000,y/1000,change/1000,aa/1000,qualified("AA") and qualified("AB"),all(u>v for _,u,v in pairs["AB"])))
