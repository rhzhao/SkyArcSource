"""C04 Beacon221 · list the real district geometry around one lamp of the
device beacon buffer (read only). For every KOVIK face with a vertex within
RADIUS metres (xz) and HEIGHT metres (y) of the lamp: district, face ordinal,
material, RGB bytes, y-range relative to lamp y. Also the same for every
other lamp of the table (summary: is there a red face at lamp height?).
Usage: python3 -B lamp_geometry.py SRC221 LAMP_INDEX RADIUS HEIGHT OUT.json"""
import json, struct, sys, zlib, pathlib, math
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import beacon as bc
import kovik_segments as k
from raycast import faces_rgb


def red(rgb):
    r, g, b = rgb
    return r >= 120 and r - max(g, b) >= 60


def main():
    src, li, rad, hgt, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
    lights = bc.fused_lights(src); n_f = len(lights); owner = ["fused"] * n_f
    for d, n in k.LAYERS:
        b = open(f"{src}/graphics/assets/{d}/{n}.lights", "rb").read()
        add = [struct.unpack_from("<4f", b, o) for o in range(0, len(b), 16)]
        lights += add; owner += [n] * len(add)
    # One pass: bucket faces by 8 m xz cells, then query only nearby cells.
    from collections import defaultdict
    grid = defaultdict(list)
    for d, n in k.LAYERS:
        for q, kk, rgb, i in faces_rgb(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read()):
            cells = {(int(p[0] // 8), int(p[2] // 8)) for p in q}
            for c in cells:
                grid[c].append((n, q, kk, rgb, i))

    def around(L):
        rows, seen = [], set()
        cx, cz = int(L[0] // 8), int(L[2] // 8)
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                for n, q, kk, rgb, i in grid.get((cx + dx, cz + dz), ()):
                    if (n, i) in seen:
                        continue
                    if any(math.hypot(p[0] - L[0], p[2] - L[2]) <= rad and abs(p[1] - L[1]) <= hgt for p in q):
                        seen.add((n, i))
                        ys = [p[1] - L[1] for p in q]
                        rows.append(dict(district=n, face=i, material=kk, rgb=list(rgb), red=red(rgb),
                                         dy_min=round(min(ys), 3), dy_max=round(max(ys), 3),
                                         dxz_max=round(max(math.hypot(p[0] - L[0], p[2] - L[2]) for p in q), 3)))
        return rows
    L = lights[li]
    main_rows = around(L)
    summary = []
    for j, Lj in enumerate(lights):
        rr = [r for r in around(Lj) if r["red"]]
        summary.append(dict(light=j, owner=owner[j], xyz=[round(x, 3) for x in Lj[:3]], red_faces=len(rr),
                            red_dy=[min((r["dy_min"] for r in rr), default=None), max((r["dy_max"] for r in rr), default=None)]))
    res = dict(lamp=li, owner=owner[li], xyz=list(L), faces=main_rows, all_lamps=summary)
    json.dump(res, open(out, "x"), indent=1)
    print("lamp", li, owner[li], [round(x, 3) for x in L])
    for r in main_rows:
        print(" ", r)
    import collections
    c = collections.Counter((s["red_faces"] > 0, s["owner"]) for s in summary)
    print("lamps with red faces within radius:", dict(c))
    dys = [s["red_dy"] for s in summary if s["red_faces"]]
    print("red dy ranges (min..max over lamps):", min(d[0] for d in dys) if dys else None, max(d[1] for d in dys) if dys else None)


if __name__ == "__main__":
    main()
