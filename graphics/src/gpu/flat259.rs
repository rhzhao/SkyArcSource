//! D01 diag4, Mac Dev only and off by default. Connected flat parts of plain
//! roofs and walls are drawn with fewer triangles, from 500 m on. Outlines,
//! windows, glass, lamps and everything else keep the shipping triangles, and
//! so do shadows, sun rays, collision and all reaches.
//!
//! SKY259_D01P         main view
//! SKY259_D01P_MIRROR  planar mirror, separately
//! SKY259_D01P_DIR     folder with pageNN.flat, written by `make_pages`
//! SKY259_D01P_IDLE    control: load and choose, but submit the original
//! SKY259_D01P_LEAF    control: the same tiles from the same new buffer, but
//!                     with the shipping triangles
//! SKY259_D01P_FAULT   control: leaves the chosen parts out, must be visible
//! SKY259_D01P_LOG     print when the number of chosen tiles changes
//!
//! Without a file, with a file for another mesh, or when a page has nothing to
//! gain, that page is submitted as if this module did not exist.
#[cfg(test)]
mod build;
mod plane;
#[cfg(test)]
mod tests;
use super::{array, w, Geometry, Mesh, Tile};
use glam::{Mat4, Vec3};
use plane::{Flat, Work};
pub(super) use plane::{Kind, View};
use std::{
    cell::{Cell, RefCell},
    ops::Range,
    path::PathBuf,
};

const DIR: &str = "/Volumes/SkyArcStorage/Diagnostics/Arc07-Dev-Duo259/jobs/D01/diag4/pages";
/// Allowed error in pixels of the pass itself. Waves blur the mirror.
const PIXELS: [f32; 2] = [0.5, 1.];

pub(super) struct Page {
    flat: Flat,
    index: w::Buffer,
    id: u32,
}
pub(super) struct State {
    on: [bool; 2],
    idle: bool,
    leaf: bool,
    fault: bool,
    log: bool,
    dir: PathBuf,
    work: RefCell<Work>,
    said: Cell<[[usize; 2]; 32]>,
}
/// As in `mirrored`, which makes the target.
pub(super) fn mirror_size(size: [u32; 2]) -> [u32; 2] {
    size.map(|v| v.div_ceil(if size[0] > 2000 { 3 } else { 2 }))
}
impl State {
    /// Read once, when the renderer is made.
    pub fn new(flight: bool) -> Self {
        let set = |name: &str| std::env::var_os(name).is_some();
        let able = flight && cfg!(all(target_os = "macos", not(feature = "survey143")));
        Self {
            on: [able && set("SKY259_D01P"), able && set("SKY259_D01P_MIRROR")],
            idle: set("SKY259_D01P_IDLE"),
            leaf: set("SKY259_D01P_LEAF"),
            fault: set("SKY259_D01P_FAULT"),
            log: set("SKY259_D01P_LOG"),
            dir: std::env::var_os("SKY259_D01P_DIR").map_or_else(|| DIR.into(), PathBuf::from),
            work: RefCell::default(),
            said: Cell::new([[0; 2]; 32]),
        }
    }
    /// `m` is the mesh that the page is uploaded from.
    #[cfg_attr(feature = "survey143", allow(dead_code))]
    pub fn load(&self, d: &w::Device, id: u32, m: &Mesh) -> Option<Page> {
        if self.on == [false; 2] {
            return None;
        }
        let start = std::time::Instant::now();
        let made = std::fs::read(self.dir.join(format!("page{id:02}.flat")))
            .map_err(|e| e.to_string())
            .and_then(|file| plane::read(&file, id, &m.vertices, &m.indices, &m.scenery))
            .and_then(|p| Flat::build(&m.vertices, &m.indices, &m.scenery, &p));
        let (flat, list) = match made {
            Ok(x) => x,
            Err(e) => {
                eprintln!("D01P page {id}: {e}, submitting the original");
                return None;
            }
        };
        flat.reserve(&mut self.work.borrow_mut());
        eprintln!(
            "D01P page {id}: at most {} of {} triangles less, {} cells, {:.1} MB more, {:.0} ms",
            flat.saved,
            flat.total,
            flat.cells.len(),
            list.len() as f64 * 4e-6,
            start.elapsed().as_secs_f64() * 1e3,
        );
        let index = array(d, "Flat levels", &list, w::BufferUsages::INDEX);
        Some(Page { flat, index, id })
    }
    /// Once per pass and frame. None leaves the pass as it is.
    pub fn view(&self, kind: Kind, allowed: bool, vp: Mat4, size: [u32; 2], origin: Vec3, eye: Vec3) -> Option<View> {
        let k = kind as usize;
        if !self.on[k] || !allowed {
            return None;
        }
        View::new(kind, vp, size, origin, eye, PIXELS[k])
    }
    /// Draws a page if any of its tiles gains from it. Returns the number of
    /// indices, or None when the caller must draw the page itself. `accept` is
    /// the test of the original pass and is not asked before that is decided.
    pub fn draw<'a>(
        &self,
        pass: &mut w::RenderPass,
        page: &Geometry,
        view: Option<&View>,
        mut accept: impl FnMut(&Tile) -> bool,
        pipe: impl Fn(bool) -> &'a w::RenderPipeline,
    ) -> Option<u64> {
        let (own, view) = (page.flat.as_ref()?, view?);
        let mut work = self.work.borrow_mut();
        own.flat.plan(view, &mut work);
        let Work { runs, spans, .. } = &*work;
        if self.log {
            let mut said = self.said.get();
            let old = &mut said[own.id as usize % 32][view.kind as usize];
            if *old != spans.len() {
                *old = spans.len();
                self.said.set(said);
                eprintln!("D01P page {} {:?}: {} tiles, {} draws", own.id, view.kind, spans.len(), runs.len());
            }
        }
        if self.idle || spans.is_empty() {
            return None;
        }
        pass.set_vertex_buffer(0, page.v.slice(..));
        let (mut bound, mut mode, mut sum) = (None, None, 0u64);
        // From the new list or the shipping one, above the water, indices.
        let mut submit = |(new, dry, ix): (bool, bool, Range<u32>)| {
            if bound != Some(new) {
                if new {
                    pass.set_index_buffer(own.index.slice(..), w::IndexFormat::Uint32);
                } else {
                    pass.set_index_buffer(page.i.slice(..), page.index_format);
                }
                bound = Some(new);
            }
            if mode != Some(dry) {
                pass.set_pipeline(pipe(dry));
                mode = Some(dry);
            }
            sum += ix.len() as u64;
            pass.draw_indexed(ix, 0, 0..1);
        };
        let mut pending: Option<(bool, bool, Range<u32>)> = None;
        let mut put = |new: bool, dry: bool, ix: Range<u32>| {
            if ix.is_empty() {
                return;
            }
            let joins = pending.as_ref().is_some_and(|p| p.0 == new && p.1 == dry && p.2.end == ix.start);
            if joins {
                pending.as_mut().unwrap().2.end = ix.end;
            } else if let Some(p) = pending.replace((new, dry, ix)) {
                submit(p);
            }
        };
        let mut next = spans.iter().peekable();
        for (k, (t, &dry)) in page.scenery.iter().zip(&page.above_water.scenery[..]).enumerate() {
            let span = next.next_if(|s| own.flat.blocks[s.0].tile == k);
            if t.far.is_empty() || !accept(t) {
                continue;
            }
            match span {
                None => put(false, dry, t.far.clone()),
                Some((b, _)) if self.leaf => put(true, dry, own.flat.blocks[*b].fine.clone()),
                Some((b, _)) if self.fault => put(true, dry, own.flat.blocks[*b].rest.clone()),
                Some((_, r)) => runs[r.clone()].iter().for_each(|r| put(true, dry, r.clone())),
            }
        }
        if let Some(p) = pending {
            submit(p);
        }
        Some(sum)
    }
}
