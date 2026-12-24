//! CPU-only decision replay, never an approval for the renderer. The closed
//! fixture contains just the sampled facade patches. The second view withholds
//! unverified full-world inputs. No proxies, screenshots or GPU jobs escape it.
#![cfg(not(feature = "survey143"))]

use super::{kovik, proxy::*, Mesh, Vertex};
use crate::period::TimeOfDay;
use glam::{Mat4, Vec2, Vec3, Vec4};
use std::collections::HashSet;
use std::io::{self, BufWriter, Write};
use std::time::Instant;

#[allow(dead_code)]
#[path = "../apple/route.rs"]
mod route;

// Frozen balanced-flight dimensions (bench/render020/measure.py, FIXED).
const INPUT: Vec2 = Vec2::new(1536., 1081.);
const OUTPUT: Vec2 = Vec2::new(2853., 2007.);
const NEAR: f32 = 0.55;
const SAMPLES: usize = 91; // ±1 second about the original photo, at 45 Hz.

// Catalogue anchors from reports/world150/inventory.csv and world152/04.csv.
// The packets contain faces, not building ownership. Keep complete triangles
// by centroid in disjoint 40 m squares. These are patches, not whole buildings.
const LOTS: [(u64, f32, f32); 9] = [
    (0x01_1c4673a7c7, 1148.254, -3457.215),
    (0x04_15ad8e2d5a, 2794.270, -3894.781), // behind 04-ab3ceb1cb5
    (0x04_2b398d574a, 2686.441, -3720.505),
    (0x04_3171c5ea9f, 2428.712, -3575.777),
    (0x04_4a64564e88, 2345.897, -3590.409),
    (0x04_ab3ceb1cb5, 2795.719, -3820.930),
    (0x04_d4b49ac3e0, 2925.522, -3822.496),
    (0x07_6299537098, 2607.627, -2189.654),
    (0x07_697fcd9c42, 2566.548, -2127.739),
];

#[derive(Default)]
struct Patch {
    positions: Vec<[f32; 3]>,
    indices: Vec<u32>,
    materials: Vec<u32>,
    glass: bool,
}

impl Patch {
    fn source(&self) -> Source<'_> {
        Source {
            positions: &self.positions,
            indices: &self.indices,
            materials: Some(&self.materials),
            locked: &[],
        }
    }

    fn add(&mut self, face: [Vertex; 3]) {
        // No ribbons, animated surfaces, flags, lights or paving. These
        // materials have constant paint, a reconstructed normal and no UVs.
        let [r, g, b, k] = face[0].paint;
        assert!(face
            .iter()
            .all(|v| v.n == [0.6, -0.8, 0.] && v.paint == face[0].paint && v.part == 3.5));
        self.glass |= matches!(k as u8, 32 | 37 | 49);
        let rgb = [r, g, b].map(|c| (c.sqrt() * 255.).round() as u8);
        self.materials
            .push(u32::from_le_bytes([rgb[0], rgb[1], rgb[2], k as u8]));
        let i = self.positions.len() as u32;
        self.positions.extend(face.map(|v| v.p));
        self.indices.extend([i, i + 1, i + 2]);
    }

    // Stronger than a zero Hausdorff bound. Require the same oriented
    // triangles and constant hit attributes, allowing identical duplicates.
    fn same_surfaces(&self, p: &Proxy) -> bool {
        let faces = |xyz: &[[f32; 3]], indices: &[u32], materials: &[u32]| {
            indices
                .chunks_exact(3)
                .zip(materials)
                .map(|(tri, &key)| {
                    (
                        std::array::from_fn::<_, 3, _>(|j| xyz[tri[j] as usize].map(f32::to_bits)),
                        key,
                    )
                })
                .collect::<HashSet<_>>()
        };
        assert_eq!(p.indices.len(), p.corners.len());
        assert_eq!(p.indices.len(), p.materials.len() * 3);
        // The certificate includes outward rounding even for identical input.
        // Compare the actual oriented surfaces and attributes bit for bit.
        p.error_m.is_finite()
            && p.indices
                .iter()
                .zip(&p.corners)
                .enumerate()
                .all(|(i, (&v, &c))| {
                    self.positions[c as usize] == p.positions[v as usize]
                        && self.materials[c as usize / 3] == p.materials[i / 3]
                })
            && faces(&self.positions, &self.indices, &self.materials)
                == faces(&p.positions, &p.indices, &p.materials)
    }
}

fn districts() -> [Patch; LOTS.len()] {
    for key in ["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"] {
        assert!(
            std::env::var_os(key).is_none(),
            "unset {key} for the embedded map"
        );
    }
    // Night disables unrelated terrain bakes on tree metadata only. District
    // faces are decoded directly from the same pages as apple/scene.rs.
    let mut city = Mesh {
        atlas: Some(127),
        bake: super::lighting::Bake::Night,
        ..Mesh::default()
    };
    let mut patches = LOTS.map(|_| Patch::default());
    kovik::districts(&mut city, |page| {
        for tile in page.scenery.iter().filter(|t| t.reach == f32::INFINITY) {
            for (patch, (_, x, z)) in patches.iter_mut().zip(LOTS) {
                let centre = Vec2::new(x, z);
                let xz = |p: Vec3| Vec2::new(p.x, p.z);
                if xz(tile.center).distance(centre) > tile.radius + 29. {
                    continue;
                }
                let range = tile.far.start as usize..tile.far.end as usize;
                for tri in page.indices[range].chunks_exact(3) {
                    let v = [tri[0], tri[1], tri[2]].map(|i| page.vertices[i as usize]);
                    if !matches!(v[0].paint[3] as u8, 0..=5 | 32 | 33 | 37..=41 | 48 | 49) {
                        continue;
                    }
                    let [a, b, c] = v.map(|v| Vec3::from(v.p));
                    let n = (b - a).cross(c - a);
                    if (xz((a + b + c) / 3.) - centre).abs().max_element() < 20.
                        && n.length_squared() > 1e-10
                        && n.y.abs() < 0.7 * n.length()
                    {
                        patch.add(v);
                    }
                }
            }
        }
    });
    patches
}

struct Asset {
    object: Object,
    patch: Patch,
    exact: Proxy,
    same: bool,
    bounded: Option<f32>,
}

fn assets(out: &mut dyn Write) -> io::Result<Vec<Asset>> {
    writeln!(out, "lot,x,z,min_x,min_y,min_z,max_x,max_y,max_z,glass,source_hash,seam_hash,triangles,positions_in_soup,exact_triangles,exact_positions,exact_m,identical_hit_faces,exact_us,bounded_triangles,bounded_m,bounded_us")?;
    let mut assets = vec![];
    for ((id, x, z), patch) in LOTS.into_iter().zip(districts()) {
        assert!(!patch.materials.is_empty(), "empty facade patch {id:012x}");
        let bounds = Aabb::of(&patch.positions);
        let [x0, y0, z0] = bounds.min;
        let [x1, y1, z1] = bounds.max;
        let object = Object {
            id,
            class: Class::Building,
            bounds,
            reflective: patch.glass,
            local_space: false,
            seam_group: None,
        };
        let s = patch.source();
        let tic = Instant::now();
        let exact = build(&s, Mode::Exact).unwrap();
        let us = tic.elapsed().as_micros();
        assert_eq!(exact.source_hash, source_hash(&s));
        let same = patch.same_surfaces(&exact);
        // The bounded candidate is measured only. No error bound on window
        // normals or hit materials is implied by its geometric certificate.
        let tic = Instant::now();
        let q = build(
            &s,
            Mode::Bounded {
                max_error_m: 0.25,
                target_ratio: 0.5,
            },
        );
        let bounded_us = tic.elapsed().as_micros();
        let (tris, bounded) = match q {
            Ok(p) => {
                assert_eq!(p.source_hash, exact.source_hash);
                assert_eq!(p.seam_hash, exact.seam_hash);
                (p.indices.len() / 3, Some(p.error_m))
            }
            Err(BuildError::OverBudget { .. }) => (0, None),
            Err(e) => panic!("{id:012x} {e:?}"),
        };
        writeln!(out, "{id:012x},{x},{z},{x0},{y0},{z0},{x1},{y1},{z1},{},{:016x},{:016x},{},{},{},{},{},{same},{us},{tris},{},{bounded_us}",
            patch.glass, exact.source_hash, exact.seam_hash, exact.source_triangles,
            patch.positions.len(), exact.indices.len()/3, exact.positions.len(),
            exact.error_m, bounded.unwrap_or(f32::INFINITY))?;
        assets.push(Asset {
            object,
            patch,
            exact,
            same,
            bounded,
        });
    }
    Ok(assets)
}

struct Camera {
    p: Vec3,
    eye: Vec3,
    vp: Mat4,
    fx: f32,
    fy: f32,
}

#[derive(Clone, Copy)]
struct Screen {
    inside: bool,
    outside: bool,
    depth: f32,
    pixels: f32,
    projection: Projection,
}

impl Camera {
    fn new(leg: usize, time: f32) -> Self {
        // route::fly quantizes the aircraft position to a simulation tick.
        // The chase camera uses the requested pose and drawable aspect.
        let tick = ((time + 2.) * 120.).round() / 120. - 2.;
        let p = route::at(leg, tick).p;
        let (offset, vp) = route::at(leg, time).camera(OUTPUT.x / OUTPUT.y);
        Self {
            p,
            eye: p + offset,
            vp,
            fx: vp.row(0).truncate().length(),
            fy: vp.row(1).truncate().length(),
        }
    }

    fn clip(&self, p: [f32; 3]) -> Vec4 {
        self.vp * (Vec3::from(p) - self.p).extend(1.)
    }

    fn screen(&self, b: Aabb) -> Screen {
        let mut lo = Vec2::splat(f32::INFINITY);
        let mut hi = -lo;
        let mut depth = f32::INFINITY;
        let mut off_axis = 0f32;
        for i in 0..8 {
            let c = self.clip(std::array::from_fn(|j| {
                if i & (1 << j) == 0 {
                    b.min[j]
                } else {
                    b.max[j]
                }
            }));
            depth = depth.min(c.w);
            if c.w > NEAR {
                let xy = c.truncate().truncate() / c.w;
                lo = lo.min(xy);
                hi = hi.max(xy);
                off_axis = off_axis.max((xy / Vec2::new(self.fx, self.fy)).length());
            }
        }
        // Never mistake an unprojectable or near-plane crossing box for
        // proof of invisibility. No visual estimate is issued for it.
        let valid = depth > NEAR;
        let focal = |dim: Vec2| 0.5 * (dim.x * self.fx).max(dim.y * self.fy);
        Screen {
            inside: valid && lo.max_element() <= 1. && hi.min_element() >= -1.,
            outside: valid && (lo.min_element() < -1. || hi.max_element() > 1.),
            depth,
            pixels: if valid {
                ((hi - lo) * OUTPUT * 0.5).max_element()
            } else {
                0.
            },
            projection: Projection {
                focal_in_px: focal(INPUT),
                focal_out_px: focal(OUTPUT),
                off_axis,
            },
        }
    }

    // Clear-weather upper bound from common.wgsl::fog. Ignore all extra
    // extinction and cloud cover. They cannot prove total occlusion here.
    fn transmission(&self, b: Aabb) -> f32 {
        let hi = Vec3::from(b.max);
        let d = self.eye.distance(self.eye.clamp(Vec3::from(b.min), hi));
        let h = (self.eye.y.max(0.) + hi.y.max(0.)) * 0.5;
        (-d * 0.74 * 0.000032 * (-h * 0.00015).exp()).exp()
    }
}

// Sparse nearest-surface comparisons between sampled patches at real input
// pixel centres. No tree, full-city, MSAA or temporal filter coverage proof.
// Never use these counts to hide a patch or to relax its peak error budget.
const GRID: usize = 128 * 90;
fn probes(camera: &Camera, a: &Asset, depth: &mut [f32]) {
    for tri in a.patch.positions.chunks_exact(3) {
        let clip = [tri[0], tri[1], tri[2]].map(|p| camera.clip(p));
        if clip.iter().any(|p| p.w <= NEAR) {
            continue;
        }
        let [a, b, c] = clip.map(|p| {
            let xy = (Vec2::new(p.x, -p.y) / p.w + Vec2::ONE) * (INPUT * 0.5);
            (xy - Vec2::splat(6.5)) / 12.
        });
        let lo = a.min(b).min(c).ceil().max(Vec2::ZERO).as_ivec2();
        let hi = a.max(b).max(c).floor().min(Vec2::new(127., 89.)).as_ivec2();
        if lo.x > hi.x || lo.y > hi.y {
            continue;
        }
        let area = (b - a).perp_dot(c - a);
        if area.abs() < 1e-9 {
            continue;
        }
        for y in lo.y..=hi.y {
            for x in lo.x..=hi.x {
                let q = Vec2::new(x as f32, y as f32) - a;
                let v = q.perp_dot(c - a) / area;
                let w = (b - a).perp_dot(q) / area;
                let u = 1. - v - w;
                if u.min(v).min(w) >= 0. {
                    let d = u / clip[0].w + v / clip[1].w + w / clip[2].w;
                    let k = (x + y * 128) as usize;
                    depth[k] = depth[k].max(d);
                }
            }
        }
    }
}

fn coverage(cam: &Camera, assets: &[Asset], screen: &[Screen]) -> Vec<(usize, usize)> {
    let mut nearest = vec![0f32; GRID];
    let mut depths = vec![vec![0f32; GRID]; assets.len()];
    for ((a, s), buffer) in assets.iter().zip(screen).zip(&mut depths) {
        if s.inside {
            probes(cam, a, buffer);
            for (best, &z) in nearest.iter_mut().zip(buffer.iter()) {
                *best = best.max(z);
            }
        }
    }
    depths
        .iter()
        .map(|buffer| {
            let mut covered = 0;
            let mut samples = 0;
            for (&z, &front) in buffer.iter().zip(&nearest) {
                if z > 0. {
                    samples += 1;
                    covered += usize::from(front > z * 1.00001);
                }
            }
            (samples, covered)
        })
        .collect()
}

fn receiver_set(screen: &[Screen]) -> (Receivers, Projection) {
    // Overestimate all three traced effects by including every projectable
    // patch, even those outside the camera and non-glass surfaces. A box
    // crossing the frustum edge participates in BOTH minima.
    let nearest = |test: fn(&Screen) -> bool| {
        screen
            .iter()
            .filter(|s| test(s))
            .map(|s| s.depth)
            .reduce(f32::min)
    };
    let mut p = screen[0].projection;
    for s in screen {
        p.off_axis = p.off_axis.max(s.projection.off_axis);
    }
    (
        Receivers {
            in_frustum_m: nearest(|s| s.inside),
            out_frustum_m: nearest(|s| s.outside),
        },
        p,
    )
}

fn pixels(s: Screen, error: f32) -> [f32; 2] {
    if !s.inside || error >= s.depth - NEAR {
        return [f32::INFINITY; 2];
    }
    let p = s.projection;
    [p.focal_in_px, p.focal_out_px].map(|f| error * (1. + p.off_axis) * f / (s.depth - error))
}

fn submit(registry: &mut Registry, change: Change, log: &mut dyn Write) -> io::Result<Impact> {
    let mut impact = registry.apply(change);
    impact.affected.sort();
    impact.reused.sort();
    writeln!(
        log,
        "change={} {:?} old={:?} new={:?} sweep={:?} invalidated={:?}",
        impact.change,
        change,
        impact.old_revision,
        impact.new_revision,
        impact.region,
        impact.invalidated
    )?;
    for (id, effect, why) in &impact.affected {
        writeln!(log, "  {id:012x} {effect:?} {why:?}")?;
    }
    for (id, what, why) in &impact.reused {
        writeln!(log, "  {id:012x} reuse {what} ({why})")?;
    }
    Ok(impact)
}

// An old job must fail both before and after the replacement is committed.
// This also covers the ABA case where removal erased the previous counter.
fn reused_id(r: &mut Registry, a: Object, s: Source<'_>, log: &mut dyn Write) -> io::Result<()> {
    let id = a.id;
    submit(r, Change::Add(a), log)?;
    let old = r.request(id).unwrap();
    let old_mesh = build(&s, Mode::Exact).unwrap();
    let removed = submit(r, Change::Remove(id), log)?;
    assert!(removed.invalidated.contains(&id));
    assert_eq!(removed.region, Some(a.bounds));
    for e in Effect::SELECTABLE {
        assert!(removed.affected.contains(&(id, e, Reason::Removed)));
    }
    assert!(r
        .publish(1, 0, |_, _| None)
        .items
        .iter()
        .all(|it| it.object != id));
    assert_eq!(
        r.land(old, Ok(old_mesh.clone())),
        Landing::Stale { current: None }
    );

    let shifted: Vec<_> = s
        .positions
        .iter()
        .map(|&[x, y, z]| [x + 64., y, z])
        .collect();
    let bounds = Aabb::of(&shifted);
    submit(r, Change::Add(Object { bounds, ..a }), log)?;
    let fresh = r.request(id).unwrap();
    assert_ne!(fresh.revision, old.revision);
    let stale = Landing::Stale {
        current: Some(fresh.revision),
    };
    assert_eq!(r.land(old, Ok(old_mesh.clone())), stale);
    assert_eq!(r.request(id), Some(fresh));
    let new_mesh = build(
        &Source {
            positions: &shifted,
            ..s
        },
        Mode::Exact,
    )
    .unwrap();
    assert_ne!(new_mesh.source_hash, old_mesh.source_hash);
    assert_eq!(r.land(fresh, Ok(new_mesh)), Landing::Accepted);
    assert_eq!(r.land(old, Ok(old_mesh)), stale);
    assert!(r.request(id).is_none());
    let changed = submit(
        r,
        Change::Deform {
            id,
            bounds: a.bounds,
        },
        log,
    )?;
    assert!(changed.invalidated.contains(&id));
    assert_eq!(changed.region, Some(bounds.union(a.bounds)));
    let restoring = r.request(id).unwrap();
    let pending = r.publish(2, 0, |_, _| None);
    let item = pending.items.iter().find(|it| it.object == id).unwrap();
    assert_eq!(item.revision, restoring.revision);
    assert!(item.proxy.is_none() && item.tiers.iter().all(|(_, t)| *t == Tier::Full));
    let restored = build(&s, Mode::Exact).unwrap();
    assert_eq!(r.land(restoring, Ok(restored)), Landing::Accepted);
    writeln!(
        log,
        "reused_id={id:012x} stale_rejected=3 removed_absent=true pending_full=true restored=true"
    )
}

#[test]
fn kovik_proxy_replay_reused_id() {
    let positions = [[0., 0., 0.], [0., 2., 0.], [1., 0., 0.]];
    let source = Source {
        positions: &positions,
        indices: &[0, 1, 2],
        materials: None,
        locked: &[],
    };
    let a = Object {
        id: 1,
        class: Class::Building,
        bounds: Aabb::of(&positions),
        reflective: false,
        local_space: false,
        seam_group: None,
    };
    let mut r = Registry::new(TimeOfDay::Day.sun().to_array(), Reach::default());
    reused_id(&mut r, a, source, &mut io::sink()).unwrap();
}

fn report(name: &str) -> io::Result<Box<dyn Write>> {
    if let Some(path) = std::env::var_os("SKYARC_PROXY_OUT") {
        let path = std::path::PathBuf::from(path);
        std::fs::create_dir_all(&path)?;
        let file = std::fs::File::create_new(path.join(name))?;
        Ok(Box::new(BufWriter::new(file)))
    } else {
        Ok(Box::new(io::stdout()))
    }
}

#[test]
#[ignore = "offline CPU replay of embedded Kovik districts"]
fn kovik_proxy_replay() -> io::Result<()> {
    let mut builds = report("kovik-build.csv")?;
    let mut log = report("kovik-changes.log")?;
    let mut rows = report("kovik-frames.csv")?;
    let assets = assets(&mut builds)?;
    builds.flush()?;
    let mut r = Registry::new(TimeOfDay::Day.sun().to_array(), Reach::default());
    for a in &assets {
        submit(&mut r, Change::Add(a.object), &mut log)?;
        let ticket = r.request(a.object.id).unwrap();
        assert_eq!(r.land(ticket, Ok(a.exact.clone())), Landing::Accepted);
    }
    let index = |id: u64| assets.binary_search_by_key(&id, |a| a.object.id).unwrap();
    assert!(assets
        .windows(2)
        .all(|pair| pair[0].object.id < pair[1].object.id));
    writeln!(log, "algorithm={ALGORITHM} weather=0 visibility=0 view=UpscaledFlight in=1536x1081 out=2853x2007 samples=45Hz near={NEAR}m")?;
    writeln!(log, "Scope: patches only. No hidden proof. No full-world receiver audit; release remains Full. No GPU, streamed trees, collision, indirect-light or pixel validation.")?;
    writeln!(rows, "shot,period,frame,t,lot,cam_x,cam_y,cam_z,sun_y,focal_in,focal_out,off_axis,front_depth_m,frustum,footprint_px,probe_pixels,covered_by_other_patch,transmission_upper,exact_in_px,exact_out_px,bounded_in_px,bounded_out_px,receiver_in_m,receiver_out_m,shadow_gain_floor,change,snapshot,revision,visual,texture,ray,reflection,shadow,full_world_visual,full_world_rt,receiver_off_axis,ray_in_px,ray_out_px,shadow_in_px,shadow_out_px")?;
    let mut totals = [0usize; 2];
    let mut occluded = 0;
    for (period, time) in [TimeOfDay::Day, TimeOfDay::Dusk].into_iter().enumerate() {
        let sun = time.sun();
        if period != 0 {
            let impact = submit(&mut r, Change::Sun(sun.to_array()), &mut log)?;
            assert!(impact.invalidated.is_empty());
            for a in &assets {
                let id = a.object.id;
                for e in [Effect::Shadow, Effect::Indirect] {
                    assert!(impact.affected.contains(&(id, e, Reason::SunMoved)));
                }
                assert!(r.request(id).is_none());
            }
        }
        for leg in [5, 6, 10] {
            let shot = route::number(period, leg);
            let view = shot as u64 * 2;
            let mut previous = vec![[Tier::Full; 2]; assets.len()];
            let mut switches = [0usize; 2];
            let mut proxies = [0usize; 2];
            let mut hits = [0usize; 2];
            for i in 0..SAMPLES {
                let frame = i as u64 + 1;
                let t = route::LEGS[leg].photo + (i as f32 - 45.) / 45.;
                let cam = Camera::new(leg, t);
                let screen: Vec<_> = assets.iter().map(|a| cam.screen(a.object.bounds)).collect();
                let probes = coverage(&cam, &assets, &screen);
                let (rx, projection) = receiver_set(&screen);
                let evidence = |id, e: Effect| {
                    let j = index(id);
                    let a = &assets[j];
                    let s = screen[j];
                    let traced = e.traced();
                    if !traced && !s.inside {
                        return None;
                    }
                    Some(Evidence {
                        object: id,
                        view_id: view,
                        effect: e,
                        frame,
                        view: View::UpscaledFlight,
                        projection: if traced { projection } else { s.projection },
                        receivers: if traced {
                            rx
                        } else {
                            Receivers {
                                in_frustum_m: Some(s.depth),
                                out_frustum_m: None,
                            }
                        },
                        footprint_px: if traced {
                            OUTPUT.max_element()
                        } else {
                            s.pixels
                        },
                        sun_y: sun.y,
                        // Unit gain is valid only for identical oriented geometry
                        // and hit attributes: zero displacement in this fixture.
                        projection_gain: a.same.then_some(1.),
                        uncovered: 1.,
                        transmittance: if traced {
                            1.
                        } else {
                            cam.transmission(a.object.bounds)
                        },
                        contrast: 1.,
                        protected: false,
                        hidden_proof: None,
                        attribute_error_m: a.same.then_some(0.),
                    })
                };
                let local = r.publish(frame, view, evidence);
                // Independent view history. In the open world no material audit
                // or complete offscreen receiver inventory has been approved.
                let world = r.publish(frame, view + 1, |id, e| {
                    let mut ev = evidence(id, e)?;
                    ev.attribute_error_m = None;
                    ev.receivers.out_frustum_m = None;
                    Some(ev)
                });
                assert_eq!(local.change, r.change_id());
                assert_eq!(local.change, world.change);
                assert_eq!(local.items.len(), assets.len());
                assert_eq!(world.items.len(), assets.len());
                for (j, (it, reference)) in local.items.iter().zip(&world.items).enumerate() {
                    let a = &assets[j];
                    let id = a.object.id;
                    let s = screen[j];
                    assert_eq!(it.object, id);
                    assert_eq!(reference.object, id);
                    assert_eq!(it.revision, r.revision(id).unwrap());
                    assert_eq!(reference.revision, it.revision);
                    assert!(reference.tiers.iter().all(|(_, t)| *t == Tier::Full));
                    assert!(it.tiers.iter().all(|(_, t)| *t != Tier::Hidden));
                    let visual = it.tier(Effect::Visual);
                    let ray = it.tier(Effect::Ray);
                    assert_eq!(visual, it.tier(Effect::Texture));
                    assert_eq!(ray, it.tier(Effect::Shadow));
                    assert_eq!(ray, it.tier(Effect::Reflection));
                    if rx.in_frustum_m.is_none() || rx.out_frustum_m.is_none() {
                        assert_eq!(ray, Tier::Full);
                    }
                    if !s.inside {
                        assert_eq!(visual, Tier::Full);
                    }
                    let active = visual == Tier::Proxy || ray == Tier::Proxy;
                    assert_eq!(it.proxy.is_some(), active);
                    if let Some(p) = &it.proxy {
                        assert!(frame >= 8 && a.same);
                        assert_eq!(p.source_hash, a.exact.source_hash);
                        assert_eq!(p.materials, a.exact.materials);
                    }
                    for (k, tier) in [visual, ray].into_iter().enumerate() {
                        switches[k] += usize::from(previous[j][k] != tier);
                        proxies[k] += usize::from(tier == Tier::Proxy);
                        previous[j][k] = tier;
                    }
                    let (sampled, covered) = probes[j];
                    hits[0] += sampled;
                    hits[1] += covered;
                    let [ei, eo] = pixels(s, a.exact.error_m);
                    let [bi, bo] = pixels(s, a.bounded.unwrap_or(f32::INFINITY));
                    let depth = rx.in_frustum_m.zip(rx.out_frustum_m).map(|(x, y)| x.min(y));
                    let receiver = Screen {
                        inside: a.same && depth.is_some(),
                        depth: depth.unwrap_or_default(),
                        projection,
                        ..s
                    };
                    let [ri, ro] = pixels(receiver, a.exact.error_m);
                    let [si, so] = pixels(receiver, a.exact.error_m / sun.y);
                    writeln!(rows, "{shot:02},{time:?},{frame},{t:.6},{id:012x},{},{},{},{},{},{},{},{},{},{},{sampled},{covered},{},{ei},{eo},{bi},{bo},{},{},{},{},{},{},{visual:?},{:?},{ray:?},{:?},{:?},{:?},{:?},{},{ri},{ro},{si},{so}",
                        cam.eye.x, cam.eye.y, cam.eye.z, sun.y, s.projection.focal_in_px,
                        s.projection.focal_out_px, s.projection.off_axis, s.depth, s.inside, s.pixels,
                        cam.transmission(a.object.bounds), rx.in_frustum_m.unwrap_or(f32::INFINITY),
                        rx.out_frustum_m.unwrap_or(f32::INFINITY), sun.y.recip(), local.change,
                        local.id, it.revision, it.tier(Effect::Texture), it.tier(Effect::Reflection),
                        it.tier(Effect::Shadow), reference.tier(Effect::Visual), reference.tier(Effect::Ray),
                        projection.off_axis)?;
                }
            }
            for k in 0..2 {
                totals[k] += proxies[k];
            }
            occluded += hits[1];
            let summary = format!("shot={shot:02} {time:?} {} object_frames={} visual_rt_proxy={proxies:?} switches={switches:?} sampled_covered={hits:?} hidden=0 full_world_proxy=0", route::LEGS[leg].name, SAMPLES * assets.len());
            writeln!(log, "{summary}")?;
            if std::env::var_os("SKYARC_PROXY_OUT").is_some() {
                println!("{summary}");
            }
        }
    }
    rows.flush()?;
    // Detached counterfactual after all unmodified camera samples, so the
    // audit cannot change the numbered route. Keep all adjacent receivers.
    let mut edits = Registry::new(TimeOfDay::Dusk.sun().to_array(), Reach::default());
    let focus = &assets[index(0x04_15ad8e2d5a)];
    for a in &assets {
        if a.object.id != focus.object.id {
            submit(&mut edits, Change::Add(a.object), &mut log)?;
        }
    }
    reused_id(&mut edits, focus.object, focus.patch.source(), &mut log)?;
    log.flush()?;
    assert!(occluded > 0, "no cross-patch coverage in probes");
    assert!(
        totals.iter().all(|&n| n > 0),
        "no closed-fixture transition: {totals:?}"
    );
    Ok(())
}
