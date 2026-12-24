"""C04 Beacon221 · format-agnostic scan of atlas152/fused.z (base city page
source, read only) for f32 position triples near a world point, at all four
byte alignments. Reports hits with the 6 bytes before each triple (KOVIK-style
face header n, detail, k, r, g, b when the region uses that layout).
Usage: python3 -B fused_scan.py SRC221 X Y Z RADIUS OUT.json"""
import json, sys, zlib
import numpy as np


def main():
    src, x, y, z, rad, out = sys.argv[1], *map(float, sys.argv[2:6]), sys.argv[6]
    b = zlib.decompress(open(f"{src}/graphics/assets/atlas152/fused.z", "rb").read())
    hits = []
    for off in range(4):
        n = (len(b) - off) // 4
        a = np.frombuffer(b, dtype="<f4", count=n, offset=off)
        m = (np.abs(a[:-2] - x) < rad) & (np.abs(a[1:-1] - y) < rad) & (np.abs(a[2:] - z) < rad)
        for i in np.nonzero(m)[0][:400]:
            pos = off + 4 * int(i)
            hdr = list(b[pos - 6:pos]) if pos >= 6 else []
            hits.append(dict(byte=pos, xyz=[float(a[i]), float(a[i + 1]), float(a[i + 2])], prev6=hdr))
    hits.sort(key=lambda h: h["byte"])
    json.dump(dict(point=[x, y, z], radius=rad, bytes=len(b), hits=hits), open(out, "x"), indent=1)
    print(len(hits))
    for h in hits[:40]:
        print(h)


if __name__ == "__main__":
    main()
