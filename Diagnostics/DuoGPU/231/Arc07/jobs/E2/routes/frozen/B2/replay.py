"""B2 ability table. Decodes the eight 230 packs on its own, then replays the
archived parent list with the budget in A1/api.md. CPU only."""
import csv, hashlib, json, math, re, zlib
from pathlib import Path
import numpy as np
from caps import CAPS, EXACT, ORDER, paths

HERE = Path(__file__).resolve().parent
O = Path("/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406")
G = O / "work/f230/graphics"
D1 = O / "jobs/D1"
LAYERS = [("atlas150", "01"), ("atlas150", "02"), ("atlas152", "03"), ("atlas152", "04"),
          ("atlas150", "05"), ("atlas152", "06"), ("atlas150", "07"), ("atlas154", "08")]
W, H = 1536, 1081
sha = lambda b: hashlib.sha256(b).hexdigest()
note = {}


def decode(raw):
    """Yield pages as (materials per triangle, points, tiles). Faces own their
    vertices and carry one material byte, so triangles cannot mix materials."""
    assert raw[:8] == b"KOVIK005"
    faces, nv, ni = np.frombuffer(raw, "<u4", 3, 8).tolist()
    at, off = 20, np.empty(faces, np.int64)
    for i in range(faces):
        off[i] = at
        at += 6 + 12 * raw[at] + (12 if 24 <= raw[at + 2] <= 27 else 0)
    buf = np.frombuffer(raw, np.uint8)
    n, detail, k = (buf[off + j].astype(np.int64) for j in range(3))
    assert set(np.unique(n)) <= {3, 4} and detail.max() <= 3 and k.max() < 128
    assert n.sum() == nv and ((n - 2) * 3).sum() == ni
    for size in (12, 4, 9):                    # non-drawn slabs close the stream
        c, = np.frombuffer(raw, "<u4", 1, at); at += 4 + int(c) * size * 4
    assert at == len(raw)
    pts = np.zeros((faces, 4, 3), np.float32)
    byte = np.arange(48)
    for c in (3, 4):
        s = np.flatnonzero(n == c)
        pts[s, :c] = buf[off[s, None] + 6 + byte[:12 * c]].copy().view("<f4").reshape(-1, c, 3)
    first, total = 0, np.cumsum(n)
    while first < faces:
        base = total[first - 1] if first else 0
        # flush happens before the face that sees >= 1,000,000 vertices
        last = min(int(np.searchsorted(total, base + 1_000_000)) + 1, faces)
        s = slice(first, last)
        cell = np.floor(pts[s, 0][:, [0, 2]] / np.float32(448)).astype(np.int64)
        order = np.lexsort((cell[:, 1], cell[:, 0], detail[s]))
        key = np.column_stack((detail[s], cell))[order]
        count = (n[s] - 2)[order]
        ends = np.cumsum(count)
        brk = np.flatnonzero(np.any(key[1:] != key[:-1], 1))
        cuts = np.r_[0, ends[brk], ends[-1]]
        face = np.repeat(order, count) + first
        half = np.arange(len(face)) - np.repeat(ends - count, count)
        yield k[face], pts, face, half, cuts, int(total[last - 1] - base)
        first = last


def rows(p):
    with open(p) as f: return list(csv.DictReader(f))


def load():
    kov = (G / "src/world/kovik.rs").read_text()
    pages = []
    for i, (a, d) in enumerate(LAYERS):
        assert f'district!("{a}", "{d}")' in kov
        b = (G / f"assets/{a}/{d}.z").read_bytes()
        note.setdefault("packs", {})[f"{a}/{d}"] = sha(b)
        for mat, pts, face, half, cuts, nv in decode(zlib.decompress(b)):
            idx = np.array([[0, 1, 2], [0, 2, 3]])[half]
            hit = np.flatnonzero(mat == 31)
            pages.append(dict(page=len(pages) + 1, layer=i + 1, mat=mat, cuts=cuts, nv=nv,
                              width=2 if nv <= 65536 else 4, corners=(pts, face, idx), tri31=pts[face[hit, None], idx[hit]], at31=hit))
    return pages


def windows(p):
    t, shot = p["t"], p["shot"]
    w = ["static"] if p["serial"] == 0 else ["all690"]
    if p["serial"] and shot: w.append(f"shot{p['serial']}")
    if p["serial"] and not shot:
        if t >= 0: w.append("route")
        for name, a, b in (("old", 7.37, 9.6), ("east", 16.3, 17.3), ("low", 18.5, 19.5), ("away", 19.6, 20.6)):
            if a <= t < b: w.append(name)
    return w


def assign(parents, cap, need, legal, width):
    """DP over runs. need(page, a, b) lists (start, end, bad) runs inside a
    parent. Maximise specialised triangles, then fewer changes, then fewer cuts."""
    best = {(None, 0, 0): (0, ())}
    for pi, (page, a, b) in enumerate(parents):
        for ri, (x, y, bad) in enumerate(need(page, a, b) if legal else [(a, b, bool(need.bad(page, a, b)))]):
            nxt = {}
            for (r, ch, cut), (tri, tail) in best.items():
                for q in ("F",) if bad else ("N01", "F"):
                    c2 = ch + (r is not None and q != r)
                    k2 = cut + (ri > 0 and q != r)
                    if c2 > 2 or k2 > cap or (ri > 0 and q != r and x * width(page) % 4): continue
                    v = (tri + (y - x) // 3 * (q == "N01"), tail + ((pi, x, y, q),))
                    s = (q, c2, k2)
                    if s not in nxt or v[0] > nxt[s][0]: nxt[s] = v
            best = nxt
    (_, ch, cut), (tri, path) = min(best.items(), key=lambda z: (-z[1][0], z[0][1], z[0][2], z[0][0] or ""))
    out = []
    for pi, x, y, q in path:
        if out and out[-1][0] == pi and out[-1][3] == q: out[-1][2] = y
        else: out.append([pi, x, y, q])
    return tri, ch, cut, out


def knots():
    src = (D1 / "frozen.rs").read_text(); src = src[src.index("const PATH: [Knot; 8] = ["):]; src = src[:src.index("];")]
    v = [float(x) for x in re.findall(r"-?\d+\.\d*", src)]
    return np.array(v).reshape(8, 12)


def camera(serial):
    """Port of nora.rs at()+camera(). main() checks it against poses.csv."""
    t = round((serial - 1) / 30 * 120) / 120 - 2
    K = knots(); i = min(int(np.searchsorted(K[1:, 0], t, "left")), 6); a, b = K[i], K[i + 1]
    h = b[0] - a[0]; u = (t - a[0]) / h
    c0, c1, c2 = a[1:4], h * a[4:7], .5 * h * h * a[7:10]
    d, e, f = b[1:4] - c0 - c1 - c2, h * b[4:7] - c1 - 2 * c2, h * h * b[7:10] - 2 * c2
    c3, c4, c5 = 10 * d - 4 * e + .5 * f, -15 * d + 7 * e - f, 6 * d - 3 * e + .5 * f
    p = c0 + u * (c1 + u * (c2 + u * (c3 + u * (c4 + u * c5))))
    v = (c1 + u * (2 * c2 + u * (3 * c3 + u * (4 * c4 + u * 5 * c5)))) / h
    ease = u ** 3 * (10 + u * (-15 + 6 * u)); pan = [0., -3.2, 2.15, 1., 1.5, 2.25, 0., 0.]
    pitch = math.radians(a[11] + ease * (b[11] - a[11]))
    yaw = math.atan2(v[0], -v[2]) + math.radians(pan[i] + ease * (pan[i + 1] - pan[i]))
    back = np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
    eye = p + 30.5 * back; f = -back
    s = np.cross(f, [0, 1, 0]); s /= np.linalg.norm(s)
    return eye, s, np.cross(s, f), f, p


def raster31(tri, serial):
    """Pixel centres inside the 96 triangles, no occlusion. f32 perspective."""
    eye, s, u, f, _ = camera(serial)
    q = 1 / math.tan(math.radians(39) / 2)
    hits = exact = near = tris = 0
    for t in tri.astype(np.float64):
        v = t - eye
        z = v @ f
        if (z <= .55).any(): near += (z > .55).any(); continue
        x = (v @ s * q / (2853 / 2007) / z * .5 + .5) * W
        y = (.5 - v @ u * q / z * .5) * H
        ax, bx = max(0, math.ceil(x.min() - .5)), min(W - 1, math.floor(x.max() - .5))
        ay, by = max(0, math.ceil(y.min() - .5)), min(H - 1, math.floor(y.max() - .5))
        area = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if ax > bx or ay > by or area == 0: continue
        px, py = np.meshgrid(np.arange(ax, bx + 1) + .5, np.arange(ay, by + 1) + .5)
        e = [((x[(i + 2) % 3] - x[(i + 1) % 3]) * (py - y[(i + 1) % 3]) - (y[(i + 2) % 3] - y[(i + 1) % 3]) * (px - x[(i + 1) % 3])) / area for i in range(3)]
        ok = (e[0] > 0) & (e[1] > 0) & (e[2] > 0)
        if not ok.any(): continue
        tris += 1
        iw = [e[i][ok].astype(np.float32) / np.float32(z[i]) for i in range(3)]
        den = iw[0] + iw[1] + iw[2]
        w = (iw[0] * np.float32(31) + iw[1] * np.float32(31) + iw[2] * np.float32(31)) / den
        assert (np.rint(w) == 31).all()
        hits += len(w); exact += int((w == 31).sum())
    return hits, exact, near, tris


def table(path, head, data):
    with open(HERE / path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(head); w.writerows(data)


def main():
    global POSE
    pages = load()
    P = {p["page"]: p for p in pages}
    # ---- independent decode against the archived tables
    old = rows(D1 / "tiles.csv")
    mine = [(p["page"], i, int(a) * 3, int(b) * 3) for p in pages for i, (a, b) in enumerate(zip(p["cuts"], p["cuts"][1:]), 1)]
    base = {}
    for r in old: base.setdefault(int(r["page"]), int(r["tile"]))
    assert mine == [(int(r["page"]), int(r["tile"]) - base[int(r["page"])] + 1, int(r["first_index"]), int(r["end_index"])) for r in old]
    count = {(p["page"], int(m)): int(c) for p in pages for m, c in zip(*np.unique(p["mat"], return_counts=True))}
    assert count == {(int(r["page"]), int(r["material"])): int(r["triangles"]) for r in rows(D1 / "materials.csv")}
    note["decode"] = dict(pages=len(pages), tiles=len(mine), triangles=sum(len(p["mat"]) for p in pages), matches_D1=True)
    # ---- capability sets
    tiles, sets = [], {}
    for p in pages:
        ms = sorted({int(m) for m in p["mat"]})
        sets[p["page"]] = set().union(*(CAPS[m] for m in ms))
        for i, (a, b) in enumerate(zip(p["cuts"], p["cuts"][1:])):
            t = p["mat"][a:b]; u = sorted({int(m) for m in t})
            c = set().union(*(CAPS[m] for m in u))
            tiles.append([p["page"], base[p["page"]] + i, a * 3, b * 3, int((t == 31).sum()), " ".join(map(str, u)),
                          " ".join(x for x in ORDER if x in c)])
    table("tiles.csv", "page tile first_index end_index n31 materials capabilities".split(), tiles)
    table("pages.csv", "page layer vertices width triangles tiles tiles31 n31 materials capabilities absent".split(),
          [[p["page"], p["layer"], p["nv"], p["width"], len(p["mat"]), len(p["cuts"]) - 1,
            sum(1 for t in tiles if t[0] == p["page"] and t[4]), len(p["at31"]),
            " ".join(str(m) for m in sorted({int(m) for m in p["mat"]})),
            " ".join(x for x in ORDER if x in sets[p["page"]]), " ".join(x for x in ORDER if x not in sets[p["page"]])] for p in pages])
    # ---- frames
    frames = {0: dict(serial=0, t=-3., shot=0, parents=[])}
    POSE = {}
    for l in csv.reader(open(D1 / "poses.csv")):
        s = int(l[0]); frames[s] = dict(serial=s, t=float(l[1]), shot=int(float(l[2])), parents=[]); POSE[s] = list(map(float, l[3:]))
    edges = {q: {int(c) * 3 for c in P[q]["cuts"]} for q in P}
    for r in csv.DictReader(open(D1 / "parent.csv")):
        q, a, b = int(r["page"]), int(r["first_index"]), int(r["end_index"])
        assert a < b and {a, b} <= edges[q]
        frames[int(r["serial"])]["parents"].append((q, a, b))
    assert len(frames) == 691 and frames[0]["parents"] == [(q, 0, len(P[q]["mat"]) * 3) for q in P]
    spans = {q: [(int(a) * 3, int(b) * 3) for a, b in zip(P[q]["cuts"], P[q]["cuts"][1:])] for q in P}
    marks = {q: {t[2] for t in tiles if t[0] == q and t[4]} for q in P}
    width = lambda q: P[q]["width"]

    def need(q, a, b):
        out = []
        for x, y in spans[q]:
            if x < a or y > b: continue
            bad = x in marks[q]
            if out and out[-1][2] == bad: out[-1][1] = y
            else: out.append([x, y, bad])
        return out
    need.bad = lambda q, a, b: any(z[2] for z in need(q, a, b))
    route, per = [], []
    page31 = {q for q in P if marks[q]}
    for s, fr in frames.items():
        ps = fr["parents"]; tot = sum(b - a for _, a, b in ps) // 3
        for level in ("L0", "L1-0", "L1-10"):
            if level == "L0":
                seg = [[i, a, b, "F" if q in page31 else "N01"] for i, (q, a, b) in enumerate(ps)]
                tri = sum((b - a) // 3 for _, a, b, h in seg if h == "N01")
                ch, cut = sum(x[3] != y[3] for x, y in zip(seg, seg[1:])), 0
            else:
                cap = len(ps) // 10 if level == "L1-10" else 0
                tri, ch, cut, seg = assign(ps, cap, need, level == "L1-10", width) if ps else (0, 0, 0, [])
                assert cut <= cap
            assert ch <= 2 and len(seg) == len(ps) + cut
            # exact cover, original order, no 31 tile on a N01 hint
            at = {}
            for i, a, b, h in seg:
                assert at.get(i, ps[i][1]) == a and (h == "F" or not need.bad(ps[i][0], a, b))
                at[i] = b
                route.append([level, s, i, ps[i][0], a, b, h, "F", (b - a) // 3])
            assert [at[i] for i in range(len(ps))] == [b for *_, b in ps]
            per.append([level, s, fr["t"], fr["shot"], len(ps), cut, tot, tri, "" if not tot else round(100 * tri / tot, 5), 0, ch, 0])
    table("routes.csv", "level serial parent page first_index end_index hint route triangles".split(), route)
    table("frames.csv", "level serial t shot parents extra_draws triangles hint_triangles hint_pct route_triangles hint_changes route_changes".split(), per)
    # ---- windows, and the theoretical price of deleting each other capability at L0
    names = ["static", "all690", "route", "old", "east", "low", "away", "shot325", "shot565"]
    win = {n: {s for s, f in frames.items() if n in windows(f)} for n in names}
    out = []
    for level in ("L0", "L1-0", "L1-10"):
        for n in names:
            r = [x for x in per if x[0] == level and x[1] in win[n]]
            T, C = sum(x[6] for x in r), sum(x[7] for x in r)
            out.append([level, n, len(r), sum(not x[4] for x in r), sum(x[4] for x in r), sum(x[5] for x in r), T, C, round(100 * C / T, 5) if T else "", 0,
                        max(x[10] for x in r), sum(x[10] > 0 for x in r), 0, "", "", "", ""])
    table("summary.csv", "level window frames empty_frames parents extra_draws triangles hint_triangles hint_pct proved_route_triangles hint_changes_max frames_with_change route_changes visible_samples pso_switches compile_change warm_resident_cost".split(), out)
    out = []
    for c in ORDER:
        free = {q for q in P if c not in sets[q]}
        row = [c, len(free), " ".join(map(str, sorted(free)))]
        for n in ("static", "route", "old", "east", "low"):
            T = C = 0; worst = 0
            for s in win[n]:
                ps = frames[s]["parents"]; h = [q in free for q, *_ in ps]
                T += sum(b - a for _, a, b in ps); C += sum(b - a for (q, a, b), z in zip(ps, h) if z)
                worst = max(worst, sum(x != y for x, y in zip(h, h[1:])))
            row += [round(100 * C / T, 5), worst]
        out.append(row)
    table("absent.csv", ["capability", "pages_without", "page_list"] + [f"{n}_{x}" for n in ("static", "route", "old", "east", "low") for x in ("pct", "max_changes")], out)
    gap = max(float(np.abs(np.r_[c[4], c[0]] - POSE[s]).max()) for s in POSE for c in (camera(s),))
    assert gap <= .001; note["pose_gap"] = gap
    # ---- projected centres of real 31 faces, not proof of visibility
    tri = np.concatenate([p["tri31"] for p in pages]); q, = page31
    tile31 = [(t[1], int(t[2]), int(t[3]), int(t[4])) for t in tiles if t[4]]
    out = []
    for s, fr in frames.items():
        if not s: continue
        sel = np.zeros(len(tri), bool)
        for g, a, b in fr["parents"]:
            if g == q: sel |= (P[q]["at31"] * 3 >= a) & (P[q]["at31"] * 3 < b)
        if sel.any(): out.append([s, fr["t"], fr["shot"], int(sel.sum()), *raster31(tri[sel], s)])
    table("positive31.csv", "serial t shot submitted31 centres exact31 near_clipped triangles_with_centre".split(), out)
    lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    note["page31"] = dict(pages=sorted(page31), tiles=tile31, triangles=len(tri), lo=lo.tolist(), hi=hi.tolist())
    # material stream for the Rust gate timing/controls
    with open(HERE / "tmp/materials.bin", "wb") as f:
        for p in pages: f.write(np.uint32(len(p["mat"])).tobytes()); f.write(p["mat"].astype(np.int8).tobytes())
    note["outputs"] = {f.name: sha(f.read_bytes()) for f in sorted(HERE.glob("*.csv")) if f.name != "visible31.csv"}
    (HERE / "result.json").write_text(json.dumps(note, indent=1, default=int) + "\n")
    print(json.dumps(note["decode"]), json.dumps(note["page31"], default=int))


if __name__ == "__main__": main()
