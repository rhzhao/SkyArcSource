//! Fixed part number for the city pages of Dev. `FacadeVertex::supports` admits
//! a page only if every part is 3.5, so the compiler can drop all other
//! materials. The text is derived from the scene at start-up, there is no second
//! copy. A1 does not read this file, night and twilight renderers do not use it.
//!
//! The position and the normal still read the interpolated part. With a constant
//! there the compiler may regroup `local + (eye + origin)` with the code behind
//! it. The last bit then moves, and `floor()` picks another room or panel.

pub(super) const ENTRIES: [&str; 2] = ["page_fs", "mirror_page_fs"];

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
";

// The same HEAD is used by readiness and conversion. The renderer only
// consumes checked_source, even on the unmodified fallback path.
pub(super) fn specializable(scene: &str) -> bool {
    scene.matches(HEAD).count() == 1
}

pub(super) fn checked_source(scene: &str) -> Option<String> {
    specializable(scene).then(|| scene.replacen(HEAD, TAGGED, 1) + PAGES)
}

#[cfg(test)]
pub(super) fn source(scene: &str) -> String {
    checked_source(scene).expect("test scene must support City pages")
}

#[test]
fn city_pages_only_add_entries() {
    let scene = super::scene_source();
    let pages = source(&scene);
    assert_eq!(pages.strip_suffix(PAGES).unwrap().replacen(TAGGED, HEAD, 1), *scene);
    assert!(ENTRIES.iter().all(|e| pages.contains(&format!("@fragment fn {e}("))));
}
