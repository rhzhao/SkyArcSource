//! SKY261_C6_PAGE: opt-in index streams for whole district pages. Mac Dev
//! only. Triangles, corners, ranges and pipelines are those of the page.
//!
//! Two places in Geometry::page. `page` works on the draw-only Mesh before
//! anything is uploaded. If C1 is on it stands back, and `after` sorts the
//! stream that C1 has made, whichever numbers C1 gave its vertices.
use super::{FacadeVertex, Mesh};
#[path = "c6_page_core.rs"]
mod core;
#[path = "c6_order.rs"]
mod order;

fn active(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|v| !matches!(v.as_str(), "" | "0" | "off" | "base"))
}
fn wanted() -> Option<String> {
    if !cfg!(all(target_os = "macos", feature = "dev", not(any(feature = "apple-native", feature = "survey143")))) {
        return None;
    }
    active("SKY261_C6_PAGE")
}
type Made = (Vec<u32>, Option<Vec<u32>>, core::Report);
fn make(m: &Mesh, other: Option<&[u32]>, name: &str) -> Result<Made, String> {
    let mode = core::Mode::parse(name, cfg!(test)).ok_or("unknown mode")?;
    // Both give the vertices of this page new numbers or new meaning.
    if let Some(o) = ["SKY261_C5", "SKY261_C6_KEY"].iter().find(|o| active(o).is_some()) {
        return Err(format!("not together with {o}"));
    }
    if other.is_some() && (mode.share != core::Share::None || mode.pack) {
        return Err("SKY261_C already shares, use keep or order".into());
    }
    let mut v: Vec<core::V> = m.vertices.iter().map(|v| bytemuck::cast(FacadeVertex::encode(v))).collect();
    let now = other.unwrap_or(&m.indices);
    if other.is_some() {
        v = core::table(&v, &m.indices, now)?;
    }
    let tiles: Vec<_> = m.scenery.iter().map(|t| t.far.clone()).collect();
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(4));
    let (mut ix, report) = core::stream(&v, now, &tiles, mode, threads)?;
    let source = if mode.pack { Some(core::pack(&v, &mut ix)?) } else { None };
    Ok((ix, source, report))
}
fn run(m: &Mesh, other: Option<&[u32]>, name: &str) -> Option<Made> {
    let clock = std::time::Instant::now();
    let made = make(m, other, name);
    if cfg!(test) {
        let from = if other.is_some() { "C1" } else { "page" };
        match &made {
            Ok((_, s, r)) => eprintln!("C6P on {name} from={from} vertices={} kept={} {r:?} {:?}", m.vertices.len(), s.as_ref().map_or(m.vertices.len(), Vec::len), clock.elapsed()),
            Err(e) => eprintln!("C6P off {name} from={from} corners={}: {e}", m.indices.len()),
        }
    }
    made.ok()
}
/// Before upload. In doubt the page comes back as it was.
pub(super) fn page(mut m: Mesh) -> Mesh {
    let Some(name) = wanted().filter(|_| active("SKY261_C").is_none()) else { return m };
    if let Some((indices, source, _)) = run(&m, None, &name) {
        m.indices = indices;
        if let Some(source) = source {
            m.vertices = source.iter().map(|&s| m.vertices[s as usize]).collect();
        }
    }
    m
}
/// After C1. `other` is its stream, None if it left this page alone.
#[allow(dead_code)]
pub(super) fn after(m: &Mesh, other: Option<&[u32]>) -> Option<Vec<u32>> {
    let name = wanted().filter(|_| active("SKY261_C").is_some())?;
    let Some(other) = other else {
        if cfg!(test) {
            eprintln!("C6P off {name} from=C1 corners={}: SKY261_C is set but made no stream", m.indices.len());
        }
        return None;
    };
    run(m, Some(other), &name).map(|r| r.0)
}
