//! SKY261_C6_KEY: opt-in first-corner attributes for district pages. Mac Dev
//! only. Two halves that belong together: an index stream whose free corners
//! read any vertex at their place, and a shader that never looks at the
//! attributes of those corners. A page has both or neither.
use super::{FacadeVertex, Mesh};
#[path = "c6_key_core.rs"]
mod core;
#[path = "c6_key_gate.rs"]
mod gate;
#[path = "c6_key_here.rs"]
mod here;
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

/// Does gpu.rs, as it is compiled here, still pick a page's pipeline by
/// `facade` alone anywhere? An experiment installed after this one may bring
/// such a line. Its pass would interpolate what has to be flat, so then no page
/// gets the new indices. `apply.py` again puts the line right.
const LEAKS: bool = gate::has(include_bytes!("../gpu.rs"), b"[page.facade as usize]");

/// The draw-only Mesh of one page before anything of it is uploaded, and
/// whether it has to be drawn with [`VS`]. In doubt it comes back as it was.
pub(super) fn page(mut m: Mesh) -> (Mesh, bool) {
    // C2 passes an empty Mesh for a page whose buffers it has already.
    if m.indices.is_empty() {
        return (m, false);
    }
    let Some((indices, source)) = stream(&m) else { return (m, false) };
    m.indices = indices;
    if let Some(source) = source {
        m.vertices = source.iter().map(|&s| m.vertices[s as usize]).collect();
    }
    (m, true)
}
fn stream(m: &Mesh) -> Option<(Vec<u32>, Option<Vec<u32>>)> {
    const ME: &str = "SKY261_C6_KEY";
    let name = gate::wanted(ME)?;
    let clock = std::time::Instant::now();
    let made = (|| {
        let mode = core::Mode::parse(&name).ok_or("unknown mode")?;
        if LEAKS {
            return Err("a pass still picks facade_vs for every page, run key/apply.py of C6 again".into());
        }
        let back = gate::open(ME, mode.order || mode.pack)?;
        if let Some(c) = gate::c1() {
            return Err(format!("not together with SKY261_C={c}"));
        }
        gate::plain(m)?;
        let v: Vec<core::V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
        let tiles: Vec<_> = m.scenery.iter().map(|t| t.far.clone()).collect();
        let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
        Ok((core::stream(&v, &m.indices, &tiles, mode, threads)?, back))
    })();
    match made {
        Ok(((ix, source, r), back)) => {
            gate::say(true, &name, || format!("C6K on {name} vertices={} kept={} {r:?} {:?}, stood back: {back:?}", m.vertices.len(), source.as_ref().map_or(m.vertices.len(), Vec::len), clock.elapsed()));
            Some((ix, source))
        }
        Err(e) => {
            let e: String = e;
            gate::say(false, &format!("K {name} {e}"), || format!("C6K off {name} corners={}: {e}", m.indices.len()));
            None
        }
    }
}
