"""Dump one real 218 compact district page (after flush + cluster) for the Rust replay.
Layout (little endian): u32 nv, nv*(f32 x,y,z,k); u32 ni, ni*u32; u32 nt, nt*(u32 a, u32 b, f32 reach).
Also prints the Python reference run counts (exact / R3 DEFAULT / R1 / COARSE), wet by shore().
Usage: python3 -I -B dump_page.py SRC218 DISTRICT PAGE OUT.bin"""
import math, struct, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

src, dist, pno, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
k.load_grade(src)
d = dict((n, a) for a, n in k.LAYERS)[dist]
faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{dist}.z", "rb").read())
page = list(k.pages_of(faces))[pno]
verts, start = [], []
for f in page:
    start.append(len(verts))
    verts += [(p, float(f[2])) for p in f[3]]
fid = {id(f): s for f, s in zip(page, start)}
indices, tiles, ref = [], [], {"exact": 0, "default": 0, "r1": 0, "coarse": 0}
REACH = [math.inf, 2500., 5000., 10000.]
for key, bf in k.bins_of(page):
    a = len(indices)
    for f in bf:
        i = fid[id(f)]
        indices += [i, i + 1, i + 2] + ([i, i + 2, i + 3] if f[0] == 4 else [])
    tiles.append((a, len(indices), REACH[key[0]]))
    ex = k.exact_cut(bf)
    ref["exact"] += len(ex)
    ref["default"] += len(k.compact_cut(ex, 192, 40., 2048, 96., bf))
    ref["r1"] += len(k.compact_cut(ex, 192, 40., 2048))
    ref["coarse"] += len(k.compact_cut(ex, 384, 64., 4096, 160., bf))
with open(out, "xb") as fh:
    fh.write(struct.pack("<I", len(verts)))
    for (x, y, z), kk in verts:
        fh.write(struct.pack("<4f", x, y, z, kk))
    fh.write(struct.pack("<I", len(indices)))
    fh.write(struct.pack("<%dI" % len(indices), *indices))
    fh.write(struct.pack("<I", len(tiles)))
    for a, b, r in tiles:
        fh.write(struct.pack("<IIf", a, b, r))
print("python", dist, pno, "verts", len(verts), "tris", len(indices) // 3, "tiles", len(tiles), ref)
