"""C04 R3 · offline building-boundary census on the real 218 district packets.

Reads the eight KOVIK005 packets exactly as world::kovik::districts() embeds
them (read-only, from the frozen src218), replays append_city() paging
(flush at >= 1_000_000 vertices) and Mesh::cluster() binning
(key = (detail tag, floor(x/448), floor(z/448)) of each triangle's first
vertex, sorted, stable within a bin). Then, per parent scenery tile, it
compares three cuttings that all keep the original triangle order:

  v1     V1 v219.rs hint: footprint xz-separated by > 1 m and >= 384 tris.
  exact  C04 contiguous building runs: a face joins the current run iff one
         of its corner positions is bit-identical to a corner already in the
         run (shared wall/roof corners). No minimum. Class (wet, ribbon) is
         the OR over the building's faces.
  c04    R3 DEFAULT compact_cut(exact, 192, 40 m, 2048, hard 96 m), wet by shore().
  c04s   R1 DEFAULT compact_cut(exact, 192, 40 m, 2048), no hard limit.
  Class is (wet y<=1, water 31 | flags ribbon 24..28, ground 46/48/50/65..67);
  only (wet, water) cuts a run; -0.0 folded.

It also reports lake/sea-shore (any vertex y <= 1.0, i.e. not static_dry)
and road-ribbon (k 24..27) faces per tile, and per atlas zone.
No writes outside --out. Usage:
  python3 -I -B kovik_segments.py SRC218 OUT.json
"""
import json, math, struct, sys, zlib
from collections import defaultdict

LAYERS = [("atlas150", "01"), ("atlas150", "02"), ("atlas152", "03"), ("atlas152", "04"),
          ("atlas150", "05"), ("atlas152", "06"), ("atlas150", "07"), ("atlas154", "08")]
FLUSH = 1_000_000
CELL = 448.0
MIN_GROUP = 384 * 3   # v219.rs
INNER_GAP = 1024 * 3  # v219.rs
SEA_DRY = 1.0         # world::survey::static_dry


def faces_of(blob):
    raw = zlib.decompress(blob)
    assert raw[:8] == b"KOVIK005"
    faces, nv, ni = struct.unpack_from("<3I", raw, 8)
    pos = 20
    out = []
    for _ in range(faces):
        n, detail, k, r, g, b = raw[pos:pos + 6]
        pos += 6
        pts = struct.unpack_from("<%df" % (3 * n), raw, pos)
        pos += 12 * n
        ribbon = 24 <= k <= 27
        if ribbon:
            pos += 12
        out.append((n, detail, k, [tuple(pts[3 * j:3 * j + 3]) for j in range(n)]))
    return out, (faces, nv, ni)


def pages_of(faces):
    page, verts = [], 0
    for f in faces:
        if verts >= FLUSH:
            yield page
            page, verts = [], 0
        page.append(f)
        verts += f[0]
    if page:
        yield page


def bins_of(page):
    bins = defaultdict(list)
    for f in page:
        x, _, z = f[3][0]
        key = (f[1], math.floor(x / CELL), math.floor(z / CELL))
        bins[key].append(f)
    return sorted(bins.items())


def box(points):
    xs, ys, zs = zip(*points)
    return [min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)]


def ext(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), min(a[2], b[2]),
            max(a[3], b[3]), max(a[4], b[4]), max(a[5], b[5])]


def tris(f):
    return f[0] - 2


def v1_cut(faces):
    segs, first_t, at, group, foot = [], 0, 0, None, None
    for f in faces:
        b = box(f[3])
        if group is None:
            group, foot = b, b
        else:
            sep = any(foot[j] > b[j + 3] + 1. or b[j] > foot[j + 3] + 1. for j in (0, 2))
            if sep:
                if (at - first_t) * 3 >= MIN_GROUP:
                    segs.append((first_t, at, group))
                    first_t, group = at, b
                foot = b
            else:
                foot = ext(foot, b)
            group = ext(group, b)
        at += tris(f)
    segs.append((first_t, at, group))
    return segs


GROUND = {46, 48, 50, 51, 52, 65, 66, 67}
_GRADE = None


def stage(x, z):
    """Port of sky_world::kovik::stage (src218, ENABLED), reading atlas148/grade.f32 layer 4."""
    W, H, X, Z = 292, 322, 64, -5536
    if not (X <= x < X + 16 * (W - 1) and Z <= z < Z + 16 * (H - 1)):
        return None

    s_, t_ = (x - X) / 16., (z - Z) / 16.
    i, j = int(s_), int(t_)
    u, v = s_ - i, t_ - j

    def get(i, j):
        k = 8 * (j * W + i) + 4  # byte offset, as post(i, j, 4)
        y = struct.unpack_from("<f", _GRADE, k)[0]
        return y if math.isfinite(y) else None
    base = get(i + (u >= .5), j + (v >= .5))
    if base is None:
        return None
    g = lambda i, j: (lambda y: base if y is None else y)(get(i, j))
    b, c = g(i + 1, j), g(i, j + 1)
    if u + v <= 1.:
        return g(i, j) * (1. - u - v) + u * b + v * c
    return g(i + 1, j + 1) * (u + v - 1.) + b * (1. - v) + c * (1. - u)


def shore(x, z):
    """c04b219.rs shore(): max(1, max(0, stage or 0) + 1), in f32."""
    st = stage(float(x), float(z))
    y = struct.unpack("<f", struct.pack("<f", max(0., st if st is not None else 0.)))[0] + 1.
    y = struct.unpack("<f", struct.pack("<f", y))[0]
    return max(y, 1.)


WET_LINE = shore


def kind(f):
    """R3 class (wet, water, ribbon, ground) as c04b219.rs class_of with shore()."""
    wet = any(p[1] <= WET_LINE(p[0], p[2]) for p in f[3])
    return (wet, f[2] == 31, 24 <= f[2] <= 28, f[2] in GROUND)


def split(k):
    return k[:2]


def orc(a, b):
    return tuple(x or y for x, y in zip(a, b))


def fold(p):
    return tuple(0.0 if c == 0 else c for c in p)


def exact_cut(faces):
    segs, corners, first_t, at, group, k0 = [], set(), 0, 0, None, None
    for f in faces:
        b = box(f[3])
        keys = [struct.pack("<3f", *fold(p)) for p in f[3]]
        k = kind(f)
        if group is not None and any(c in corners for c in keys):
            group = ext(group, b)
            corners.update(keys)
            k0 = tuple(a or b for a, b in zip(k0, k))
        else:
            if group is not None:
                segs.append((first_t, at, group, k0))
            first_t, group, corners, k0 = at, b, set(keys), k
        at += tris(f)
    segs.append((first_t, at, group, k0))
    return segs


def merge_small(segs, min_tris):
    out = []
    for s in segs:
        if out and out[-1][3] == s[3] and out[-1][1] - out[-1][0] < min_tris:
            a = out.pop()
            out.append((a[0], s[1], ext(a[2], s[2]), a[3]))
        else:
            out.append(s)
    # A small tail joins its predecessor when compatible.
    if len(out) > 1 and out[-1][1] - out[-1][0] < min_tris and out[-2][3] == out[-1][3]:
        b, a = out.pop(), out.pop()
        out.append((a[0], b[1], ext(a[2], b[2]), a[3]))
    return out


def span(b):
    return max(b[3] - b[0], b[5] - b[2])


def pieces(faces_of_seg, seg, hard):
    """c04b219.rs pieces(): cut a connected structure wider than hard at face boundaries."""
    if span(seg[2]) <= hard:
        return [seg]
    out, cur, at = [], None, seg[0]
    for f in faces_of_seg:
        fb = box(f[3])
        if cur is not None and span(ext(cur[2], fb)) <= hard:
            cur = (cur[0], at + tris(f), ext(cur[2], fb), cur[3])
        else:
            if cur is not None:
                out.append(cur)
            cur = (at, at + tris(f), fb, seg[3])
        at += tris(f)
    out.append(cur)
    return out


def exact_with_faces(faces):
    """exact_cut plus the face list of every building, for pieces()."""
    segs = exact_cut(faces)
    out, i = [], 0
    for s in segs:
        fl, t = [], 0
        while t < s[1] - s[0]:
            fl.append(faces[i]); t += tris(faces[i]); i += 1
        out.append((s, fl))
    return out


def compact_cut(segs, min_tris, max_ext, max_tris, hard=math.inf, faces=None):
    if faces is not None and hard != math.inf:
        segs = [p for s, fl in exact_with_faces(faces) for p in pieces(fl, s, hard)]
    """C04 rule (same as c04b219.rs): never split an exact building run; append the
    next building while the segment is below min_tris, or while the union stays
    within max_ext metres in x and z and below max_tris. Never mix wet/ribbon class."""
    out = []
    for s in segs:
        if out and split(out[-1][3]) == split(s[3]):
            a = out[-1]
            u = ext(a[2], s[2])
            n = s[1] - a[0]
            small = a[1] - a[0] < min_tris
            fits = span(u) <= max_ext and n <= max_tris
            if span(u) <= hard and (small or fits):
                out[-1] = (a[0], s[1], u, orc(a[3], s[3]))
                continue
        out.append(s)
    # Same as c04b219.rs: a tiny compatible tail joins its predecessor.
    if (len(out) > 1 and out[-1][1] - out[-1][0] < min_tris and split(out[-2][3]) == split(out[-1][3])
            and span(ext(out[-2][2], out[-1][2])) <= hard):
        b, a = out.pop(), out.pop()
        out.append((a[0], b[1], ext(a[2], b[2]), orc(a[3], b[3])))
    return out


def load_grade(src):
    global _GRADE
    _GRADE = open(src + "/graphics/assets/atlas148/grade.f32", "rb").read()
    assert len(_GRADE) == 8 * 292 * 322


def load_zones(src):
    try:
        return open(src + "/graphics/assets/atlas152/zones.bin", "rb").read()
    except OSError:
        return None


def zone(zones, x, z):
    if zones is None:
        return -1
    i, j = int((x + 512.) // 4), int((z + 5632.) // 4)
    if 0 <= i < 1280 and 0 <= j < 1280:
        return zones[j * 1280 + i]
    return 0


def pct(v, q):
    if not v:
        return 0
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))]


def main():
    src, out = sys.argv[1], sys.argv[2]
    min_tris = 384
    zones = load_zones(src)
    load_grade(src)
    report = {"min_tris": min_tris, "pages": [], "zones": {}}
    zstat = defaultdict(lambda: defaultdict(int))
    for dirname, n in LAYERS:
        blob = open(f"{src}/graphics/assets/{dirname}/{n}.z", "rb").read()
        faces, header = faces_of(blob)
        assert (len(faces), sum(f[0] for f in faces), sum(3 * tris(f) for f in faces)) == header
        for p, page in enumerate(pages_of(faces)):
            row = defaultdict(int)
            row.update(district=n, page=p)
            sizes = {"v1": [], "exact": [], "c04": [], "c04s": []}
            extw = {"v1": 0., "exact": 0., "c04": 0., "c04s": 0.}
            for key, bf in bins_of(page):
                row["tiles"] += 1
                t = sum(tris(f) for f in bf)
                row["tris"] += t
                cuts = {"v1": v1_cut(bf), "exact": exact_cut(bf)}
                cuts["c04"] = compact_cut(cuts["exact"], 192, 40., 2048, 96., bf)   # R2 DEFAULT
                cuts["c04s"] = compact_cut(cuts["exact"], 192, 40., 2048)       # R1 DEFAULT
                for name, segs in cuts.items():
                    row[name] += len(segs)
                    sizes[name] += [s[1] - s[0] for s in segs]
                    extw[name] += sum((s[1] - s[0]) * math.hypot(s[2][3] - s[2][0], s[2][5] - s[2][2]) for s in segs)
                for s in cuts["c04"]:
                    if s[3][0]:
                        row["c04_wet_segs"] += 1
                    if s[3][1]:
                        row["c04_water_segs"] += 1
                    if s[3][2]:
                        row["c04_ribbon_segs"] += 1
                    if s[3][3]:
                        row["c04_ground_segs"] += 1
                    cx, cz = (s[2][0] + s[2][3]) / 2, (s[2][2] + s[2][5]) / 2
                    zb = zone(zones, cx, cz)
                    zs = zstat[str(zb)]
                    zs["segs"] += 1
                    zs["tris"] += s[1] - s[0]
                    zs["wet"] += int(s[3][0])
                    zs["water"] += int(s[3][1])
                    zs["ribbon"] += int(s[3][2])
                    zs["max_xz_m"] = max(zs["max_xz_m"], int(max(s[2][3] - s[2][0], s[2][5] - s[2][2])))
                for f in bf:
                    w, wa, r, g = kind(f)
                    row["water_faces"] += int(wa)
                    row["wet_faces"] += int(w)
                    row["ribbon_faces"] += int(r)
                    row["ground_faces"] += int(g)
            for name in extw:
                row[name + "_diag_m_trimean"] = round(extw[name] / max(1, row["tris"]), 1)
            for name, v in sizes.items():
                row[name + "_tris_p50"] = pct(v, .5)
                row[name + "_tris_p10"] = pct(v, .1)
                row[name + "_tris_p90"] = pct(v, .9)
            report["pages"].append(dict(row))
            print(json.dumps(dict(row)), flush=True)
    report["zones"] = {k: dict(v) for k, v in zstat.items()}
    tot = defaultdict(int)
    for r in report["pages"]:
        for k in ("tiles", "tris", "v1", "exact", "c04", "c04s", "wet_faces", "water_faces", "ribbon_faces", "ground_faces", "c04_wet_segs", "c04_water_segs", "c04_ribbon_segs", "c04_ground_segs"):
            tot[k] += r.get(k, 0)
        for k in ("v1", "exact", "c04", "c04s"):
            tot[k + "_diag_x_tris"] += r[k + "_diag_m_trimean"] * r["tris"]
    for k in ("v1", "exact", "c04", "c04s"):
        tot[k + "_diag_m_trimean"] = round(tot.pop(k + "_diag_x_tris") / max(1, tot["tris"]), 1)
    report["total"] = dict(tot)
    with open(out, "x") as fh:
        json.dump(report, fh, indent=1)
    print("TOTAL", json.dumps(dict(tot)))


if __name__ == "__main__":
    main()
