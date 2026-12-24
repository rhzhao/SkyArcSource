"""Parameter sweep for compact_cut on the real 218 packets (runs, tri-weighted xz diagonal).
Usage: python3 -I -B sweep.py SRC218 OUT.json"""
import json, math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

SETS = [(384, 64., 4096), (256, 48., 3072), (192, 40., 2048), (128, 32., 1536), (96, 24., 1024)]
src, out = sys.argv[1], sys.argv[2]
acc = {str(s): [0, 0.] for s in SETS}
acc["v1"] = [0, 0.]
tris = 0
for d, n in k.LAYERS:
    faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
    for page in k.pages_of(faces):
        for _, bf in k.bins_of(page):
            ex = k.exact_cut(bf)
            tris += sum(k.tris(f) for f in bf)
            cuts = {str(s): k.compact_cut(ex, *s) for s in SETS}
            cuts["v1"] = k.v1_cut(bf)
            for name, segs in cuts.items():
                acc[name][0] += len(segs)
                acc[name][1] += sum((s[1] - s[0]) * math.hypot(s[2][3] - s[2][0], s[2][5] - s[2][2]) for s in segs)
res = {name: {"runs": a[0], "diag_m_trimean": round(a[1] / tris, 1)} for name, a in acc.items()}
json.dump({"tris": tris, "sets": res}, open(out, "x"), indent=1)
print(json.dumps(res))
