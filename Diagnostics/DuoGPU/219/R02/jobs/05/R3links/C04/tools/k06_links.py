"""C04 links for C05 · K06-340 ownership, untouched neighbours, shared-material
boundary and alignment, from the real frozen 218 packets (read only).

Independent of C05's OWN11 proof: re-derives every claim from C04's own
building rule (bit-identical corners after -0 fold) and C04 R3 DEFAULT runs
(wet line shore()), replaying append_city paging and Mesh::cluster binning.
Usage: python3 -I -B k06_links.py SRC218 OUT.json
"""
import json, math, struct, sys, pathlib
from collections import Counter, defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

FIRST, LAST = 465_473, 467_098           # C05 fixture.py / OWN11
TRIANGLES, DETAIL0 = 3245, 843
DISTRICT = ("atlas152", "06")
RT_OUT = set(range(24, 29)) | {31, 46, 47, 51, 52}   # trace.rs building_surface returns None
GLASS = {32, 37, 63}                                  # facade_glass (G2 mask)
WINDOW_NORMAL = set(range(54, 61))                    # append_city stores a real normal
WINDOWS = set(range(1, 6))                            # pane reflection branch


def key(p):
    return struct.pack("<3f", *k.fold(p))


def runs_of(bf):
    ex = k.exact_with_faces(bf)
    pieces = [p for s, fl in ex for p in k.pieces(fl, s, 96.)]
    return k.compact_cut(pieces, 192, 40., 2048, 96.)


def page_runs(page):
    """Per page: list of (bin key, [runs as tuples of face ordinals])."""
    out = []
    for bk, bf in k.bins_of(page):
        rs = runs_of(bf)
        tri_of = []
        for f in bf:
            tri_of += [f[4]] * k.tris(f)
        seq = []
        for r in rs:
            ords = tuple(dict.fromkeys(tri_of[r[0]:r[1]]))
            seq.append((ords, r[3]))
        out.append((bk, seq))
    return out


def main():
    src, out = sys.argv[1], sys.argv[2]
    k.load_grade(src)
    faces, _ = k.faces_of(open(f"{src}/graphics/assets/{DISTRICT[0]}/{DISTRICT[1]}.z", "rb").read())
    faces = [f + (i,) for i, f in enumerate(faces)]          # f[4] = packet ordinal
    own = [f for f in faces if FIRST <= f[4] <= LAST]
    res = {}
    # 1 OWN11 constants.
    tris = sum(k.tris(f) for f in own)
    d0 = sum(k.tris(f) for f in own if f[1] == 0)
    res["own11"] = dict(records=len(own), triangles=tris, detail0_tris=d0,
                        ok=(tris, d0) == (TRIANGLES, DETAIL0))
    # 2 Corner welding to neighbours (packet-wide).
    ocorner = {key(p) for f in own for p in f[3]}
    welded = [f[4] for f in faces if not (FIRST <= f[4] <= LAST) and any(key(p) in ocorner for p in f[3])]
    res["welded_neighbours"] = dict(count=len(welded), first=welded[:10],
                                    within_600=sum(1 for o in welded if FIRST - 600 <= o <= LAST + 600))
    # Exact building runs over the owner in packet order.
    comps, cur = 0, set()
    for f in own:
        ks = {key(p) for p in f[3]}
        if not (cur & ks):
            comps += 1
            cur = set()
        cur |= ks
    res["owner_contiguous_buildings_packet_order"] = comps
    # 3 Pages, parents and runs touched by the owner.
    pages = list(k.pages_of(faces))
    pidx = next(i for i, pg in enumerate(pages) if any(FIRST <= f[4] <= LAST for f in pg))
    page = pages[pidx]
    before = page_runs(page)
    touched, mixed, owner_runs, run_total = set(), 0, 0, 0
    for bi, (bk, seq) in enumerate(before):
        for ords, cls in seq:
            run_total += 1
            o = sum(1 for x in ords if FIRST <= x <= LAST)
            if o:
                touched.add(bi)
                owner_runs += 1
                mixed += o != len(ords)
    res["placement"] = dict(district="06", page_in_district=pidx, pages_in_district=len(pages),
                            parents_in_page=len(before), parents_touched=sorted(touched),
                            runs_in_page=run_total, runs_with_owner=owner_runs, runs_mixed_with_neighbours=mixed)
    # 4 Remove the owner and diff runs (content = ordered face ordinals + class).
    after = page_runs([f for f in page if not (FIRST <= f[4] <= LAST)])
    old = Counter((bk, ords, cls) for bk, seq in before for ords, cls in seq)
    new = Counter((bk, ords, cls) for bk, seq in after for ords, cls in seq)
    reused = sum((old & new).values())
    res["remove_diff"] = dict(runs_before=sum(old.values()), runs_after=sum(new.values()),
                              reused_identical=reused, rebuilt_or_new=sum(new.values()) - reused,
                              dropped=sum(old.values()) - reused,
                              parents_before=len(before), parents_after=len(after),
                              other_compact_pages_untouched=21)  # 22 compact pages map-wide (V1 replay), one edited
    # 5 Alignment after removal.
    removed_idx = 3 * tris
    res["alignment"] = dict(removed_indices=removed_idx, odd_shift=removed_idx % 2 == 1,
                            page_vertices=sum(f[0] for f in page),
                            page_index_width=2 if sum(f[0] for f in page) <= 65536 else 4,
                            note="u32 page: parity irrelevant; on a u16 page an odd shift flips every later parent start")
    # 6 Shared-material boundary.
    mats = Counter()
    for f in own:
        mats[f[2]] += k.tris(f)
    users = defaultdict(int)
    for d, n in k.LAYERS:
        fs = faces if (d, n) == DISTRICT else k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())[0]
        for f in fs:
            if f[2] in mats:
                users[f[2]] += 1
    cls = lambda m: [t for t, s in (("rt_excluded", RT_OUT), ("glass", GLASS), ("window_normal", WINDOW_NORMAL),
                                     ("window", WINDOWS), ("c04_water", {31}), ("c04_ground", {46, 48, 50, 51, 52, 65, 66, 67}),
                                     ("c04_ribbon", set(range(24, 29)))) if m in s]
    res["materials"] = {str(m): dict(owner_tris=t, map_faces=users[m], classes=cls(m)) for m, t in sorted(mats.items())}
    pools = 0
    for d, n in k.LAYERS:
        fs = faces if (d, n) == DISTRICT else k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())[0]
        pools += sum(1 for f in fs if f[2] in (51, 52))
    res["pool_faces_51_52_map"] = pools
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
