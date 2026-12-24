"""R2 sweep: compact_cut with hard extent on the real 218 packets; whole map and district 01 (harbour/港铁).
Usage: python3 -I -B sweep.py SRC218 OUT.json"""
import json, math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

SETS = [(192, 40., 2048, math.inf), (192, 40., 2048, 128.), (192, 40., 2048, 96.), (192, 40., 2048, 64.),
        (128, 32., 1536, 96.), (384, 64., 4096, 160.)]
src, out = sys.argv[1], sys.argv[2]
k.load_grade(src)
names = [str(s) for s in SETS] + ["v1"]
acc = {sc: {n: [0, 0., 0.] for n in names} for sc in ("all", "01")}
tris = {"all": 0, "01": 0}
for d, n in k.LAYERS:
    faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
    for page in k.pages_of(faces):
        for _, bf in k.bins_of(page):
            ex = k.exact_cut(bf)
            t = sum(k.tris(f) for f in bf)
            cuts = {str(s): k.compact_cut(ex, *s, faces=bf) for s in SETS}
            cuts["v1"] = k.v1_cut(bf)
            for sc in ("all", "01") if n == "01" else ("all",):
                tris[sc] += t
                for name, segs in cuts.items():
                    a = acc[sc][name]
                    a[0] += len(segs)
                    a[1] += sum((s[1] - s[0]) * math.hypot(s[2][3] - s[2][0], s[2][5] - s[2][2]) for s in segs)
                    a[2] = max(a[2], max(k.span(s[2]) for s in segs))
res = {sc: {name: {"runs": a[0], "diag_m_trimean": round(a[1] / tris[sc], 1), "max_span_m": round(a[2], 1)}
            for name, a in acc[sc].items()} for sc in acc}
json.dump({"tris": tris, "sets": res}, open(out, "x"), indent=1)
print(json.dumps(res, indent=1))
