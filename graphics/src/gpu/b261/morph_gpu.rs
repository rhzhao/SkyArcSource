//! Buffers and binding for morph.rs. Main view of the city pages only.
//! SKY261_B6: unset or 0 is off, `hold` only puts the switches in order,
//! `1` also changes shapes gradually, `snap2` also takes the steps that cannot
//! be gradual at half their size. Needs SKY261_B.
use super::{morph, Cut, Data};
use std::cell::{OnceCell, RefCell};
use wgpu::{self as w, util::DeviceExt, BufferUsages as U};

/// Appended to the scene, only when used.
pub const SHADER: &str = include_str!("morph.wgsl");
pub const ATTRIBUTES: [w::VertexAttribute; 1] = w::vertex_attr_array![4 => Uint32x3];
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
fn mode() -> Option<Mode> {
    parse(&std::env::var("SKY261_B6").ok()?)
}
/// Whether the renderer needs [`SHADER`] and a pipeline for it.
pub fn wanted() -> bool {
    mode().is_some_and(|m| m.fade)
}

/// Group 2. Binding 0 belongs to the water.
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

pub(super) struct Motion {
    groups: Vec<morph::Group>,
    moves: w::Buffer,
    amounts: w::Buffer,
    group: w::BindGroup,
    pipe: OnceCell<w::RenderPipeline>,
    /// This frame and what the buffer holds.
    now: RefCell<[Vec<f32>; 2]>,
}
impl Motion {
    /// Runs on what the loader has just verified against the live mesh. On any
    /// doubt the page keeps its immediate switches and its data as it was.
    pub fn load(d: &w::Device, id: usize, data: &mut Data) -> Option<Self> {
        let mode = mode()?;
        let clock = std::time::Instant::now();
        let root = std::env::var_os("SKY261_B_DATA").map_or_else(|| "/Volumes/SkyArcStorage/Diagnostics/LOD/02/main/data".into(), std::path::PathBuf::from);
        let before = data.vertices.len();
        let made = std::fs::read(root.join(format!("lod/page{id:02}.lod")))
            .map_err(|e| e.to_string())
            .and_then(|b| morph::Recipe::read(&b, id))
            .and_then(|r| morph::attach(&r, data, mode.fade));
        let mut m = match made {
            Ok(m) => m,
            Err(e) => {
                eprintln!("[B6] immediate switches on page {id:02}: {e}");
                return None;
            }
        };
        morph::postpone_snaps(mode.snap, &mut m, &mut data.clusters);
        let extra = if mode.fade { data.vertices.len() - before + m.moves.len() * STRIDE as usize } else { 0 };
        eprintln!("[B6] page {id:02}: {mode:?}, {} groups, {:?} put in order, {:.1} MB more, {:.0?}", m.groups.len() - 1, m.mended, extra as f64 / 1e6, clock.elapsed());
        if !mode.fade {
            return None;
        }
        let limit = d.limits();
        if (m.moves.len() as u64 * STRIDE).max(m.groups.len() as u64 * 4) > limit.max_buffer_size || limit.max_storage_buffers_per_shader_stage < 1 {
            eprintln!("[B6] immediate switches on page {id:02}: too large");
            return None;
        }
        let moves = d.create_buffer_init(&w::util::BufferInitDescriptor { label: Some("B6 moves"), contents: bytemuck::cast_slice(&m.moves), usage: U::VERTEX });
        // Starts out as zeros: every shape as built.
        let still = vec![0f32; m.groups.len()];
        let amounts = d.create_buffer_init(&w::util::BufferInitDescriptor { label: Some("B6 amounts"), contents: bytemuck::cast_slice(&still), usage: U::STORAGE | U::COPY_DST });
        let group = d.create_bind_group(&w::BindGroupDescriptor {
            label: Some("B6 amounts"),
            layout: &layout(d),
            entries: &[w::BindGroupEntry { binding: 1, resource: amounts.as_entire_binding() }],
        });
        Some(Self { groups: m.groups, moves, amounts, group, pipe: OnceCell::new(), now: RefCell::new([vec![], still]) })
    }
    pub fn set_pipe(&self, pipe: &w::RenderPipeline) {
        let _ = self.pipe.set(pipe.clone());
    }
    /// Same submission as the choice of clusters. A view at rest writes nothing.
    pub fn update(&self, queue: &w::Queue, cut: &Cut) {
        let [now, held] = &mut *self.now.borrow_mut();
        morph::amounts(&self.groups, cut, now);
        if now != held {
            queue.write_buffer(&self.amounts, 0, bytemuck::cast_slice(now));
            std::mem::swap(now, held);
        }
    }
    /// Replaces the pipeline that was set for the page. Without one the page
    /// switches at once, which is still complete.
    pub fn bind(&self, pass: &mut w::RenderPass<'_>) {
        if let Some(pipe) = self.pipe.get() {
            pass.set_pipeline(pipe);
            pass.set_bind_group(2, &self.group, &[]);
            pass.set_vertex_buffer(1, self.moves.slice(..));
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
    assert!(!parse("hold").unwrap().fade && parse("1").unwrap().fade && parse("snap2").unwrap().snap == 2.);
}
