use super::{array, w};
use crate::traffic::for_map;
use glam::{Vec3, Vec4};
use std::cell::RefCell;
struct Geometry {
    v: w::Buffer,
    i: w::Buffer,
    nose: f32,
}
pub(super) struct Traffic {
    pub(super) atlas: Option<u8>,
    shapes: Vec<Geometry>,
    poses: w::Buffer,
    scratch: RefCell<Vec<[f32; 11]>>,
    pipe: w::RenderPipeline,
    lights: w::RenderPipeline,
}
impl Traffic {
    pub(super) fn new(
        atlas: Option<u8>,
        device: &w::Device,
        pipe: w::RenderPipeline,
        lights: w::RenderPipeline,
    ) -> Self {
        let f = for_map(atlas.is_some());
        let shapes = f
            .models
            .iter()
            .map(|m| Geometry {
                nose: m
                    .vertices
                    .chunks_exact(40)
                    .map(|v| f32::from_le_bytes(v[8..12].try_into().unwrap()))
                    .fold(0., f32::max),
                v: array(device, "Car body", m.vertices, w::BufferUsages::VERTEX),
                i: array(device, "Car triangles", m.triangles, w::BufferUsages::INDEX),
            })
            .collect();
        let poses = device.create_buffer(&w::BufferDescriptor {
            label: Some("Road traffic"),
            size: (f.count * 44) as u64,
            usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        Self {
            atlas,
            shapes,
            poses,
            scratch: RefCell::new(Vec::with_capacity(f.count)),
            pipe,
            lights,
        }
    }
    // Reuse the visible car poses. Project the beams after all opaque
    // surfaces, with depth testing but no depth writes.
    pub(super) fn lights(&self, p: &mut w::RenderPass<'_>) {
        let count = self.scratch.borrow().len() as u32;
        if count == 0 {
            return;
        }
        p.set_pipeline(&self.lights);
        p.set_vertex_buffer(0, self.poses.slice(..));
        p.draw(0..30, 0..count);
    }
    pub(super) fn draw(
        &self,
        p: &mut w::RenderPass<'_>,
        queue: &w::Queue,
        eye: Vec3,
        time: f32,
        planes: &[Vec4; 4],
        cutoff: f32,
    ) -> u64 {
        let mut poses = self.scratch.borrow_mut();
        poses.clear();
        let mut submitted = 0;
        let limit = cutoff.min(1350.).powi(2);
        let fleet = for_map(self.atlas.is_some());
        for (model, geo) in fleet.models.iter().zip(&self.shapes) {
            let start = poses.len();
            for car in &model.cars {
                let (pos, rot) = fleet.pose(car, time);
                #[cfg(not(feature = "survey143"))]
                if self
                    .atlas
                    .is_some_and(|mask| crate::world::kovik::zone(pos.x, pos.z) & mask != 0)
                {
                    continue;
                }
                if pos.distance_squared(eye) > limit
                    || planes
                        .iter()
                        .any(|plane| plane.truncate().dot(pos - eye) < -8.)
                {
                    continue;
                }
                let [r, g, b] = car.tint;
                poses.push([
                    pos.x, pos.y, pos.z, rot.x, rot.y, rot.z, rot.w, r, g, b, geo.nose,
                ]);
            }
            if start == poses.len() {
                continue;
            }
            if start == 0 {
                p.set_pipeline(&self.pipe);
                p.set_vertex_buffer(1, self.poses.slice(..));
            }
            p.set_vertex_buffer(0, geo.v.slice(..));
            p.set_index_buffer(geo.i.slice(..), w::IndexFormat::Uint32);
            let n = geo.i.size() / 4;
            submitted += n * (poses.len() - start) as u64;
            p.draw_indexed(0..n as u32, 0, start as u32..poses.len() as u32);
        }
        if !poses.is_empty() {
            queue.write_buffer(&self.poses, 0, bytemuck::cast_slice(&poses));
        }
        submitted
    }
}
