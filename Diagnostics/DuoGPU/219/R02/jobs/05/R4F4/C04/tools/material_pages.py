"""C04 R4F4 · shared-material page dependency table (C06-R3-08 / F4-16).
For every material k: which of the 22 compact pages (and districts) reference
it, face and triangle counts, distinct paint RGB count, and the classes that
decide which parts a shared-material edit touches (RT-excluded set from
trace.rs, glass 32/37/63, stored-normal 54..60, C04 water/ribbon/ground).
Read only. Usage: python3 -B material_pages.py SRC221 OUT.csv"""
import csv, sys, zlib, struct, pathlib
from collections import defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

RT_OUT = set(range(24, 29)) | {31, 46, 47, 51, 52}


def faces_k(blob):
    raw = zlib.decompress(blob)
    n, _, _ = struct.unpack_from("<3I", raw, 8)
    pos, out = 20, []
    for _ in range(n):
        m, d, kk, r, g, b = raw[pos:pos + 6]
        pos += 6 + 12 * m + (12 if 24 <= kk <= 27 else 0)
        out.append((m, kk, (r, g, b)))
    return out


def main():
    src, out = sys.argv[1:3]
    tab = defaultdict(lambda: dict(pages=set(), districts=set(), faces=0, tris=0, rgb=set()))
    page_no = 0
    for d, n in k.LAYERS:
        fs = faces_k(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
        verts = 0
        page_no += 1
        for m, kk, rgb in fs:
            if verts >= 1_000_000:
                page_no += 1; verts = 0
            verts += m
            t = tab[kk]
            t["pages"].add(page_no); t["districts"].add(n); t["faces"] += 1; t["tris"] += m - 2; t["rgb"].add(rgb)
    with open(out, "x", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["material", "pages", "n_pages", "districts", "faces", "tris", "distinct_rgb", "rt_excluded", "glass", "stored_normal", "c04_water", "c04_ribbon", "c04_ground"])
        for kk in sorted(tab):
            t = tab[kk]
            w.writerow([kk, " ".join(map(str, sorted(t["pages"]))), len(t["pages"]), " ".join(sorted(t["districts"])), t["faces"], t["tris"],
                        len(t["rgb"]), int(kk in RT_OUT), int(kk in (32, 37, 63)), int(54 <= kk <= 60), int(kk == 31),
                        int(24 <= kk <= 28), int(kk in (46, 48, 50, 51, 52, 65, 66, 67))])
    print(page_no, "pages;", len(tab), "materials")


if __name__ == "__main__":
    main()
