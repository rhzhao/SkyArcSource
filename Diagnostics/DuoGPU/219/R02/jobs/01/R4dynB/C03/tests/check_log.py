import json, sys, os, pathlib
case, path, run = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
lines = open(path).read().splitlines()
pref = {"DYN219 ": 0, "PUB219 ": 0, "DYNPHOTO219 ": 0}; bad = []
for l in lines:
    for p in pref:
        if l.startswith(p):
            pref[p] += 1
            try: json.loads(l[len(p):])
            except Exception as e: bad.append((l[:90], str(e)))
info = [l for l in lines if l.split(" ")[0] in ("ORDER", "CAMERAS", "OFF", "RUN", "PATH")]
pngs = sorted(p.name for p in run.glob("DYN-*.png")) if run.exists() else []
js = run / "dynamic219.json"
jok = ""
if js.exists():
    d = json.loads(js.read_text()); jok = f"json frames={len(d['frames'])} mode={d['mode']}"
pub = [json.loads(l[7:]) for l in lines if l.startswith("PUB219 ")]
shots = sum(1 for r in pub if r.get("kind") == "shot")
endok = (not pub) or (pub[-1]["kind"] == "end" and [r["seq"] for r in pub] == list(range(len(pub))))
print(f"{case:52s} DYN={pref['DYN219 ']:2d} PUB={pref['PUB219 ']:2d} PHOTO={pref['DYNPHOTO219 ']} bad={len(bad)} shots={shots} end_ok={endok} png={len(pngs)} {jok} | {' ; '.join(info)}")
if bad: print("   BAD", bad[:2]); sys.exit(1)

# R4dynB: the C01 keys on every shot; Unknown only where not read
for r in pub:
    if r.get("kind") == "shot":
        st = json.dumps(r)
        for key in ("shadow/rt", "light/beacons", "light/cars", "light/avenues", "shadow/aircraft", "shadow/foliage_drawn", "fx"):
            assert key in st, (key, st[:300])
if any(r.get("kind") == "shot" for r in pub):
    print("    C01 keys present on all shots; sample:", [ (k, v) for k, v in next(r for r in pub if r.get("kind") == "shot").items() if k in ("view", "image", "states")][:3])
