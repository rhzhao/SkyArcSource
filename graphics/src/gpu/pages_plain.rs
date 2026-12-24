//! Fixed part number for the city pages of Dev. `FacadeVertex::supports` admits
//! a page only if every part is 3.5, so the compiler can drop all other
//! materials. The text is derived from the scene at start-up, there is no second
//! copy. A1 does not read this file, night and twilight renderers do not use it.
pub(super) const ENTRIES: [&str; 2] = ["page_fs", "mirror_page_fs"];

const PAGES: &str = "
@fragment fn page_fs(s:Surface)->@location(0) vec4f{var f=s;f.part=3.5;return landscape(f);}
@fragment fn mirror_page_fs(s:Surface)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    var f=s;f.part=3.5;return landscape(f);
}
";

pub(super) fn source(scene: &str) -> String {
    [scene, PAGES].concat()
}

#[test]
fn city_pages_only_add_entries() {
    let scene = super::scene_source();
    let pages = source(&scene);
    assert_eq!(pages.strip_suffix(PAGES), Some(&*scene));
    assert!(ENTRIES.iter().all(|e| pages.contains(&format!("@fragment fn {e}("))));
}
