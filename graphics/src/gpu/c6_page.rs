//! SKY261_C6_PAGE: opt-in index streams for whole district pages. Mac Dev
//! only. Triangles, corners, ranges and pipelines are those of the page.
//!
//! Two places in Geometry::page. `page` works on the draw-only Mesh before
//! anything is uploaded. If C1 is on it stands back, and `after` sorts the
//! stream that C1 has made, whichever numbers C1 gave its vertices.
use super::{FacadeVertex, Mesh};
#[path = "c6_page_core.rs"]
mod core;
#[path = "c6_page_gate.rs"]
mod gate;
#[path = "c6_page_here.rs"]
mod here;
#[path = "c6_order.rs"]
mod order;

const ME: &str = "SKY261_C6_PAGE";
type Made = (Vec<u32>, Option<Vec<u32>>, core::Report);
fn make(m: &Mesh, other: Option<&[u32]>, name: &str) -> Result<(Made, Vec<String>), String> {
    let mode = core::Mode::parse(name, cfg!(test)).ok_or("unknown mode")?;
    let back = gate::open(ME, mode.order != core::Order::Kept || mode.pack)?;
    gate::plain(m)?;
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
    let source = if mode.pack { Some(order::pack(v.len(), &mut ix)?) } else { None };
    Ok(((ix, source, report), back))
}
fn run(m: &Mesh, other: Option<&[u32]>, name: &str) -> Option<Made> {
    let clock = std::time::Instant::now();
    let from = if other.is_some() { "C1" } else { "page" };
    match make(m, other, name) {
        Ok((made, back)) => {
            gate::say(true, name, || format!("C6P on {name} from={from} vertices={} kept={} {:?} {:?}, stood back: {back:?}", m.vertices.len(), made.1.as_ref().map_or(m.vertices.len(), Vec::len), made.2, clock.elapsed()));
            Some(made)
        }
        Err(e) => {
            gate::say(false, &format!("P {name} {from} {e}"), || format!("C6P off {name} from={from} corners={}: {e}", m.indices.len()));
            None
        }
    }
}
/// Before upload. In doubt the page comes back as it was.
pub(super) fn page(mut m: Mesh) -> Mesh {
    // C2 passes an empty Mesh for a page whose buffers it has already.
    let Some(name) = gate::wanted(ME).filter(|_| !m.indices.is_empty()) else { return m };
    if let Some(c1) = gate::c1() {
        // `after` has the word. If C1 came later there is no such line yet.
        const AFTER: bool = gate::has(include_bytes!("../gpu.rs"), b"c6_page::after(");
        if !AFTER {
            gate::say(false, &format!("P {name} hook"), || format!("C6P off {name} corners={}: SKY261_C={c1}, and gpu.rs has no hook behind it, run page/apply.py of C6 again", m.indices.len()));
        }
        return m;
    }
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
    let name = gate::wanted(ME)?;
    let c1 = gate::c1()?;
    let Some(other) = other else {
        gate::say(false, &format!("P {name} {c1} none"), || format!("C6P off {name} from=C1 corners={}: SKY261_C={c1} made no stream for this page", m.indices.len()));
        return None;
    };
    run(m, Some(other), &name).map(|r| r.0)
}
