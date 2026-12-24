"""C03 R4links · read-only static check of the real 222 package source for the
upload-evidence fields named in C06-R3-05 (four items), C06-R3-08 and
M4-R3-06/07. Writes nothing; prints JSON; exit 0 always (status per item).

    python3 -I -B check222.py [--src D/packages/dry222a/proof/src] [--mix D/work/mix-dry222a]
"""
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
D = next(p for p in HERE.parents if (p / "baseline/A1.sha256").is_file())


def arg(name, default):
    return pathlib.Path(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


SRC = arg("--src", D / "packages/dry222a/proof/src") / "graphics/src"
MIX = arg("--mix", D / "work/mix-dry222a")


def read(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fn_body(text, head):
    i = text.find(head)
    if i < 0:
        return ""
    j = text.find("{", i)
    d = 0
    for k in range(j, len(text)):
        d += {"{": 1, "}": -1}.get(text[k], 0)
        if d == 0:
            return text[j:k + 1]
    return ""


def main():
    out = {"src": str(SRC), "items": {}}
    glue, evid, c05 = read("apple/dyn219.rs"), read("apple/dyn219_evidence.rs"), read("world/dyn219.rs")
    scene, trace, lab = read("apple/scene.rs"), read("apple/trace.rs"), read("apple/lab218.rs")
    files = {"glue": sha(SRC / "apple/dyn219.rs"), "evidence": sha(SRC / "apple/dyn219_evidence.rs"),
             "c05": sha(SRC / "world/dyn219.rs")}
    try:
        recorded = json.loads((MIX / "dynamic-src.json").read_text())
        files["matches_mix_record"] = {
            "glue": files["glue"] == recorded.get("jobs/01/R4dynB/C03/src/dyn219.rs"),
            "evidence": files["evidence"] == recorded.get("jobs/CORE/R4dyn/C01/dyn219_evidence.rs"),
            "c05": files["c05"] == recorded.get("jobs/CORE/R4dyn/C05/dynamic/dyn219.rs"),
        }
    except OSError as e:
        files["matches_mix_record"] = f"unavailable: {e}"
    out["files"] = files
    it = out["items"]

    # C06-R3-05 (1): one fixed region list for every mode.
    reg = fn_body(c05, "pub fn regions() ->")
    method = fn_body(c05, "pub fn regions(&self)")
    fixed = '("old", ol, oh), ("near", nl, nh), ("far", fl, fh)' in reg and method.strip("{} \n") == "regions()"
    uses = "c05::with(|d| d.regions())" in glue
    it["C06-R3-05.1 regions"] = {"status": "resolved" if fixed and uses else "OPEN",
                                 "evidence": "C05 regions() is a constant old/near/far list; the method returns it; C03 glue builds Collector from it"}

    # C06-R3-05 (2): material class from paint.w, colour digested, same Mesh for main/mirror.
    cls = "v.paint[3].clamp(0., 255.) as u8" in glue and ".part as i8" not in glue
    paint_tab = 'c.table(Channel::Material, &format!("{name}/paint"), rows(&paint), 16);' in glue
    closure = scene[scene.find("world::kovik::districts(&mut city, |m| {"):][:600]
    order = [closure.find(x) for x in ("super::dyn219::page(&m);", "b.add(&m, false)", "Geometry::district(d, m)")]
    same_mesh = all(o >= 0 for o in order) and order == sorted(order) and "m =" not in closure.split("pages.push")[0].replace("|m|", "")
    mirror_same = "for m in &self.city" in scene and "facade_mirror" in scene
    it["C06-R3-05.2 paint"] = {
        "status": "resolved-by-construction" if cls and paint_tab and same_mesh and mirror_same else "OPEN",
        "evidence": {"class_from_paint_w": cls, "paint_table_per_page": paint_tab,
                     "page_before_add_and_upload_same_binding": same_mesh, "mirror_draws_same_city_geometry": mirror_same},
        "note": "main and mirror draw the one Geometry uploaded from the digested Mesh; colour lives in Material district/*/paint, not in the Main/Mirror position digest"}

    # C06-R3-05 (3): district page boundaries move with remove/rebuild (1,000,000-vertex flush).
    flush = "batch.vertices.len() >= 1_000_000" in read("world/kovik.rs")
    per_page = '"district/{i}"' in glue or 'format!("district/{i}")' in glue
    it["C06-R3-05.3 pages"] = {"status": "OPEN in C01 compare; use merge219.py" if flush and per_page else "check",
                               "evidence": {"flush_at_1M_vertices": flush, "glue_names_pages_district_i": per_page}}

    # C06-R3-05 (4): BLAS expectation.
    blas_exp = "for ch in [Channel::Main, Channel::Mirror, Channel::Shadow, Channel::Blas]" in glue
    filters = all(x in trace for x in ("let Some(p) = solid(&v) else { continue };",
                                       "let Some(surface) = building_surface(&v, p) else",
                                       "let tier = trace_tier(class, self.cap, &v[0]);",
                                       "self.classes[self.open].clear();"))
    it["C06-R3-05.4 blas"] = {"status": "OPEN (C03 glue passes ±3245 to Blas); ignore expect/blas, see blas_expect patch" if blas_exp and filters else "check",
                              "evidence": {"glue_expect_includes_blas": blas_exp, "trace_filters_solid_surface_tier_fit": filters}}

    # C06-R3-08: shells, cross-packet keep-old, prefixes.
    shell_exact = "[s[8], s[9], s[10]].map(f32::to_bits) == from.map(f32::to_bits)" in c05
    face = fn_body(c05, "pub fn face(")
    early_paint = "let f = self.paint(f, false);" in face
    rel = fn_body(c05, "fn release(")
    late_check = "p.apply = false" in rel
    prefix = ('PREFIX: &str = "PUB219 "' in evid, 'format!("DYN219 {l}")' in c05, 'eprintln!("DYN219 {{' in glue)
    it["C06-R3-08"] = {
        "shells": "OPEN: exact-bit tint match; C05 real-test paint run reports shells painted 0" if shell_exact else "check",
        "cross_packet_keep_old": "OPEN: non-K06 faces are painted as decoded, the K06 check runs later in release()" if early_paint and late_check else "check",
        "prefixes": "resolved (C01 PUB219, C05/C03 DYN219)" if all(prefix) else f"check {prefix}"}

    # M4-R3-06/07: C03 fields that M5 consumes.
    it["M4-R3-06/07 C03 fields"] = {
        "seal_version_2": "pub(super) const SEAL_VERSION: u32 = 2;" in lab,
        "content_trial_only": "TRIAL.get().copied().unwrap_or(false) || RECOVER.get().copied().unwrap_or(false) || diag_on()" in lab,
        "stale_lines": all(x in lab for x in ("Duo219 stale content", "Duo219 stale resources")),
        "summary_line": 'format!("Duo219 requested={} actual={}"' in lab,
        "dynphoto_crc_of_json": "DYNPHOTO219" in glue and "crc32(body.as_bytes())" in glue,
        "json_create_new": ".create_new(true)" in glue,
    }
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()
