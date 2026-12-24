"""NC4 · city building data vs F4 frozen terrain bands (seam census).

Scans every face of the eight real 218 district packets and reports:
  alpine   faces inside an F4 alpine-lake circle and the 690..1292 m window
           (expect 0: C04 shore() needs no alpine model; nonzero = FAIL)
  resort   faces inside the resort_sand box with y <= 6.8 (info)
  tide     faces with a vertex below the F4 intertidal top 2.48 m, split into
           C04-wet (some vertex <= shore()) and the seam set 1.0..2.48 m that
           C04 calls dry while F4 terrain next to it is in the tide band.
Negative control: a synthetic face placed in the west alpine lake must be
counted, or the script fails.
Usage: python3 -I -B nc_bands.py SRC218 OUT.json
"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k


def alpine(p):
    x, y, z = p
    if not (690. < y < 1292.):
        return False
    return (x + 6800.) ** 2 + (z - 4340.) ** 2 < 8317440. or (x - 8920.) ** 2 + (z + 7930.) ** 2 < 7182400.


def resort(p):
    x, y, z = p
    return -805. <= x <= 429. and -2410. <= z <= -1210. and y <= 6.8


def main():
    src, out = sys.argv[1], sys.argv[2]
    k.load_grade(src)
    assert alpine((-6800., 740., 4340.)), "NEGATIVE CONTROL FAILED"
    stats, by = dict(faces=0, alpine=0, resort=0, tide=0, tide_wet=0, seam=0), {}
    seam_y = []
    for d, n in k.LAYERS:
        faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
        row = by.setdefault(n, dict(alpine=0, resort=0, tide=0, seam=0))
        for f in faces:
            stats["faces"] += 1
            pts = f[3]
            a = any(alpine(p) for p in pts)
            r = any(resort(p) for p in pts)
            low = min(p[1] for p in pts)
            stats["alpine"] += a; row["alpine"] += a
            stats["resort"] += r; row["resort"] += r
            if low < 2.48:
                stats["tide"] += 1; row["tide"] += 1
                wet = any(p[1] <= k.shore(p[0], p[2]) for p in pts)
                if wet:
                    stats["tide_wet"] += 1
                else:
                    stats["seam"] += 1; row["seam"] += 1
                    seam_y.append(low)
    seam_y.sort()
    stats["seam_low_y_p50"] = seam_y[len(seam_y) // 2] if seam_y else None
    res = dict(stats=stats, by_district=by, verdict="FAIL" if stats["alpine"] else "PASS")
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps(res))
    sys.exit(1 if stats["alpine"] else 0)


if __name__ == "__main__":
    main()
