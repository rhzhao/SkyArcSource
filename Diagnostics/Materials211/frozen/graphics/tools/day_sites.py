"""Match district instance IDs to authored building IDs, including stepped roofs.
Run from repository root after studio_kit.py and infill.py. Only needed on
survey changes. The checked-in map suffices for rebuilding the light atlas.
"""
from collections import defaultdict
import json, struct, zlib, runpy
from pathlib import Path

assets = Path("graphics/assets")
groups = json.loads(Path(".local/catalog/city.json").read_bytes())["groups"]
poses = json.loads(Path(".local/catalog/era-poses.json").read_bytes())
encode = runpy.run_path("graphics/tools/eras.py")["encode"]
stream = zlib.decompress((assets/"district-runtime.bin").read_bytes())
_, _, _, batches, p, e = struct.unpack_from("<6I", stream)
off = 24 + 28*p + 4*e
lookup = defaultdict(list)
def normalized(record):
    return struct.pack("<12f4B", *(f or 0 for f in struct.unpack("<12f4B", record)))

for batch in range(batches):
    v, i, n = struct.unpack_from("<3I", stream, off)
    off += 12 + 12*v + 4*i
    for j in range(n):
        lookup[batch, normalized(stream[off:off+52])].append((batch << 20) | j)
        off += 52
assert off == len(stream)
labels = json.loads((assets/"facades.json").read_bytes())["groups"]
rows = []
# The same surveyed parts may appear under a district and an individual
# shop. Assign the smallest named site first. Never match by proximity.
for name, sites in sorted(groups.items(), key=lambda item: item[0].startswith("venue-")):
    if name.startswith("house-") or not (name in labels or name in (
            "detail-shop", "detail-guesthouse", "detail-belfry", "detail-hall",
            "detail-stall", "pier-cafe", "fair-Orangerie", "fair-Mariners hall",
            "fair-Sunset theatre")):
        continue
    for j, site in enumerate(sites):
        parts = poses[name][j] if name in poses else site[4]
        ids = []
        for part in parts:
            if part[16] in (7, 10, 13, 29, 30): # pavement, water, beacons, traffic, trees
                continue
            b, record = encode(part)
            key = b, normalized(record)
            assert key in lookup, (name,j,part)
            if lookup[key]:
                ids.append(lookup[key].pop())
        if ids:
            rows.append(f"{name}.{j}," + " ".join(map(str,sorted(ids))))
(assets/"day-sites.csv").write_text("\n".join(rows)+"\n")
print(len(rows), "district sites")
