"""Decode the eight packs shipped in the lab5-fc tree with the 231 B2 decoder and
dump one key byte per triangle for admit.rs, plus a per-page key table."""
import collections, csv, sys, zlib
from pathlib import Path
import gen
sys.path.insert(0, "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/B2/ability")
import replay
HERE = Path(__file__).resolve().parent; A = gen.F.parents[3] / "assets"
rows, blob = [], b""
for i, (a, d) in enumerate(replay.LAYERS):
    for mat, *_, nv in replay.decode(zlib.decompress((A / a / f"{d}.z").read_bytes())):
        c = collections.Counter(mat.tolist()); blob += len(mat).to_bytes(4, "little") + mat.astype("u1").tobytes()
        rows.append(dict(page=len(rows) + 1, layer=i + 1, vertices=nv, triangles=len(mat), key31=c[31], route="F" if set(c) - set(gen.KEEP) else "A",
                         glass_32_37_63=c[32] + c[37] + c[63], outside_keep=" ".join(map(str, sorted(set(c) - set(gen.KEEP)))), keys=" ".join(f"{k}:{v}" for k, v in sorted(c.items()))))
(HERE / "tmp/materials.bin").write_bytes(blob)
with open(HERE / "out/pages.csv", "w", newline="") as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
used = set().union(*(set(int(x.split(":")[0]) for x in r["keys"].split()) for r in rows if r["route"] == "A"))
assert len(rows) == 22 and used == set(gen.KEEP), used ^ set(gen.KEEP)      # KEEP is exact, no padding
print([r["page"] for r in rows if r["route"] == "F"], sum(r["triangles"] for r in rows if r["route"] == "A") / sum(r["triangles"] for r in rows))
# cross-check with the counts the 231 Mac host read back from its real uploads
geo = {int(r["page"]): r for r in csv.DictReader(open("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/analysis/fc1/geo.csv"))}
assert len(geo) == 22
for r in rows:
    g = geo[r["page"]]
    assert (int(g["vertices"]), int(g["indices"]), int(g["v31"]) > 0) == (r["vertices"], 3 * r["triangles"], r["route"] == "F"), r["page"]
print("22 pages match the 231 Mac upload record")
