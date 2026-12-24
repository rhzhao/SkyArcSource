"""Summarize supplied counters, never assign old images or performance to GC3."""
from collections import Counter
from pathlib import Path
import csv
from freeze import D,digest


def rows(file):
    p=D/"images"/file
    print(file,digest(p.read_bytes()))
    with p.open() as f:
        return list(csv.DictReader(f))


def main():
    r=rows("b219/east/full1-match1.csv")
    fields=("visible","outer_sky","facade_glass","emitted","city_issued","city_first_hit","rechecked",
            "changed_id","accepted_city","terrain_issued","city_displaced","winner_aircraft","winner_city",
            "winner_terrain","winner_miss","positive","zero_on_ray")
    for group,code in sorted(set((x["group"],x["code"]) for x in r)):
        data=[x for x in r if (x["group"],x["code"])==(group,code)]
        assert len(data)==30 and sorted(int(x["serial"]) for x in data)==list(range(550,580))
        assert all(x["quality"]=="1" and x["period"]=="1" and x["library"]=="3" for x in data)
        t={field:sum(int(x[field]) for x in data) for field in fields}
        if code=="all" or group=="curtain":
            print(group,code,Counter(x["A_result"] for x in data),t)
        if (group,code)==("curtain","all"):
            assert t["accepted_city"]==t["city_displaced"]+t["winner_city"]
            assert t["emitted"]==sum(t[k] for k in fields if k.startswith("winner_"))
            print("displaced per emitter %.6f%%; per accepted city %.6f%%"%(
                 t["city_displaced"]*100/t["emitted"],t["city_displaced"]*100/t["accepted_city"]))
    for file in ("b219/splitGlass.csv","b220/gs01.csv","b220/gi01.csv"):
        data=[r for r in rows(file) if r["arm"]!="A"]
        for period in (0,1):
            batch=sorted((x for x in data if int(x["period"])==period),key=lambda r:r["image"])
            assert [x["image"] for x in batch]==["Nora-0%d.png"%i for i in range(1,6)]
            print("period",period,"arm",batch[0]["arm"],"beyond",[int(x["beyond"]) for x in batch],
                  "max_excess",max(int(x["excess"]) for x in batch),"A samples",sorted(set(x["a_samples"] for x in batch)))
    print("Historical inputs only. GC3 unmeasured.")


if __name__=="__main__": main()
