//! Every aircraft and broken part of a battle frame, apart from the player's
//! own intact airframe. Each one gets a complete copy of the frame uniforms,
//! centred on itself, so the player's shaders draw it unchanged. The roster
//! lists the same poses for sun shadows and reflection rays.
use super::{array, Geometry, Mat4, Mesh, Pod, SceneBindings, Uniforms, Vec3, Vertex, Zeroable, DEPTH};
use crate::{session::Sample, world};
use glam::Quat;
use sky_battle::{Part, Role, Snapshot, Status, Team, PLAYER};
use sky_world::battle::parts;
use std::ops::Range;
use wgpu::{self as w};

/// Shadow layers and roster entries. Layer 0 is always the player.
/// Matches `Fleet.crafts` in common.wgsl.
pub(super) const CRAFTS: usize = 20;
/// Shadow map half width. 12 m is the original Arc07 projection.
pub(super) const JET: f32 = 12.;
const LINER: f32 = 23.;
/// All four parts of `Part`, one bit each.
pub(super) const WHOLE: u8 = 15;
/// Middle of the airliner cabin above its wheels. Snapshot poses are centres.
const CABIN: f32 = 4.05;

fn bit(part: Part) -> u8 {
    1 << match part {
        Part::Body => 0,
        Part::Port => 1,
        Part::Starboard => 2,
        Part::Tail => 3,
    }
}
/// `Part::Body` in `lost` means that nothing is missing.
fn remaining(lost: Part) -> u8 {
    if lost == Part::Body {
        WHOLE
    } else {
        WHOLE & !bit(lost)
    }
}

/// The snapshot at the instant of the drawn frame. The player is interpolated
/// between two ticks, so everything else moves back by the same fraction.
/// Effects read this copy too, which keeps smoke and tracers on their owners.
pub(super) fn present(snap: &Snapshot, s: &Sample, blend: f32) -> Snapshot {
    let back = (blend.clamp(0., 1.) - 1.) * sky_battle::DT;
    let mut now = snap.clone();
    for p in now.planes.iter_mut().filter(|p| p.status != Status::Gone) {
        if p.id == PLAYER {
            p.pose = sky_battle::Pose { p: s.p, q: s.q, v: s.v };
        } else {
            p.pose.p += p.pose.v * back;
        }
    }
    for shot in &mut now.shots {
        // Never behind the muzzle on the tick of its launch. The age goes back
        // too, so flames and trails match the drawn position.
        let dt = back.max(-shot.age.max(0.));
        shot.p += shot.v * dt;
        shot.age += dt;
    }
    for part in &mut now.debris {
        let dt = back.max(-part.age.max(0.));
        part.pose.p += part.pose.v * dt;
        part.age += dt;
    }
    now
}

/// State of the player's own airframe.
#[derive(Clone, Copy)]
pub(super) struct Hero {
    pub visible: bool,
    pub mask: u8,
    pub damage: f32,
}
impl Default for Hero {
    fn default() -> Self {
        Self { visible: true, mask: WHOLE, damage: 0. }
    }
}
impl Hero {
    pub(super) fn of(snap: &Snapshot) -> Self {
        snap.plane(PLAYER).map_or_else(Self::default, |p| Self {
            visible: p.status != Status::Gone,
            mask: remaining(p.lost),
            damage: (1. - p.hp).clamp(0., 1.),
        })
    }
}

#[derive(Clone, Copy, Debug)]
pub(super) struct Craft {
    pub p: Vec3,
    pub q: Quat,
    pub liner: bool,
    pub mask: u8,
    pub red: bool,
    pub damage: f32,
    pub heat: f32,
}
impl Craft {
    pub(super) fn extent(&self) -> f32 {
        if self.liner { LINER } else { JET }
    }
}
/// Everyone but the player, then the most recent parts that broke off.
pub(super) fn gather(snap: &Snapshot) -> Vec<Craft> {
    let mut out: Vec<_> = snap
        .planes
        .iter()
        .filter(|p| p.id != PLAYER && p.status != Status::Gone)
        .map(|p| {
            let liner = p.role == Role::Awacs;
            let flying = p.status == Status::Flying;
            Craft {
                p: p.pose.p,
                q: p.pose.q.normalize(),
                liner,
                mask: if liner { WHOLE } else { remaining(p.lost) },
                red: p.team == Team::Red,
                damage: (1. - p.hp).clamp(0., 1.),
                // The snapshot has no throttle. Light the burner at the
                // speeds a dry engine cannot hold.
                heat: if flying && !liner {
                    ((p.pose.v.length() - 285.) / 45.).clamp(0., 1.)
                } else {
                    0.
                },
            }
        })
        .collect();
    let mut parts: Vec<_> = snap.debris.iter().collect();
    parts.sort_by(|a, b| a.age.total_cmp(&b.age));
    out.extend(parts.into_iter().map(|d| {
        let q = d.pose.q.normalize();
        Craft {
            // The pose is that of the part's own centre of mass.
            p: d.pose.p - q * parts::pivot(d.part),
            q,
            liner: false,
            mask: bit(d.part),
            red: snap.plane(d.owner).is_some_and(|p| p.team == Team::Red),
            damage: 0.7,
            heat: 0.,
        }
    }));
    out.retain(|c| c.p.is_finite() && c.q.is_finite());
    out.truncate(CRAFTS - 1);
    out
}

/// The frame of `base` seen from another aircraft. `eye` and `vp` belong to
/// `base`, which can be the main view or its mirror image in the sea.
pub(super) fn frame(base: &Uniforms, c: &Craft, layer: usize, eclipse: f32) -> Uniforms {
    let mut u = *base;
    let origin = Vec3::from_slice(&base.origin[..3]);
    let shift = c.p - origin;
    let vp = Mat4::from_cols_array(&base.vp) * Mat4::from_translation(shift);
    u.vp = vp.to_cols_array();
    u.inv = vp.inverse().to_cols_array();
    u.district = (Mat4::from_cols_array(&base.district) * Mat4::from_translation(shift)).to_cols_array();
    let zoom = JET / c.extent();
    u.light = (Mat4::from_scale(Vec3::new(zoom, zoom, 1.)) * Mat4::from_cols_array(&base.light)).to_cols_array();
    u.body = Mat4::from_quat(c.q).to_cols_array();
    for i in 0..3 {
        u.eye[i] = base.eye[i] - shift[i];
        u.origin[i] = c.p[i];
    }
    // Neutral controls, gear up, no cockpit and no condensation.
    u.controls = [0.; 4];
    u.tail = [0., 0., -0.012, 5.52];
    u.flap = [0.; 4];
    u.gear = [0.; 4];
    u.power = [0., 0., c.heat, c.p.y];
    u.pulse = [0.; 4];
    u.aero = [0.; 4];
    u.climate[3] = 0.;
    u.atmosphere[2] = eclipse;
    u.seat[3] = 0.;
    u.craft = [layer as f32, f32::from(u8::from(c.red)), c.damage, c.extent()];
    u
}

/// Matches `Fleet` in common.wgsl.
#[repr(C)]
#[derive(Pod, Zeroable, Clone, Copy)]
pub(super) struct Roster {
    head: [f32; 4],
    roots: [f32; 4],
    crafts: [[[f32; 4]; 3]; CRAFTS],
}
impl Roster {
    /// `hero` is None on the map, which has no aircraft at all.
    pub(super) fn new(hero: Option<(Hero, Vec3, Quat, f32)>, crafts: &[Craft], trees: Trees) -> Self {
        let mut out = Self::zeroed();
        let Some((hero, p, q, heat)) = hero else {
            return out;
        };
        out.head = [(crafts.len() + 1) as f32, trees.liner as f32, 0., 0.];
        out.roots = trees.parts.map(|r| r as f32);
        out.crafts[0] = [
            p.extend(JET).to_array(),
            q.to_array(),
            [f32::from(u8::from(hero.visible)), f32::from(hero.mask), heat, 0.],
        ];
        for (slot, c) in out.crafts[1..].iter_mut().zip(crafts) {
            *slot = [
                c.p.extend(c.extent()).to_array(),
                c.q.to_array(),
                [if c.liner { 2. } else { 1. }, f32::from(c.mask), c.heat, f32::from(u8::from(c.red))],
            ];
        }
        out
    }
}

/// One depth layer per aircraft, as a whole for sampling and singly to draw.
pub(super) fn shadow_layers(d: &w::Device, side: u32) -> (w::TextureView, Vec<w::TextureView>) {
    let t = d.create_texture(&w::TextureDescriptor {
        label: Some("Aircraft sun depth"),
        size: w::Extent3d { width: side, height: side, depth_or_array_layers: CRAFTS as u32 },
        mip_level_count: 1,
        sample_count: 1,
        dimension: w::TextureDimension::D2,
        format: DEPTH,
        usage: w::TextureUsages::RENDER_ATTACHMENT | w::TextureUsages::TEXTURE_BINDING,
        view_formats: &[],
    });
    let layers = (0..CRAFTS as u32)
        .map(|i| {
            t.create_view(&w::TextureViewDescriptor {
                dimension: Some(w::TextureViewDimension::D2),
                base_array_layer: i,
                array_layer_count: Some(1),
                ..Default::default()
            })
        })
        .collect();
    let all = t.create_view(&w::TextureViewDescriptor {
        dimension: Some(w::TextureViewDimension::D2Array),
        ..Default::default()
    });
    (all, layers)
}

/// The triangles of one mesh sorted by the part they break off with. Skin,
/// glass and gear stay apart, as in the original index order.
pub(super) struct Split {
    i: w::Buffer,
    ranges: [[Range<u32>; 4]; 3],
}
pub(super) const SKIN: usize = 0;
pub(super) const GLASS: usize = 1;
pub(super) const GEAR: usize = 2;

fn centroid(m: &Mesh, tri: &[u32]) -> Vec3 {
    tri.iter().map(|&i| Vec3::from(m.vertices[i as usize].p)).sum::<Vec3>() / 3.
}
fn partition(m: &Mesh) -> (Vec<u32>, [[Range<u32>; 4]; 3]) {
    let mut out = Vec::with_capacity(m.indices.len());
    let ends = [0, m.glass_start, m.cut, m.indices.len() as u32];
    let ranges = std::array::from_fn(|section| {
        let mut bins: [Vec<u32>; 4] = Default::default();
        for tri in m.indices[ends[section] as usize..ends[section + 1] as usize].chunks_exact(3) {
            let part = bit(parts::classify(centroid(m, tri))).trailing_zeros() as usize;
            bins[part].extend_from_slice(tri);
        }
        bins.map(|b| {
            let start = out.len() as u32;
            out.extend(b);
            start..out.len() as u32
        })
    });
    (out, ranges)
}
impl Split {
    pub(super) fn new(d: &w::Device, m: &Mesh) -> Self {
        let (indices, ranges) = partition(m);
        Self { i: array(d, "Aircraft parts", &indices, w::BufferUsages::INDEX), ranges }
    }
    pub(super) fn draw(&self, p: &mut w::RenderPass, g: &Geometry, sections: &[usize], mask: u8) {
        p.set_vertex_buffer(0, g.v.slice(..));
        p.set_index_buffer(self.i.slice(..), w::IndexFormat::Uint32);
        for &section in sections {
            for (part, range) in self.ranges[section].iter().enumerate() {
                if mask >> part & 1 == 1 && !range.is_empty() {
                    p.draw_indexed(range.clone(), 0, 0..1);
                }
            }
        }
    }
}
/// The Arc07 meshes of the renderer, split the same way.
pub(super) struct Splits {
    pub plane: Split,
    pub medium: Split,
    pub outfit: Split,
    pub proxy: Split,
}

/// Fleet airliner in flight: no gear, centred on the cabin, radar dome on top.
fn awacs() -> Mesh {
    let source = world::decode(include_bytes!("../../assets/fleet-liner.mesh"));
    let mut m = Mesh::default();
    let mut remap = vec![u32::MAX; source.vertices.len()];
    // Group 1 is the extended landing gear.
    for tri in source.indices.chunks_exact(3) {
        if source.vertices[tri[0] as usize].part == 1. {
            continue;
        }
        for &i in tri {
            let slot = &mut remap[i as usize];
            if *slot == u32::MAX {
                *slot = m.vertices.len() as u32;
                let mut v = source.vertices[i as usize];
                v.p[1] -= CABIN;
                v.part = 40.;
                m.vertices.push(v);
            }
            m.indices.push(*slot);
        }
    }
    dome(&mut m, Vec3::new(0., 4.75, 4.), 4.7, 0.78);
    for (x, z) in [(-0.9, 3.2), (0.9, 3.2), (-0.9, 5.), (0.9, 5.)] {
        // From inside the cabin roof into the underside of the dome.
        strut(&mut m, Vec3::new(x * 0.8, 1.5, z), Vec3::new(x, 4.3, z), 0.11);
    }
    // Drawn whole. `cut` stays 0, so the upload does not look for tree stems.
    m
}
fn dome(m: &mut Mesh, center: Vec3, radius: f32, height: f32) {
    const AROUND: u32 = 40;
    const RINGS: u32 = 10;
    let first = m.vertices.len() as u32;
    for j in 0..=RINGS {
        let (y, r) = ((j as f32 / RINGS as f32 - 0.5) * std::f32::consts::PI).sin_cos();
        for i in 0..=AROUND {
            let (sin, cos) = (i as f32 / AROUND as f32 * std::f32::consts::TAU).sin_cos();
            // A light band across the dark radome, as on the real thing.
            let band = (cos * r).abs() < 0.16;
            let grey = if band { 0.62 } else { 0.075 };
            m.vertices.push(Vertex {
                p: (center + Vec3::new(cos * r * radius, y * height, sin * r * radius)).to_array(),
                n: Vec3::new(cos * r / radius, y / height, sin * r / radius).normalize().to_array(),
                paint: [grey, grey * 1.02, grey * 1.06, 1.],
                part: 40.,
            });
        }
    }
    let row = AROUND + 1;
    for j in 0..RINGS {
        for i in 0..AROUND {
            let a = first + j * row + i;
            m.indices.extend([a, a + row, a + 1, a + 1, a + row, a + row + 1]);
        }
    }
}
fn strut(m: &mut Mesh, a: Vec3, b: Vec3, r: f32) {
    for (side, out) in [(Vec3::X, Vec3::Z), (Vec3::Z, Vec3::X), (Vec3::NEG_X, Vec3::NEG_Z), (Vec3::NEG_Z, Vec3::NEG_X)] {
        let first = m.vertices.len() as u32;
        for p in [a - side * r, a + side * r, b + side * r, b - side * r] {
            m.vertices.push(Vertex {
                p: (p + out * r).to_array(),
                n: out.to_array(),
                paint: [0.22, 0.23, 0.25, 1.],
                part: 40.,
            });
        }
        m.indices.extend([0, 1, 2, 0, 2, 3].map(|i| first + i));
    }
}

/// Roots of the extra reflection trees behind the player's own ones.
#[derive(Clone, Copy, Default, Debug)]
pub(super) struct Trees {
    parts: [u32; 4],
    liner: u32,
}
struct Face {
    p: [Vec3; 3],
    rgb: Vec3,
}
/// Same node format as flight_rays.rs, read by tree_hit().
fn node(out: &mut Vec<[f32; 4]>, faces: &mut [Face]) {
    let (mut low, mut high) = (Vec3::INFINITY, Vec3::NEG_INFINITY);
    for p in faces.iter().flat_map(|f| f.p) {
        low = low.min(p);
        high = high.max(p);
    }
    let start = out.len();
    out.push((low - Vec3::splat(0.0002)).extend(0.).to_array());
    out.push((high + Vec3::splat(0.0002)).extend(0.).to_array());
    if faces.len() <= 6 {
        out[start + 1][3] = faces.len() as f32;
        for f in faces {
            let [a, b, c] = f.p;
            out.push(a.extend(f.rgb.x).to_array());
            out.push((b - a).extend(f.rgb.y).to_array());
            out.push((c - a).extend(f.rgb.z).to_array());
        }
    } else {
        let size = high - low;
        let axis = (0..3usize).max_by(|&a, &b| size[a].total_cmp(&size[b])).unwrap();
        let key = |f: &Face| f.p[0][axis] + f.p[1][axis] + f.p[2][axis];
        let mid = faces.len() / 2;
        faces.select_nth_unstable_by(mid, |a, b| key(a).total_cmp(&key(b)));
        let (l, r) = faces.split_at_mut(mid);
        node(out, l);
        node(out, r);
    }
    out[start][3] = out.len() as f32;
}
/// Append the Arc07 in four parts, with the tail at rest, and the airliner.
fn append_trees(words: &mut Vec<[f32; 4]>, jet: &Mesh, liner: &Mesh) -> Trees {
    let mut groups: [Vec<Face>; 5] = Default::default();
    let mut sort = |m: &Mesh, liner: bool| {
        for tri in m.indices.chunks_exact(3) {
            let v = [0, 1, 2].map(|i| m.vertices[tri[i] as usize]);
            if !liner && matches!(v[0].part as u32, 3..=8) {
                continue; // Gear is up away from the runway.
            }
            let p = v.map(|v| Vec3::from(v.p));
            if (p[1] - p[0]).cross(p[2] - p[0]).length_squared() < 1e-14 {
                continue;
            }
            let mean = v.iter().map(|v| Vec3::from_slice(&v.paint[..3])).sum::<Vec3>() / 3.;
            let (group, rgb) = if liner {
                (4, mean)
            } else {
                let part = bit(parts::classify(centroid(m, tri))).trailing_zeros();
                let glass = v[0].part == 2.;
                let rgb = if glass { Vec3::new(0.034, 0.096, 0.155) } else { mean.max(Vec3::ZERO).powf(1.78) };
                (part as usize, rgb)
            };
            groups[group].push(Face { p, rgb });
        }
    };
    sort(jet, false);
    sort(liner, true);
    let mut out = Trees::default();
    for (id, faces) in groups.iter_mut().enumerate() {
        if faces.is_empty() {
            continue; // Root 0 never hits.
        }
        let root = words.len() as u32;
        node(words, faces);
        if id == 4 {
            out.liner = root;
        } else {
            out.parts[id] = root;
        }
    }
    assert!(words.len() < 1 << 24);
    out
}

/// Meshes that exist before the bind groups, which need the tree buffer.
pub(super) struct Hangar {
    pub splits: Splits,
    pub liner: Geometry,
    pub trees: Trees,
}
impl Hangar {
    pub(super) fn new(
        d: &w::Device,
        [plane, medium, outfit, proxy]: [&Mesh; 4],
        words: &mut Vec<[f32; 4]>,
    ) -> Self {
        let liner = awacs();
        let trees = append_trees(words, proxy, &liner);
        Self {
            splits: Splits {
                plane: Split::new(d, plane),
                medium: Split::new(d, medium),
                outfit: Split::new(d, outfit),
                proxy: Split::new(d, proxy),
            },
            liner: Geometry::upload(d, liner),
            trees,
        }
    }
}

struct Slot {
    frame: w::Buffer,
    group: w::BindGroup,
    mirror: w::Buffer,
    mirror_group: w::BindGroup,
}
pub(super) struct Fleet {
    pub hangar: Hangar,
    slots: Vec<Slot>,
}
impl Fleet {
    pub(super) fn new(
        d: &w::Device,
        hangar: Hangar,
        shared: &SceneBindings,
        blocks: &w::Buffer,
        crowns: &w::Buffer,
        flight_bvh: &w::Buffer,
    ) -> Self {
        let slots = (1..CRAFTS)
            .map(|_| {
                let make = || {
                    let frame = array(
                        d,
                        "Aircraft frame",
                        &[Uniforms::zeroed()],
                        w::BufferUsages::UNIFORM | w::BufferUsages::COPY_DST,
                    );
                    let group = shared.group(d, &frame, blocks, crowns, flight_bvh);
                    (frame, group)
                };
                let (frame, group) = make();
                let (mirror, mirror_group) = make();
                Slot { frame, group, mirror, mirror_group }
            })
            .collect();
        Self { hangar, slots }
    }
    /// Publish the poses of this frame before any pass reads them.
    pub(super) fn upload(&self, queue: &w::Queue, base: &Uniforms, crafts: &[Craft], eclipses: &[f32], mirror: bool) {
        for (i, (c, slot)) in crafts.iter().zip(&self.slots).enumerate() {
            let target = if mirror { &slot.mirror } else { &slot.frame };
            queue.write_buffer(target, 0, bytemuck::bytes_of(&frame(base, c, i + 1, eclipses[i])));
        }
    }
    pub(super) fn group(&self, i: usize, mirror: bool) -> &w::BindGroup {
        if mirror {
            &self.slots[i].mirror_group
        } else {
            &self.slots[i].group
        }
    }
    /// Closed low-detail hull for the shadow map and the water mirror.
    pub(super) fn draw_proxy(&self, p: &mut w::RenderPass, proxy: &Geometry, c: &Craft) {
        if c.liner {
            self.hangar.liner.draw(p, 0..self.hangar.liner.len);
        } else {
            self.hangar.splits.proxy.draw(p, proxy, &[SKIN, GLASS], c.mask);
        }
    }
}

/// One layer of the sun depth, cleared to "lit".
pub(super) fn sun_pass<'a>(encoder: &'a mut w::CommandEncoder, target: &w::TextureView) -> w::RenderPass<'a> {
    encoder.begin_render_pass(&w::RenderPassDescriptor {
        label: Some("Aircraft sun depth"),
        color_attachments: &[],
        depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
            view: target,
            depth_ops: Some(w::Operations { load: w::LoadOp::Clear(1.), store: w::StoreOp::Store }),
            stencil_ops: None,
        }),
        timestamp_writes: None,
        occlusion_query_set: None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use sky_battle::{Fragment, Plane, Pose};

    fn sample() -> Sample {
        let mut s = Sample::map(Vec3::new(900., 120., 8000.), 4.);
        s.q = Quat::from_rotation_y(0.4);
        s.v = Vec3::new(0., 0., -200.);
        s
    }
    fn battle() -> Snapshot {
        let plane = |id: u32| Plane {
            id,
            team: if matches!(id, 5..=8 | 10) { Team::Red } else { Team::Blue },
            role: if id > 8 { Role::Awacs } else { Role::Fighter },
            pose: Pose {
                p: Vec3::new(1000. + 40. * id as f32, 200., 7600.),
                q: Quat::from_rotation_z(0.3),
                v: Vec3::new(240., 0., 0.),
            },
            ..Default::default()
        };
        Snapshot { planes: (1..=10).map(plane).collect(), ..Default::default() }
    }

    #[test]
    fn every_other_plane_and_its_missing_part_are_drawn() {
        let mut snap = battle();
        let crafts = gather(&snap);
        assert_eq!(crafts.len(), 9);
        assert_eq!(crafts.iter().filter(|c| c.liner).count(), 2);
        assert_eq!(crafts.iter().filter(|c| c.red).count(), 5);

        snap.planes[4].status = Status::Falling;
        snap.planes[4].lost = Part::Port;
        snap.planes[5].status = Status::Gone;
        snap.debris.push(Fragment {
            owner: 5,
            part: Part::Port,
            pose: Pose { p: Vec3::new(10., 20., 30.), q: Quat::from_rotation_x(1.), v: Vec3::ZERO },
            age: 0.5,
        });
        let crafts = gather(&snap);
        assert_eq!(crafts.len(), 9); // One plane less, one wing more.
        let wing = crafts.last().unwrap();
        assert!(wing.red && wing.mask.count_ones() == 1);
        assert_eq!(crafts[3].mask | wing.mask, WHOLE);
        assert_eq!(crafts[3].mask & wing.mask, 0);
        assert!((wing.p + wing.q * parts::pivot(Part::Port)).abs_diff_eq(Vec3::new(10., 20., 30.), 1e-4));

        for i in 0..40 {
            snap.debris.push(Fragment { age: i as f32, ..Default::default() });
        }
        assert_eq!(gather(&snap).len(), CRAFTS - 1);
        snap.planes[0].status = Status::Gone;
        assert!(!Hero::of(&snap).visible);
    }

    #[test]
    fn a_smaller_battle_leaves_no_stale_aircraft_in_the_roster() {
        let roster = |snap: &Snapshot| {
            let s = sample();
            Roster::new(Some((Hero::of(snap), s.p, s.q, 0.)), &gather(snap), Trees::default())
        };
        // Used by the shader: the count, then the visible flag of each slot.
        let used = |r: &Roster| (r.head[0], r.crafts.iter().filter(|c| c[2][0] > 0.).count());
        let mut full = battle();
        let part = Fragment { owner: 5, part: Part::Port, pose: full.planes[4].pose, age: 0.5 };
        full.debris = vec![part; CRAFTS];
        assert_eq!(used(&roster(&full)), (CRAFTS as f32, CRAFTS));

        let mut alone = battle();
        for p in &mut alone.planes {
            p.status = if p.id == PLAYER { Status::Flying } else { Status::Gone };
        }
        let r = roster(&alone);
        assert_eq!(used(&r), (1., 1));
        assert!(r.crafts[1..].iter().flatten().flatten().all(|v| *v == 0.));
        alone.planes[0].status = Status::Gone;
        assert_eq!(used(&roster(&alone)), (1., 0));

        assert_eq!(used(&roster(&battle())), (10., 10));
    }

    #[test]
    fn others_share_the_interpolated_instant_of_the_player() {
        let mut snap = battle();
        // One round in flight, one that has not moved since it left the muzzle.
        snap.shots = [1., 0.]
            .map(|age| sky_battle::Projectile { age, v: Vec3::X * 1200., ..Default::default() })
            .to_vec();
        let s = sample();
        let now = present(&snap, &s, 0.25);
        assert!((now.shots[0].p.x + 1200. * 0.75 / 120.).abs() < 1e-3);
        assert!((now.shots[0].age - 1. + 0.75 / 120.).abs() < 1e-6);
        assert_eq!((now.shots[1].p, now.shots[1].age), (snap.shots[1].p, 0.));
        // One tick after the launch the first drawn instant is the launch itself.
        let muzzle = Vec3::new(40., 900., -7.);
        let v = Vec3::X * 1200.;
        snap.shots = vec![sky_battle::Projectile {
            p: muzzle + v * sky_battle::DT,
            v,
            age: sky_battle::DT,
            ..Default::default()
        }];
        let first = present(&snap, &s, 0.).shots[0];
        assert!(first.p.abs_diff_eq(muzzle, 1e-3) && first.age == 0., "{first:?}");
        let last = present(&snap, &s, 1.).shots[0];
        assert_eq!((last.p, last.age), (snap.shots[0].p, sky_battle::DT));
        let pose = Pose { p: muzzle, q: Quat::IDENTITY, v };
        snap.debris = vec![Fragment { owner: 5, part: Part::Port, pose, age: 0. }];
        assert_eq!(present(&snap, &s, 0.).debris[0].pose.p, muzzle);
        assert_eq!(now.player().pose.p, s.p);
        let moved = now.planes[1].pose.p - snap.planes[1].pose.p;
        assert!(moved.abs_diff_eq(Vec3::X * -240. * 0.75 / 120., 1e-3));
        assert_eq!(present(&snap, &s, 1.).planes[1].pose.p, snap.planes[1].pose.p);
    }

    #[test]
    fn a_craft_frame_projects_like_the_scene() {
        let s = sample();
        let mut base = Uniforms::zeroed();
        let eye = Vec3::new(3., 6., 40.);
        let vp = Mat4::perspective_infinite_reverse_rh(0.8, 1.7, 0.5)
            * Mat4::look_at_rh(eye, Vec3::new(60., 40., -200.), Vec3::Y);
        base.vp = vp.to_cols_array();
        base.light = Mat4::IDENTITY.to_cols_array();
        base.district = vp.to_cols_array();
        base.origin = s.p.extend(1.).to_array();
        base.eye = eye.extend(4.).to_array();
        for c in gather(&battle()) {
            let u = frame(&base, &c, 3, 0.);
            let tip = c.q * Vec3::new(8., 0., 1.);
            let own = Mat4::from_cols_array(&u.vp).project_point3(tip);
            let scene = vp.project_point3(c.p + tip - s.p);
            assert!(own.abs_diff_eq(scene, 1e-3), "{own} {scene}");
            let camera = Vec3::from_slice(&u.eye[..3]) + c.p;
            assert!(camera.abs_diff_eq(s.p + eye, 2e-3));
            // The mirror flag and the clock survive.
            assert_eq!([u.origin[3], u.eye[3]], [1., 4.]);
        }
    }

    #[test]
    fn splitting_keeps_every_triangle_once_and_in_its_section() {
        let outfit = world::outfit_for(false);
        let proxy = world::aircraft_proxy_for(&outfit, false);
        for m in [&outfit, &proxy] {
            let (indices, ranges) = partition(m);
            let sorted = |v: &[u32]| {
                let mut t: Vec<_> = v.chunks_exact(3).map(|t| [t[0], t[1], t[2]]).collect();
                t.sort_unstable();
                t
            };
            let ends = [0, m.glass_start, m.cut, m.indices.len() as u32];
            for (k, parts) in ranges.iter().enumerate() {
                assert_eq!([parts[0].start, parts[3].end], [ends[k], ends[k + 1]]);
                let span = ends[k] as usize..ends[k + 1] as usize;
                assert_eq!(sorted(&indices[span.clone()]), sorted(&m.indices[span]));
            }
        }
    }

    #[test]
    fn extra_reflection_trees_are_closed_and_the_awacs_fits_its_shadow() {
        let liner = awacs();
        assert!(liner.vertices.iter().all(|v| Vec3::from(v.p).length() < LINER));
        let proxy = world::aircraft_proxy_for(&world::outfit_for(false), false);
        let mut words = vec![[0.; 4]; 14];
        let trees = append_trees(&mut words, &proxy, &liner);
        assert!(trees.parts[0] == 14 && trees.liner > 14);
        let mut at = 14;
        for root in trees.parts.into_iter().chain([trees.liner]).filter(|&r| r > 0) {
            assert_eq!(root as usize, at);
            at = words[at][3] as usize;
        }
        assert_eq!(at, words.len());
    }
}
