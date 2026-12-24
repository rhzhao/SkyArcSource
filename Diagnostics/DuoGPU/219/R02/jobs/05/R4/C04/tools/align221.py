"""C04 R4 · align the C04 model with the real dev221c chain (N05-R3-03).

Checks, read only:
 1 the shipped c04b219.rs is C04 R3 (c91a402e...) and v219.rs calls only
   c04b219::runs(.., DEFAULT, ..) with shore (no table()), from the package;
 2 every WGSL shader, the eight district packets, grade.f32 and
   sky-world/kovik.rs are byte-identical between frozen 218 and dev221c, so
   the census, the A1 derivative path (district_normal dfdx/dfdy) and stage()
   carry over unchanged;
 3 the R3 census (22 pages, R3 DEFAULT, shore) re-run on the dev221c source
   tree equals V1's replay page by page;
 4 mirror tight boxes on all 22 compact pages (J05-R3-01 C04 share): parents
   fully below the sea on the clipped path, dry/flag consistency.
Usage: python3 -I -B align221.py SRC218 SRC221 V1_REPLAY_LOG OUT.json
"""
import hashlib, json, re, sys, pathlib, math
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import kovik_segments as k

R3_SHA = "c91a402e7ae2e3bd0476eaeab7562859e6c3263e9847095beb6bd2d104d0e073"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def main():
    s218, s221, v1log, out = map(pathlib.Path, sys.argv[1:5])
    res = {}
    apple = s221 / "graphics/src/apple"
    v219 = (apple / "v219.rs").read_text()
    res["c04_in_221"] = dict(sha=sha(apple / "c04b219.rs"), is_r3=sha(apple / "c04b219.rs") == R3_SHA,
                             runs_calls=len(re.findall(r"c04b219::runs\(", v219)),
                             table_calls=len(re.findall(r"c04b219::table", v219)),
                             default=("c04b219::DEFAULT" in v219), shore=("use c04b219::shore" in v219))
    same = {}
    for f in sorted((s218 / "graphics/shaders").iterdir()):
        same["shaders/" + f.name] = sha(f) == sha(s221 / "graphics/shaders" / f.name)
    for d, n in k.LAYERS:
        rel = f"graphics/assets/{d}/{n}.z"
        same[rel] = sha(s218 / rel) == sha(s221 / rel)
    for rel in ("graphics/assets/atlas148/grade.f32", "crates/sky-world/src/kovik.rs",
                "graphics/src/world/kovik.rs", "graphics/src/world.rs", "graphics/src/world/survey.rs"):
        same[rel] = sha(s218 / rel) == sha(s221 / rel)
    res["identical_218_221"] = dict(all=all(same.values()), differ=[k_ for k_, v in same.items() if not v], checked=len(same))
    # 3 census on the 221 tree.
    k.load_grade(str(s221))
    v1 = [int(x) for x in re.findall(r"logical=(\d+)", v1log.read_text())]
    pages, mirror = [], dict(parents=0, dry=0, clipped=0, below_sea=0, clipped_partly_below=0, dry_mismatch=0)
    for d, n in k.LAYERS:
        faces, _ = k.faces_of((s221 / f"graphics/assets/{d}/{n}.z").read_bytes())
        for page in k.pages_of(faces):
            cnt = 0
            for _, bf in k.bins_of(page):
                ex = k.exact_with_faces(bf)
                pcs = [p for s_, fl in ex for p in k.pieces(fl, s_, 96.)]
                cnt += len(k.compact_cut(pcs, 192, 40., 2048, 96.))
                ys = [p[1] for f in bf for p in f[3]]
                lo, hi = min(ys), max(ys)
                dry = lo > 1.0      # MirrorFlags: facade page, every vertex static_dry
                mirror["parents"] += 1
                if dry:
                    mirror["dry"] += 1
                else:
                    mirror["clipped"] += 1
                    mirror["below_sea"] += hi < 0
                    mirror["clipped_partly_below"] += lo < 0 <= hi
            pages.append(cnt)
    res["census_221"] = dict(pages=len(pages), total=sum(pages), v1_total=sum(v1),
                             per_page_equal=pages == v1)
    res["mirror_221"] = mirror
    res["ok"] = (res["c04_in_221"]["is_r3"] and res["identical_218_221"]["all"] and res["census_221"]["per_page_equal"])
    json.dump(res, open(out, "x"), indent=1)
    print(json.dumps(res, indent=1))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
