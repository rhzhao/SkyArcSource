//! Fixed part numbers for the Dev pages module: city pages (`FacadeVertex::supports`
//! admits only `part=3.5`) and main foreground terrain (`land_vs` hardcodes `part=0.`).
//! The text is derived from the scene at start-up, there is no second copy. A1 does not
//! read this file, night and twilight renderers do not use it.
//!
//! The position and the normal still read the interpolated part. With a constant
//! there the compiler may regroup `local + (eye + origin)` with the code behind
//! it. The last bit then moves, and `floor()` picks another room or panel.

pub(super) const ENTRIES: [&str; 2] = ["page_fs", "mirror_page_fs"];
pub(super) const GROUND: &str = "ground_fs";

pub(super) fn has(entry: &str) -> bool {
    ENTRIES.contains(&entry) || entry == GROUND
}

const LAND_VS: &str = "@vertex fn land_vs(v:MeshIn)->Surface{
 let p=v.p-g.origin.xyz;
 let payload=vec4f(terrain_irradiance(v.p,v.n),grove_occlusion(v.c,v.p));
 return Surface(g.vp*vec4f(p,1.),p,v.n,payload,v.p,0.,vec2f(0.));
}";
const HEAD: &str = "fn landscape(s:Surface)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),s.part==3.5);
 var n=district_normal(s.n,s.local,s.part==3.5);";
const TAGGED: &str = "fn landscape(s:Surface)->vec4f{return tagged(s,s.part);}
fn tagged(s:Surface,tag:f32)->vec4f{
 let p=select(s.local,s.local+(g.eye.xyz+g.origin.xyz),tag==3.5);
 var n=district_normal(s.n,s.local,tag==3.5);";
const PAGES: &str = "
@fragment fn page_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=3.5;return tagged(f,s.part);}
@fragment fn mirror_page_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    var f=s;f.part=3.5;return tagged(f,s.part);
}
@fragment fn ground_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=0.;return tagged(f,s.part);}
";

pub(super) fn source(scene: &str) -> String {
    assert_eq!(scene.matches(HEAD).count(), 1, "city pages: the start of landscape() changed");
    assert_eq!(scene.matches(LAND_VS).count(), 1, "ground page: land_vs no longer fixes part=0");
    scene.replacen(HEAD, TAGGED, 1) + PAGES
}

#[test]
fn city_pages_only_add_entries() {
    let scene = super::scene_source();
    let pages = source(&scene);
    assert_eq!(pages.strip_suffix(PAGES).unwrap().replacen(TAGGED, HEAD, 1), *scene);
    for e in [ENTRIES[0], ENTRIES[1], GROUND] {
        assert!(has(e) && pages.contains(&format!("@fragment fn {e}(")));
    }
    assert!(!has("land_fs") && !has("mirror_land_fs"));
}
