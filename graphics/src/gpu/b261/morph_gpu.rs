//! Buffers and binding for morph.rs. Main view of the city pages only.
//! SKY261_B6: unset or 0 is off, `hold` only puts the switches in order,
//! `1` also changes shapes gradually, `snap2` also takes the steps that cannot
//! be gradual at half their size. Needs SKY261_B.
//!
//! `moves` belongs to the vertex numbers of the page. Whoever renumbers,
//! merges or sorts vertices after [`Motion::load`], as C6 does, breaks that.
//! [`Motion::fits`] looks at the very bytes that go to the GPU and refuses the
//! page, whatever the switches of the others say.
use super::{loader, morph, Cut, Data};
use std::cell::{Cell, OnceCell, RefCell};
use wgpu::{self as w, util::DeviceExt, BufferUsages as U};

/// Appended to the scene, only when used.
pub const SHADER: &str = include_str!("morph.wgsl");
pub const ATTRIBUTES: [w::VertexAttribute; 1] = w::vertex_attr_array![5 => Uint32x3];
pub const STRIDE: u64 = std::mem::size_of::<morph::Move>() as u64;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Mode {
    fade: bool,
    snap: f32,
}
fn parse(s: &str) -> Option<Mode> {
    match s {
        "hold" => Some(Mode { fade: false, snap: 1. }),
        "1" => Some(Mode { fade: true, snap: 1. }),
        "snap2" => Some(Mode { fade: true, snap: 2. }),
        _ => None,
    }
}
/// `None` is off. A value nobody knows is an error and costs the run its
/// clusters: a test must not go on without what it was meant to test.
fn mode() -> Result<Option<Mode>, String> {
    known(std::env::var_os("SKY261_B6").map(|s| s.to_string_lossy().into_owned()).as_deref())
}
fn known(s: Option<&str>) -> Result<Option<Mode>, String> {
    match s {
        None | Some("" | "0") => Ok(None),
        Some(s) => parse(s).map(Some).ok_or(format!("SKY261_B6={s} is unknown: 0, hold, 1 or snap2")),
    }
}
/// Whether the renderer needs [`SHADER`] and a pipeline for it.
pub fn wanted() -> bool {
    mode().ok().flatten().is_some_and(|m| m.fade)
}

/// Group 2, one layout for the pipelines and all pages. Binding 0 belongs to
/// the water.
pub fn layout(d: &w::Device) -> w::BindGroupLayout {
    d.create_bind_group_layout(&w::BindGroupLayoutDescriptor {
        label: Some("B6 amounts"),
        entries: &[w::BindGroupLayoutEntry {
            binding: 1,
            visibility: w::ShaderStages::VERTEX,
            ty: w::BindingType::Buffer { ty: w::BufferBindingType::Storage { read_only: true }, has_dynamic_offset: false, min_binding_size: None },
            count: None,
        }],
    })
}

/// Every limit that the new buffers and the grown page have to meet.
fn within(l: &w::Limits, vertices: usize, moves: usize, groups: usize) -> Result<(), String> {
    let (vertices, moves, amounts) = (vertices as u64, moves as u64 * STRIDE, groups as u64 * 8);
    let storage = u64::from(l.max_storage_buffer_binding_size).min(l.max_buffer_size);
    // The vertex stage of the scene already has three storage buffers.
    if vertices.max(moves) > l.max_buffer_size || amounts > storage || l.max_storage_buffers_per_shader_stage < 4 || l.max_vertex_buffers < 2 || l.max_vertex_attributes < 6 || l.max_bind_groups < 3 {
        return Err(format!("over the limits of the device: vertices {vertices} B, moves {moves} B"));
    }
    Ok(())
}
/// The whole CPU side. `data` changes only when every check has passed.
fn prepare((words, pin): &(Vec<u32>, (usize, u32)), id: usize, data: &mut Data, mode: Mode, limits: &w::Limits) -> Result<morph::Morph, String> {
    let recipe = morph::Recipe::read(words, id, *pin)?;
    let change = morph::attach(&recipe, data, mode.fade, mode.snap)?;
    change.check()?;
    if mode.fade {
        within(limits, change.vertices(), change.morph.moves.len(), change.morph.groups.len())?;
    }
    change.commit(data)
}

pub(super) struct Motion {
    id: usize,
    groups: Vec<morph::Group>,
    scale: Vec<f32>,
    seal: [(usize, u32); 2],
    /// Given back once `off`. The split vertices stay, the page draws them.
    moves: RefCell<Option<w::Buffer>>,
    amounts: w::Buffer,
    ready: OnceCell<(w::RenderPipeline, w::BindGroup)>,
    /// Set for good once clusters are chosen by a rule we do not know.
    off: Cell<bool>,
    /// Whether the log has said that it was drawn.
    drawn: Cell<bool>,
    /// Frames this page was prepared for.
    frames: Cell<u64>,
    /// This frame and what the buffer holds.
    now: RefCell<[Vec<[f32; 2]>; 2]>,
}
impl Motion {
    /// Runs on what the loader has just verified against the live mesh. Page 0
    /// is the run of B1/r2. All or nothing: `Err` leaves `data` as it was and
    /// B1/r3 then shows the whole original city, `None` is no gradual change.
    pub fn load(d: &w::Device, id: usize, data: &mut Data) -> Result<Option<Self>, String> {
        let Some(mode) = mode()? else { return Ok(None) };
        let clock = std::time::Instant::now();
        let before = data.vertices.len();
        let words = loader::morph_words(id)?;
        let m = prepare(&words, id, data, mode, &d.limits())?;
        drop(words);
        let extra = if mode.fade { data.vertices.len() - before + m.moves.len() * STRIDE as usize } else { 0 };
        let [seams, folds, all, every] = morph::tables(id);
        eprintln!("[B6] page {id:02}: {mode:?}, tables SEAMS {seams}/{all} FOLDS {folds}/{every}, {} groups, {:?} put in order, {:.1} MB more, {:.0?}", m.groups.len() - 1, m.mended, extra as f64 / 1e6, clock.elapsed());
        if !mode.fade {
            return Ok(None);
        }
        let moves = d.create_buffer_init(&w::util::BufferInitDescriptor { label: Some("B6 moves"), contents: bytemuck::cast_slice(&m.moves), usage: U::VERTEX });
        // Starts out as zeros: every shape as built.
        let still = vec![[0f32; 2]; m.groups.len()];
        let amounts = d.create_buffer_init(&w::util::BufferInitDescriptor { label: Some("B6 amounts"), contents: bytemuck::cast_slice(&still), usage: U::STORAGE | U::COPY_DST });
        Ok(Some(Self { id, groups: m.groups, scale: m.scale, seal: morph::seal(data), moves: RefCell::new(Some(moves)), amounts, ready: OnceCell::new(), off: Cell::new(false), drawn: Cell::new(false), frames: Cell::new(0), now: RefCell::new([vec![], still]) }))
    }
    /// Last check before the page goes to the GPU, after every hook that could
    /// renumber. Holds before and after the tail of SKY261_B_MEMORY=share.
    pub fn fits(&self, data: &Data) -> bool {
        let same = morph::sealed(&self.seal, data);
        if !same {
            eprintln!("[B6] page {:02} refused: vertices or indices were changed after B6, for instance by SKY261_C6", self.id);
        }
        same
    }
    /// Pipelines for the districts and for page 0.
    pub fn set_pipe(&self, d: &w::Device, layout: &w::BindGroupLayout, pipes: [&w::RenderPipeline; 2]) {
        let group = d.create_bind_group(&w::BindGroupDescriptor {
            label: Some("B6 amounts"),
            layout,
            entries: &[w::BindGroupEntry { binding: 1, resource: self.amounts.as_entire_binding() }],
        });
        let _ = self.ready.set((pipes[usize::from(self.id == 0)].clone(), group));
    }
    /// Same submission as the choice of clusters. A view at rest writes nothing.
    pub fn update(&self, queue: &w::Queue, cut: &Cut) {
        self.frames.set(self.frames.get() + 1);
        if !morph::plain(cut) && !self.off.replace(true) {
            let back = self.moves.take().map_or(0, |b| b.size());
            eprintln!("[B6] page {:02}: immediate switches from its frame {} on, eye {:?}, clusters are chosen with cut.extra.yzw = {:?} (SKY261_B5 horizon or edge rule), {:.1} MB given back", self.id, self.frames.get(), &cut.eye[..3], &cut.extra[1..], back as f64 / 1e6);
        }
        if self.off.get() {
            return;
        }
        let [now, held] = &mut *self.now.borrow_mut();
        morph::amounts(&self.groups, &self.scale, cut, now);
        if now != held {
            queue.write_buffer(&self.amounts, 0, bytemuck::cast_slice(now));
            std::mem::swap(now, held);
        }
    }
    /// Replaces the pipeline that was set for the page. Without one the page
    /// switches at once, which is still complete.
    pub fn bind(&self, pass: &mut w::RenderPass<'_>) {
        if let (Some((pipe, group)), Some(moves)) = (self.ready.get().filter(|_| !self.off.get()), &*self.moves.borrow()) {
            pass.set_pipeline(pipe);
            pass.set_bind_group(2, group, &[]);
            pass.set_vertex_buffer(1, moves.slice(..));
            if !self.drawn.replace(true) {
                eprintln!("[B6] page {:02}: first drawn with gradual changes, {} of {} groups under way", self.id, self.now.borrow()[1].iter().filter(|a| a[0] > 0. && a[0] < 1.).count(), self.groups.len() - 1);
            }
        }
    }
}

#[cfg(test)]
#[test]
fn switch_values() {
    assert_eq!(std::mem::size_of::<morph::Move>(), 12);
    for s in ["", "0", "2", "m1", "snap", "Hold"] {
        assert_eq!(parse(s), None);
    }
    for s in [None, Some(""), Some("0")] { assert_eq!(known(s), Ok(None)); }
    for s in ["off", "2", "true", "Hold", "1 "] { assert!(known(Some(s)).is_err()); }
    assert!(known(Some("hold")).unwrap().is_some_and(|m| !m.fade) && known(Some("1")).unwrap().is_some_and(|m| m.fade));
    // What the page and its second stream need, one value short each time.
    let enough = w::Limits { max_storage_buffers_per_shader_stage: 4, max_vertex_buffers: 2, max_vertex_attributes: 6, max_bind_groups: 3, max_buffer_size: 2400, max_storage_buffer_binding_size: 80, ..Default::default() };
    assert!(within(&enough, 2400, 100, 10).is_ok());
    assert!(within(&enough, 2424, 100, 10).is_err() && within(&enough, 2400, 201, 10).is_err() && within(&enough, 2400, 100, 11).is_err());
    let short: [fn(&mut w::Limits); 4] = [|l| l.max_storage_buffers_per_shader_stage = 3, |l| l.max_vertex_buffers = 1, |l| l.max_vertex_attributes = 5, |l| l.max_bind_groups = 2];
    for f in short { let mut l = enough.clone(); f(&mut l); assert!(within(&l, 2400, 100, 10).is_err()); }
    assert!(!parse("hold").unwrap().fade && parse("1").unwrap().fade && parse("snap2").unwrap().snap == 2.);
}
