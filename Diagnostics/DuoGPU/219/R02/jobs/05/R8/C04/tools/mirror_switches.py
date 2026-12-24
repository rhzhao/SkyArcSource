"""C04 R8 · J05-R7-01: mirror dry/clipped interleaving per compact page (all
parents selected = worst case). MirrorFlags for facade pages: dry iff every
indexed vertex has y > 1.0 (survey.rs static_dry). mirror_runs merges only
adjacent parents with the same flag. Reports per page: parents, dry, wet,
mirror draws, pipeline switches, the deferred-bind count under the
conservative rule (switch = scope end) and page 3 (short u16, odd parents).
Read only. Usage: python3 -I -B mirror_switches.py SRC221 OUT.csv"""
import csv, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k


def main():
    src, out = sys.argv[1:3]
    rows, page_no = [], 0
    for d, n in k.LAYERS:
        faces, _ = k.faces_of(open(f"{src}/graphics/assets/{d}/{n}.z", "rb").read())
        for page in k.pages_of(faces):
            page_no += 1
            verts = sum(f[0] for f in page)
            flags, starts, at = [], [], 0
            for _, bf in k.bins_of(page):
                flags.append(all(p[1] > 1.0 for f in bf for p in f[3]))
                starts.append(at); at += 3 * sum(k.tris(f) for f in bf)
            draws = 1 + sum(1 for a, b in zip(flags, flags[1:]) if a != b) if flags else 0
            switches = draws - 1 if draws else 0
            rows.append(dict(page=page_no, district=n, vertices=verts, short=int(verts <= 65536),
                             odd_parent_starts=sum(1 for s in starts if s % 2) if verts <= 65536 else 0,
                             parents=len(flags), dry=sum(flags), wet=len(flags) - sum(flags),
                             mirror_draws=draws, switches=switches,
                             binds_conservative=draws, binds_if_layout_proven=1 if draws else 0))
    with open(out, "x", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    t = {k_: sum(r[k_] for r in rows) for k_ in ("parents", "dry", "wet", "mirror_draws", "switches")}
    print(len(rows), t)
    for r in rows:
        if r["wet"] or r["short"]:
            print(r)


if __name__ == "__main__":
    main()
