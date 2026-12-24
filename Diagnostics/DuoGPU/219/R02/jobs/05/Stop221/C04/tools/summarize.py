"""Summarise back-projection results into one recomputable table per A-draw group.
Usage: python3 -I -B summarize.py bp07.json bp07all-px07.csv OUT.csv"""
import csv, json, sys, collections
bp = json.load(open(sys.argv[1]))
px = list(csv.DictReader(open(sys.argv[2])))
groups = collections.defaultdict(lambda: dict(changed=0, over8=0, materials=collections.Counter(), coplanar=0))
for r in px:
    g = groups[r["group"]]
    g["changed"] += 1
    g["over8"] += int(r["peak"]) > 8
    g["materials"][r["material"]] += 1
    g["coplanar"] += int(r["near_coplanar"]) > 0
tr = collections.defaultdict(list)
for t in bp["trimmed"]:
    tr["%d:%d-%d" % (t["page"], *t["group"])].append(t)
with open(sys.argv[3], "x", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["group(page:parents)", "changed_px", "over8_px", "materials(px)", "px_with_2nd_hit_<0.1m",
                "trimmed_prefix_runs", "trimmed_suffix_runs", "trimmed_planes", "trimmed_tris", "trimmed_ndc_x_min", "trimmed_ndc_x_max"])
    for name, g in sorted(groups.items(), key=lambda x: -x[1]["changed"]):
        t = tr[name]
        first = [x for x in t if x["seq_index"] == 0]
        pre = len([x for x in t if x["seq_index"] < len(t) and x["seq_index"] == t.index(x)]) if t else 0
        w.writerow([name, g["changed"], g["over8"], dict(g["materials"]), g["coplanar"],
                    px and next((r["trimmed_prefix"] for r in px if r["group"] == name), ""),
                    next((r["trimmed_suffix"] for r in px if r["group"] == name), ""),
                    dict(collections.Counter(x["plane"] for x in t)), sum(x["tris"] for x in t),
                    round(min(x["ndc_x"][0] for x in t), 5) if t else "", round(max(x["ndc_x"][1] for x in t), 3) if t else ""])
print(open(sys.argv[3]).read())
