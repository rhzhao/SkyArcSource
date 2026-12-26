//! SKY261_C6_KEY: opt-in first-corner attributes for district pages. Mac Dev
//! only. Two halves that belong together: an index stream whose free corners
//! read any vertex at their place, and a shader that never looks at the
//! attributes of those corners. A page has both or neither.
use super::{FacadeVertex, Mesh};
#[path = "c6_key_core.rs"]
mod core;
#[path = "c6_key_order.rs"]
mod order;

pub(super) const VS: &str = "facade_key_vs";
/// Main view, and mirror where the water line cuts.
pub(super) const ENTRIES: [&str; 2] = ["facade_key_fs", "mirror_key_fs"];
const COMMON: &str = include_str!("c6_key.wgsl");
const DAY: &str = "
fn key_shade(s:KeyOut)->vec4f{var f=key_surface(s);f.part=3.5;return tagged(f,s.part);}";
const NIGHT: &str = "
fn key_shade(s:KeyOut)->vec4f{return landscape(key_surface(s));}";
const FRAGMENTS: &str = "
@fragment fn facade_key_fs(s:KeyOut)->@location(0) vec4f{return key_shade(s);}
@fragment fn mirror_key_fs(s:KeyOut)->@location(0) vec4f{
    if s.p.y+g.origin.y<0. {discard;}
    return key_shade(s);
}
";
/// `scene`: what the shipping pages are built from. Day pages need the split
/// `tagged()` of pages.rs, night ones use `landscape()` like land_fs.
pub(super) fn source(scene: &str, night_only: bool) -> String {
    let (scene, shade) = if night_only { (scene.to_owned(), NIGHT) } else { (super::pages::source(scene), DAY) };
    scene + COMMON + shade + FRAGMENTS
}

/// These draw the same pages with indices or shaders of their own.
const OTHERS: [&str; 8] = ["SKY261_A", "SKY261_A2", "SKY261_A5", "SKY261_A6", "SKY261_B", "SKY261_C", "SKY261_C5", "SKY261_C6_PAGE"];

/// The draw-only Mesh of one page before anything of it is uploaded, and
/// whether it has to be drawn with [`VS`]. In doubt it comes back as it was.
pub(super) fn page(mut m: Mesh) -> (Mesh, bool) {
    let Some((indices, source)) = stream(&m) else { return (m, false) };
    m.indices = indices;
    if let Some(source) = source {
        m.vertices = source.iter().map(|&s| m.vertices[s as usize]).collect();
    }
    (m, true)
}
fn stream(m: &Mesh) -> Option<(Vec<u32>, Option<Vec<u32>>)> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143")))) {
        return None;
    }
    let name = std::env::var("SKY261_C6_KEY").ok()?;
    let off = |v: &str| matches!(v, "" | "0" | "off" | "base");
    if off(&name) {
        return None;
    }
    let clock = std::time::Instant::now();
    let made = (|| {
        let mode = core::Mode::parse(&name).ok_or("unknown mode")?;
        if let Some(other) = OTHERS.iter().find(|o| std::env::var(o).is_ok_and(|v| !off(&v))) {
            return Err(format!("not together with {other}"));
        }
        let v: Vec<core::V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
        let tiles: Vec<_> = m.scenery.iter().map(|t| t.far.clone()).collect();
        let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
        let (mut ix, r) = core::stream(&v, &m.indices, &tiles, mode, threads)?;
        let source = if mode == core::Mode::FirstPack { Some(core::pack(&v, &m.indices, &mut ix)?) } else { None };
        Ok((ix, source, r))
    })();
    match made {
        Ok((ix, source, r)) => {
            let kept = source.as_ref().map_or(m.vertices.len(), Vec::len);
            if cfg!(test) { eprintln!("C6K on {name} vertices={} kept={kept} {r:?} {:?}", m.vertices.len(), clock.elapsed()); }
            Some((ix, source))
        }
        Err(e) => {
            if cfg!(test) { eprintln!("C6K off {name} corners={}: {e}", m.indices.len()); }
            None
        }
    }
}
