//! Draws the shared projectile, fire and wildfire batch in the main view and in
//! the water mirror. Smoke and glow use one premultiplied blend, so a single
//! list sorted from far to near keeps fire inside its own smoke.
use super::{battle_fx::Batch, fire_fx, flight_fx, wild_fx, Vec3};
use sky_battle::Snapshot;
use std::cell::Cell;
use wgpu::{self as w};

pub(super) const LIMIT: usize = 12_288;
/// anchor, track and flow of `TrailIn`. See battle.wgsl.
type Puff = [f32; 12];
const GLOW: f32 = 1.;
const STREAK: f32 = 2.;

/// All collectors read the same snapshot and append to the same batch.
pub(super) fn collect(snap: &Snapshot, eye: Vec3) -> Vec<Puff> {
    let mut batch = Batch::default();
    flight_fx::collect(snap, eye, &mut batch);
    fire_fx::collect(snap, eye, &mut batch);
    wild_fx::collect(snap, eye, &mut batch);
    encode(&batch, eye)
}

fn encode(batch: &Batch, eye: Vec3) -> Vec<Puff> {
    let mut list: Vec<(f32, Puff)> = Vec::with_capacity(batch.sprites.len() + batch.lines.len());
    for s in &batch.sprites {
        let flags = if s.glow { GLOW } else { 0. };
        let c = s.color.to_array();
        list.push((
            s.p.distance_squared(eye),
            [s.p.x, s.p.y, s.p.z, s.radius, 0., 0., 0., flags, c[0], c[1], c[2], c[3]],
        ));
    }
    for l in &batch.lines {
        let flags = STREAK + if l.glow { GLOW } else { 0. };
        let c = l.color.to_array();
        let axis = l.b - l.a;
        let along = ((eye - l.a).dot(axis) / axis.length_squared().max(1e-6)).clamp(0., 1.);
        list.push((
            (l.a + axis * along).distance_squared(eye),
            [l.a.x, l.a.y, l.a.z, 0.5 * l.width, l.b.x, l.b.y, l.b.z, flags, c[0], c[1], c[2], c[3]],
        ));
    }
    // A bad value would otherwise cover the whole screen.
    list.retain(|(range, v)| range.is_finite() && v.iter().all(|x| x.is_finite()) && v[3] > 0. && v[11] > 0.);
    list.sort_unstable_by(|a, b| b.0.total_cmp(&a.0));
    // Over the limit, the farthest go first.
    let extra = list.len().saturating_sub(LIMIT);
    list.drain(extra..).map(|(_, v)| v).collect()
}

pub(super) struct Effects {
    main: w::RenderPipeline,
    mirror: w::RenderPipeline,
    buffer: w::Buffer,
    full: Cell<bool>,
}
impl Effects {
    pub(super) fn new(d: &w::Device, main: w::RenderPipeline, mirror: w::RenderPipeline) -> Self {
        Self {
            main,
            mirror,
            buffer: d.create_buffer(&w::BufferDescriptor {
                label: Some("Battle effects"),
                size: (LIMIT * std::mem::size_of::<Puff>()) as u64,
                usage: w::BufferUsages::VERTEX | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            full: Cell::new(false),
        }
    }
    pub(super) fn upload(&self, queue: &w::Queue, list: &[Puff]) {
        if list.len() == LIMIT && !self.full.replace(true) {
            eprintln!("Battle effects reached {LIMIT}. The farthest are not drawn.");
        }
        if !list.is_empty() {
            queue.write_buffer(&self.buffer, 0, bytemuck::cast_slice(list));
        }
    }
    /// Uses the frame bound at group 0, of the main view or of the mirror.
    pub(super) fn draw(&self, p: &mut w::RenderPass, count: usize, mirror: bool) {
        if count > 0 {
            p.set_pipeline(if mirror { &self.mirror } else { &self.main });
            p.set_vertex_buffer(0, self.buffer.slice(..));
            p.draw(0..6, 0..count as u32);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::battle_fx::{Sprite, Streak};
    use super::*;
    use glam::Vec4;

    #[test]
    fn smoke_glow_and_streaks_share_one_far_to_near_list() {
        let puff = |z: f32, radius: f32, glow: bool| Sprite {
            p: Vec3::Z * z,
            radius,
            color: Vec4::new(0.1, 0.2, 0.3, 0.5),
            glow,
        };
        let mut batch = Batch::default();
        batch.sprites = vec![puff(10., 1., false), puff(90., 2., true), puff(f32::NAN, 1., true), puff(5., 0., true)];
        batch.lines.push(Streak {
            a: Vec3::new(-400., 0., 40.),
            b: Vec3::new(400., 0., 40.),
            width: 0.6,
            color: Vec4::ONE,
            glow: true,
        });
        let list = encode(&batch, Vec3::ZERO);
        // The streak passes at 40 m although both of its ends are far away.
        assert_eq!(list.iter().map(|v| v[7]).collect::<Vec<_>>(), [1., 3., 0.]);
        assert_eq!(list[1][3], 0.3);
        assert_eq!(list[0][8..], [0.1, 0.2, 0.3, 0.5]);

        batch.sprites = (0..LIMIT + 5).map(|i| puff(1. + i as f32, 1., false)).collect();
        let list = encode(&batch, Vec3::ZERO);
        assert_eq!(list.len(), LIMIT);
        assert_eq!(list.last().unwrap()[2], 1.);
    }
}
