//! 0.10.23 · 05 — Metal hardware intersection against the proxy Registry.
//!
//! Wired from graphics/src/apple/mod.rs for macOS test builds only. The same
//! ten boxes and Registry flow as ../oracle. Every ray segment (primary,
//! shadow, mirror probe, reflected, bounce, sun visibility) is intersected
//! by `intersector<triangle_data>` in a Metal fragment shader on an AS from
//! `Rays::build`, then read back. There is no software fallback: without
//! Apple9 render-stage ray tracing the test fails. The CPU triangle oracle
//! (geometry.rs) is only a third, independent reference.
//!
//! Per stage the original meshes get a fresh AS ("full"). Each snapshot gets
//! its own AS from exactly the items, revisions, tiers and proxies it lists
//! ("variant"); a variant AS is reused only when its f32 vertex stream is
//! bit-identical to one already built from an earlier snapshot.
use super::{ray::Rays, render::Gate};
use crate::world::proxy::{
    self, Change, Effect, Evidence, Impact, Landing, Projection, Proxy, Reach, Receivers, Registry,
    Snapshot, Ticket, Tier, View,
};
use metal::{
    CommandQueue, CompileOptions, Device, MTLClearColor, MTLCommandBufferStatus, MTLLoadAction,
    MTLPixelFormat, MTLPrimitiveType, MTLRegion, MTLStorageMode, MTLStoreAction, MTLTextureUsage,
    RenderPassDescriptor, RenderPipelineDescriptor, RenderPipelineState, TextureDescriptor,
};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fmt::Write as _;

#[path = "../oracle/geometry.rs"]
#[allow(dead_code)]
mod geometry;
use geometry::{
    blocks, unit, Box3, Hit, Scene, BACK, CONTROL, DIFFUSE, DISTANT, EYE, FAR_GLASS, FAR_WALL,
    GLASS, NEIGHBOUR, TOWER, V, WATER,
};

// graphics/src/world/lighting/period.rs, as in ../oracle/oracle.rs.
const DAY: V = [0.63, 0.92, 0.42];
const DUSK: V = [-0.46, 0.162, -1.];
const TWILIGHT: V = [-0.285, -0.038128457, -1.];
/// GPU ray minimum. No legitimate hit is closer than metres; this only
/// rejects self-hits from f32 origins on the surface just left.
const TMIN: f64 = 0.01;
/// Index 0 is the primary ray. The rest are the oracle receivers that
/// trace (CONTROL/Texture has no ray and stays in the CPU oracle).
const KEYS: [(u64, Effect); 9] = [
    (0, Effect::Ray),
    (NEIGHBOUR, Effect::Shadow),
    (DISTANT, Effect::Shadow),
    (GLASS, Effect::Reflection),
    (WATER, Effect::Reflection),
    (DIFFUSE, Effect::Indirect),
    (CONTROL, Effect::Shadow),
    (FAR_WALL, Effect::Indirect),
    (FAR_GLASS, Effect::Reflection),
];

const MSL: &str = r#"
#include <metal_stdlib>
#include <metal_raytracing>
using namespace metal;
using namespace metal::raytracing;
struct Probe { packed_float3 origin; float tmin; packed_float3 direction; float tmax; };
struct Cover { float4 position [[position]]; };
vertex Cover probe_vs(uint v [[vertex_id]]) {
    float2 p = float2(float((v << 1) & 2), float(v & 2));
    Cover c;
    c.position = float4(p * 2.0 - 1.0, 0.0, 1.0);
    return c;
}
fragment float4 probe_fs(Cover in [[stage_in]],
                         constant Probe *probes [[buffer(0)]],
                         constant uint &count [[buffer(1)]],
                         primitive_acceleration_structure scene [[buffer(2)]]) {
    uint i = uint(in.position.x);
    if (i >= count) return float4(-3.0, 0.0, 0.0, float(i));
    Probe q = probes[i];
    ray r(float3(q.origin), float3(q.direction), q.tmin, q.tmax);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(false);
    intersection_result<triangle_data> h = tracer.intersect(r, scene);
    if (h.type != intersection_type::triangle) return float4(-1.0, 0.0, 0.0, float(i));
    return float4(h.distance, float(h.primitive_id), 1.0, float(i));
}
"#;

fn add(a: V, b: V) -> V {
    std::array::from_fn(|k| a[k] + b[k])
}
fn sub(a: V, b: V) -> V {
    std::array::from_fn(|k| a[k] - b[k])
}
fn mul(a: V, t: f64) -> V {
    a.map(|x| x * t)
}
fn dot(a: V, b: V) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross([a, b, c]: V, [x, y, z]: V) -> V {
    [b * z - c * y, c * x - a * z, a * y - b * x]
}
fn direction(v: V) -> [f32; 3] {
    unit(v).map(|x| x as f32)
}

/// What one traced or analytic sample resolved to.
#[derive(Clone, Copy, Debug)]
struct Obs {
    id: u64,
    face: u32,
    prim: usize,
    m: f64,
    value: f64,
}
impl Obs {
    fn constant(id: u64, value: f64) -> Self {
        Obs {
            id,
            face: 0,
            prim: 0,
            m: 0.,
            value,
        }
    }
    fn cpu(h: Hit) -> Self {
        Obs {
            id: h.id,
            face: h.face,
            prim: h.primitive,
            m: h.distance,
            value: h.value,
        }
    }
    /// Instance and face key exact; f32 hardware distance and derived value
    /// within a bound far below any scene feature (all gaps are metres).
    fn agrees(self, o: Obs) -> bool {
        self.id == o.id
            && self.face == o.face
            && (self.m - o.m).abs() <= 1e-3 + 1e-5 * self.m.abs().max(o.m.abs())
            && (self.value - o.value).abs() <= 1e-4 + 1e-5 * self.value.abs()
    }
    fn csv(self) -> String {
        format!(
            "{},{},{},{:.6},{:.9}",
            self.id, self.face, self.prim, self.m, self.value
        )
    }
}

/// Hit table entry for one primitive of one AS (primitive_id indexes it).
#[derive(Clone, Copy, Debug)]
struct Tri {
    id: u64,
    face: u32,
    local: usize,
    tint: f64,
    normal: V,
}
#[derive(Default)]
struct Soup {
    points: Vec<[f32; 3]>,
    tris: Vec<Tri>,
}
impl Soup {
    /// Mirrors geometry::Scene::append, but emits the f32 soup Metal gets.
    fn append(&mut self, b: Box3, proxy: Option<&Proxy>) {
        let mesh = b.mesh();
        let src = mesh.source();
        let (p, i, m) = match proxy {
            Some(x) => {
                assert_eq!(x.source_hash, proxy::source_hash(&src));
                (
                    x.positions.as_slice(),
                    x.indices.as_slice(),
                    x.materials.as_slice(),
                )
            }
            None => (src.positions, src.indices, src.materials.unwrap()),
        };
        assert_eq!(i.len(), m.len() * 3);
        let origin = b.bounds.min.map(f64::from);
        for (local, tri) in i.chunks_exact(3).enumerate() {
            let pts = [tri[0], tri[1], tri[2]].map(|k| add(origin, p[k as usize].map(f64::from)));
            for q in pts {
                let f = q.map(|x| x as f32);
                assert_eq!(f.map(f64::from), q, "vertex not exact in f32");
                self.points.push(f);
            }
            let [a, e, c] = pts;
            let normal = unit(cross(sub(e, a), sub(c, a)));
            self.tris.push(Tri {
                id: b.id,
                face: m[local],
                local,
                tint: b.tint,
                normal,
            });
        }
    }
    fn bits(&self) -> Vec<u32> {
        self.points.iter().flatten().map(|x| x.to_bits()).collect()
    }
    fn count(&self, id: u64) -> usize {
        self.tris.iter().filter(|t| t.id == id).count()
    }
}

#[derive(Clone, Copy)]
struct Probe {
    origin: V,
    direction: V,
    limit: f64,
}

struct Gpu {
    device: Device,
    queue: CommandQueue,
    gate: Gate,
    pipe: RenderPipelineState,
    builds: usize,
    passes: usize,
    rays: usize,
}
impl Gpu {
    fn new() -> Self {
        let device = Device::system_default().expect("no Metal device");
        super::ray::support(&device)
            .expect("hardware ray tracing unavailable; this test has no software path");
        let queue = device.new_command_queue();
        let lib = device
            .new_library_with_source(MSL, &CompileOptions::new())
            .expect("probe MSL");
        let desc = RenderPipelineDescriptor::new();
        desc.set_vertex_function(Some(&*lib.get_function("probe_vs", None).unwrap()));
        desc.set_fragment_function(Some(&*lib.get_function("probe_fs", None).unwrap()));
        let color = desc.color_attachments().object_at(0).unwrap();
        color.set_pixel_format(MTLPixelFormat::RGBA32Float);
        let pipe = device
            .new_render_pipeline_state(&desc)
            .expect("probe pipeline");
        Gpu {
            device,
            queue,
            gate: Gate::default(),
            pipe,
            builds: 0,
            passes: 0,
            rays: 0,
        }
    }

    fn build(&mut self, soup: &Soup) -> Rays {
        self.builds += 1;
        let rays = Rays::build(&self.device, &self.queue, &self.gate, &soup.points)
            .expect("acceleration structure");
        assert_eq!(rays.triangles(), soup.tris.len());
        rays
    }

    /// One fragment per ray on a width×1 RGBA32Float target, read back.
    fn trace(&mut self, scene: &Rays, list: &[Probe]) -> Vec<Option<(usize, f64)>> {
        assert!(!list.is_empty() && list.len() <= 64);
        self.passes += 1;
        self.rays += list.len();
        objc::rc::autoreleasepool(|| {
            let w = list.len() as u64;
            let td = TextureDescriptor::new();
            td.set_width(w);
            td.set_height(1);
            td.set_pixel_format(MTLPixelFormat::RGBA32Float);
            td.set_storage_mode(MTLStorageMode::Shared);
            td.set_usage(MTLTextureUsage::RenderTarget);
            let target = self.device.new_texture(&td);
            let data: Vec<[f32; 8]> = list
                .iter()
                .map(|p| {
                    let o = p.origin.map(|x| x as f32);
                    let d = unit(p.direction).map(|x| x as f32);
                    [
                        o[0],
                        o[1],
                        o[2],
                        TMIN as f32,
                        d[0],
                        d[1],
                        d[2],
                        p.limit as f32,
                    ]
                })
                .collect();
            let count = list.len() as u32;
            let cmd = self.queue.new_command_buffer();
            cmd.set_label("SkyArc proxy metal probe");
            let pass = RenderPassDescriptor::new();
            let c = pass.color_attachments().object_at(0).unwrap();
            c.set_texture(Some(&*target));
            c.set_load_action(MTLLoadAction::Clear);
            c.set_store_action(MTLStoreAction::Store);
            c.set_clear_color(MTLClearColor::new(-2., 0., 0., -1.));
            let enc = cmd.new_render_command_encoder(pass);
            enc.set_render_pipeline_state(&self.pipe);
            enc.set_fragment_bytes(
                0,
                std::mem::size_of_val(data.as_slice()) as u64,
                data.as_ptr().cast(),
            );
            enc.set_fragment_bytes(1, 4, (&count as *const u32).cast());
            scene.bind(enc, 2);
            enc.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
            enc.end_encoding();
            self.gate.commit(cmd).expect("probe commit");
            assert_eq!(
                cmd.status(),
                MTLCommandBufferStatus::Completed,
                "probe pass"
            );
            let mut out = vec![[0f32; 4]; list.len()];
            target.get_bytes(
                out.as_mut_ptr().cast(),
                w * 16,
                MTLRegion::new_2d(0, 0, w, 1),
                0,
            );
            out.iter()
                .enumerate()
                .map(|(k, px)| {
                    assert_eq!(px[3], k as f32, "readback order");
                    if px[2] == 1. {
                        Some((px[1] as usize, f64::from(px[0])))
                    } else {
                        assert_eq!(px[0], -1., "fragment did not run for ray {k}");
                        None
                    }
                })
                .collect()
        })
    }
}

// Receiver geometry, copied from geometry.rs. Any drift shows up as a
// GPU/CPU mismatch, never as a silent pass.
fn roof(id: u64) -> V {
    match id {
        NEIGHBOUR => [-31.5, 5., -21.],
        DISTANT => [230., 5., 500.],
        CONTROL => [9005., 6., 9005.],
        _ => unreachable!(),
    }
}
fn mirror(id: u64) -> (V, V) {
    match id {
        GLASS => (EYE, [1.25, 32.25, 45.]),
        WATER => (EYE, [1.25, 0., 15.]),
        FAR_GLASS => ([230., 11. + 600. / 3900., 4300.], [230., 11., 4400.]),
        _ => unreachable!(),
    }
}
fn bounce(id: u64) -> (V, V) {
    match id {
        DIFFUSE => ([-22., 12., 1.], [1., 0., 0.]),
        FAR_WALL => ([248., 12., 500.], [-18., -7., 0.]),
        _ => unreachable!(),
    }
}

#[derive(Clone, Copy)]
enum Then {
    Primary,
    Shadow,
    Mirror {
        receiver: u64,
        eye: V,
        dir: V,
    },
    Radiance {
        start: V,
        dir: V,
        falloff: bool,
    },
    Sun {
        tri: Tri,
        m: f64,
        ndl: f64,
        falloff: bool,
    },
}
#[derive(Clone, Copy)]
enum State {
    Trace(Probe, Then),
    Done(Obs),
}

struct Eval {
    obs: [Obs; 9],
    touched: BTreeSet<u64>,
    sun_rays: usize,
}

fn shade(tri: Tri, m: f64, direct: f64, falloff: bool, sun: V) -> Obs {
    let sky = 0.05 + 0.15 * sun[1].max(0.);
    let mut value = tri.tint * (sky + direct);
    if falloff {
        value /= 1. + (m / 20.).powi(2);
    }
    Obs {
        id: tri.id,
        face: tri.face,
        prim: tri.local,
        m,
        value,
    }
}

/// The same chain as geometry::Scene, with every segment on the GPU.
fn evaluate(gpu: &mut Gpu, scene: &Rays, soup: &Soup, sun: V) -> Eval {
    let lit = sun[1] > 0.;
    let reach = Reach::default();
    let (reflect_m, indirect_m) = (f64::from(reach.reflection_m), f64::from(reach.indirect_m));
    let mut states = KEYS.map(|(id, effect)| match effect {
        Effect::Ray => State::Trace(
            Probe {
                origin: EYE,
                direction: [0., 0., -1.],
                limit: 1000.,
            },
            Then::Primary,
        ),
        Effect::Shadow if !lit => State::Done(Obs::constant(0, -1.)),
        Effect::Shadow => State::Trace(
            Probe {
                origin: roof(id),
                direction: sun,
                limit: 1500.,
            },
            Then::Shadow,
        ),
        Effect::Reflection => {
            let (eye, target) = mirror(id);
            let dir = unit(sub(target, eye));
            State::Trace(
                Probe {
                    origin: eye,
                    direction: dir,
                    limit: 200.,
                },
                Then::Mirror {
                    receiver: id,
                    eye,
                    dir,
                },
            )
        }
        Effect::Indirect => {
            let (start, dir) = bounce(id);
            State::Trace(
                Probe {
                    origin: start,
                    direction: dir,
                    limit: indirect_m,
                },
                Then::Radiance {
                    start,
                    dir,
                    falloff: true,
                },
            )
        }
        _ => unreachable!(),
    });
    let (mut touched, mut sun_rays) = (BTreeSet::new(), 0);
    for _round in 0..4 {
        let pending: Vec<usize> = (0..states.len())
            .filter(|&k| matches!(states[k], State::Trace(..)))
            .collect();
        if pending.is_empty() {
            break;
        }
        let probes: Vec<Probe> = pending
            .iter()
            .map(|&k| match states[k] {
                State::Trace(p, then) => {
                    if matches!(then, Then::Shadow | Then::Sun { .. }) {
                        sun_rays += 1;
                    }
                    p
                }
                State::Done(_) => unreachable!(),
            })
            .collect();
        let results = gpu.trace(scene, &probes);
        for (&k, r) in pending.iter().zip(results) {
            let State::Trace(_, then) = states[k] else {
                unreachable!()
            };
            let r = r.map(|(p, m)| (soup.tris[p], m));
            if let Some((tri, _)) = r {
                touched.insert(tri.id);
            }
            states[k] = match (then, r) {
                (Then::Primary, Some((tri, m))) => State::Done(Obs {
                    id: tri.id,
                    face: tri.face,
                    prim: tri.local,
                    m,
                    value: tri.tint,
                }),
                (Then::Primary, None) => panic!("background missing"),
                (Then::Shadow, None) => State::Done(Obs::constant(0, 1.)),
                (Then::Shadow, Some((tri, m))) => State::Done(Obs {
                    id: tri.id,
                    face: tri.face,
                    prim: tri.local,
                    m,
                    value: 0.,
                }),
                (Then::Mirror { receiver, eye, dir }, hit) => {
                    let (tri, m) = hit.expect("mirror probe missed");
                    assert_eq!(tri.id, receiver, "mirror probe hit the wrong object");
                    let start = add(eye, mul(dir, m));
                    let n = tri.normal;
                    let reflected = sub(dir, mul(n, 2. * dot(dir, n)));
                    State::Trace(
                        Probe {
                            origin: start,
                            direction: reflected,
                            limit: reflect_m,
                        },
                        Then::Radiance {
                            start,
                            dir: reflected,
                            falloff: false,
                        },
                    )
                }
                (Then::Radiance { .. }, None) => State::Done(Obs::constant(0, 0.)),
                (
                    Then::Radiance {
                        start,
                        dir,
                        falloff,
                    },
                    Some((tri, m)),
                ) => {
                    let p = add(start, mul(unit(dir), m));
                    let ndl = dot(tri.normal, sun);
                    if lit && ndl > 0. {
                        State::Trace(
                            Probe {
                                origin: p,
                                direction: sun,
                                limit: 1500.,
                            },
                            Then::Sun {
                                tri,
                                m,
                                ndl,
                                falloff,
                            },
                        )
                    } else {
                        State::Done(shade(tri, m, 0., falloff, sun))
                    }
                }
                (
                    Then::Sun {
                        tri,
                        m,
                        ndl,
                        falloff,
                    },
                    hit,
                ) => State::Done(shade(
                    tri,
                    m,
                    if hit.is_none() { ndl } else { 0. },
                    falloff,
                    sun,
                )),
            };
        }
    }
    let obs = states.map(|s| match s {
        State::Done(o) => o,
        State::Trace(..) => panic!("ray chain did not terminate"),
    });
    Eval {
        obs,
        touched,
        sun_rays,
    }
}

fn cpu(s: &Scene, (id, effect): (u64, Effect), sun: V) -> Obs {
    let reach = Reach::default();
    Obs::cpu(match effect {
        Effect::Ray => s.primary(),
        Effect::Shadow => s.shadow(id, sun),
        Effect::Reflection => s.mirror(id, sun, reach.reflection_m.into()),
        Effect::Indirect => s.indirect(id, sun, reach.indirect_m.into()),
        _ => unreachable!(),
    })
}

struct World {
    reg: Registry,
    authored: BTreeMap<u64, Box3>,
    versions: BTreeMap<(u64, u64), Box3>,
    sun: [f32; 3],
    frame: u64,
    gpu: Gpu,
    /// Variant AS by exact f32 vertex bits, with the stage/phase that built it.
    variants: HashMap<Vec<u32>, (Rays, String)>,
    cached: BTreeMap<(u64, Effect), Obs>,
    last: Option<(Eval, Eval)>,
    tower: Option<Tier>,
    csv: String,
    failures: Vec<String>,
    stages: usize,
    full_builds: usize,
    reuses: usize,
    light_reuses: usize,
    switches: usize,
    expired: usize,
    stale: usize,
    worst_m: f64,
    worst_v: f64,
}

impl World {
    fn new() -> Self {
        let sun = direction(DAY);
        let mut w = World {
            reg: Registry::new(sun, Reach::default()),
            authored: BTreeMap::new(),
            versions: BTreeMap::new(),
            sun,
            frame: 0,
            gpu: Gpu::new(),
            variants: HashMap::new(),
            cached: BTreeMap::new(),
            last: None,
            tower: None,
            csv: String::from("stage,phase,change,snapshot,receiver,effect,dirty,updated,tower_tier,variant_tris,full_tris,variant_as,cached_id,cached_face,cached_prim,cached_m,cached_value,variant_id,variant_face,variant_prim,variant_m,variant_value,full_id,full_face,full_prim,full_m,full_value,cpu_id,cpu_face,cpu_prim,cpu_m,cpu_value,ok\n"),
            failures: vec![],
            stages: 0,
            full_builds: 0,
            reuses: 0,
            light_reuses: 0,
            switches: 0,
            expired: 0,
            stale: 0,
            worst_m: 0.,
            worst_v: 0.,
        };
        for block in blocks() {
            w.apply(Change::Add(block.object()));
            let t = w.reg.request(block.id).unwrap();
            assert_eq!(w.reg.land(t, Ok(block.build())), Landing::Accepted);
        }
        w.check("base", &Impact::default(), false);
        w
    }

    fn apply(&mut self, change: Change) -> Impact {
        let impact = self.reg.apply(change);
        match change {
            Change::Add(o) => {
                let b = blocks().into_iter().find(|b| b.id == o.id).unwrap();
                self.authored.insert(b.id, b);
            }
            Change::Remove(id) => {
                self.authored.remove(&id).unwrap();
            }
            Change::Move { id, bounds } | Change::Deform { id, bounds } => {
                self.authored.get_mut(&id).unwrap().bounds = bounds;
            }
            Change::Tint(id) => self.authored.get_mut(&id).unwrap().tint = 0.36,
            Change::Material { id, .. } => self.authored.get_mut(&id).unwrap().tint = 0.71,
            Change::Sun(sun) => self.sun = sun,
        }
        for (&id, &rev) in &impact.new_revision {
            assert!(self
                .versions
                .insert((id, rev), self.authored[&id])
                .is_none());
        }
        impact
    }

    fn snapshot(&mut self) -> Snapshot {
        self.frame += 1;
        let sun_y = self.sun[1];
        self.reg.publish(self.frame, 1, |key| {
            Some(Evidence {
                key,
                view: View::UpscaledFlight,
                projection: Projection::from_fov(43f32.to_radians(), 1081., 2007., 2.),
                receivers: Receivers {
                    in_frustum_m: Some(1.),
                    out_frustum_m: Some(1.),
                },
                footprint_px: 2853.,
                sun_y,
                projection_gain: Some(1.),
                uncovered: 1.,
                transmittance: 1.,
                contrast: 1.,
                protected: false,
                hidden_proof: None,
                attribute_error_m: Some(0.),
            })
        })
    }

    /// Raster scene (CPU, Visual tier) and the RT soup from one snapshot.
    fn from_snapshot(&self, snap: &Snapshot) -> (Scene, Soup) {
        let (mut raster, mut soup) = (Scene::default(), Soup::default());
        for it in &snap.items {
            let b = self.versions[&(it.object, it.revision)];
            assert_eq!(it.tier(Effect::Shadow), it.tier(Effect::Ray));
            assert_eq!(it.tier(Effect::Reflection), it.tier(Effect::Ray));
            let pick = |e| match it.tier(e) {
                Tier::Full => None,
                Tier::Proxy => Some(it.proxy.as_deref().unwrap()),
                Tier::Hidden => panic!("no occlusion proof in fixture"),
            };
            raster.append(b, pick(Effect::Visual));
            soup.append(b, pick(Effect::Ray));
        }
        (raster, soup)
    }

    /// Build the variant AS, or reuse one with a bit-identical vertex stream.
    fn variant(&mut self, soup: &Soup, stage: &str, phase: u32, light: bool) -> (Vec<u32>, String) {
        let bits = soup.bits();
        if let Some(from) = self.variants.get(&bits).map(|v| v.1.clone()) {
            self.reuses += 1;
            if light && !from.starts_with(&format!("{stage}/")) {
                self.light_reuses += 1;
            }
            return (bits, format!("reuse:{from}"));
        }
        let rays = self.gpu.build(soup);
        self.variants
            .insert(bits.clone(), (rays, format!("{stage}/{phase}")));
        (bits, "build".into())
    }

    fn check(&mut self, name: &str, impact: &Impact, light: bool) -> Snapshot {
        self.stages += 1;
        let sun = unit(self.sun.map(f64::from));
        let mut full_cpu = Scene::default();
        let mut full_soup = Soup::default();
        for b in self.authored.values() {
            full_cpu.append(*b, None);
            full_soup.append(*b, None);
        }
        // Independent full recomputation: never cached across stages.
        let full_as = self.gpu.build(&full_soup);
        self.full_builds += 1;
        let mut last = None;
        for phase in 1..=9u32 {
            let snap = self.snapshot();
            assert_eq!(snap.change, self.reg.change_id());
            assert_eq!(snap.sun, self.sun);
            assert!(snap.sun_revision <= snap.change);
            let variant_sun = unit(snap.sun.map(f64::from));
            assert_eq!(
                snap.items.iter().map(|it| it.object).collect::<Vec<_>>(),
                self.authored.keys().copied().collect::<Vec<_>>()
            );
            let tier = snap
                .items
                .iter()
                .find(|it| it.object == TOWER)
                .map(|it| it.tier(Effect::Ray));
            let (raster, soup) = self.from_snapshot(&snap);
            if self.tower == Some(Tier::Full) && tier == Some(Tier::Proxy) {
                self.switches += 1;
                assert!(
                    soup.count(TOWER) < full_soup.count(TOWER),
                    "proxy switch kept full mesh"
                );
            }
            self.tower = tier;
            let (bits, origin) = self.variant(&soup, name, phase, light);
            let dynamic = evaluate(&mut self.gpu, &self.variants[&bits].0, &soup, variant_sun);
            let full = evaluate(&mut self.gpu, &full_as, &full_soup, sun);
            if sun[1] <= 0. {
                assert_eq!(
                    (dynamic.sun_rays, full.sun_rays),
                    (0, 0),
                    "{name}: ray toward a set sun"
                );
            }
            if !self.authored.contains_key(&TOWER) {
                assert!(
                    !dynamic.touched.contains(&TOWER),
                    "{name}: removed tower still hit"
                );
            }
            // Same snapshot: raster pixel and hardware primary agree.
            let pixel = Obs::cpu(raster.raster());
            if !pixel.agrees(dynamic.obs[0]) {
                self.failures.push(format!("{name}/{phase}/raster-vs-rt"));
            }
            let log = matches!(phase, 1 | 8 | 9);
            if log {
                println!(
                    "AS {name} phase={phase} snapshot={} variant={origin} variant_tris={} full_tris={} tower={tier:?}",
                    snap.id,
                    soup.tris.len(),
                    full_soup.tris.len()
                );
            }
            for (k, key @ (id, effect)) in KEYS.into_iter().enumerate() {
                let (d, f, c) = (dynamic.obs[k], full.obs[k], cpu(&full_cpu, key, sun));
                for (a, b) in [(d, f), (f, c)] {
                    if a.id == b.id && a.id != 0 {
                        self.worst_m = self.worst_m.max((a.m - b.m).abs());
                    }
                    self.worst_v = self.worst_v.max((a.value - b.value).abs());
                }
                let dirty = impact
                    .affected
                    .iter()
                    .any(|(i, e, _)| *i == id && *e == effect);
                // Only explicit Registry impacts may refresh an existing entry.
                let update = k > 0 && (!self.cached.contains_key(&key) || (phase == 1 && dirty));
                if update {
                    if self
                        .cached
                        .get(&key)
                        .is_some_and(|o| o.id == TOWER && d.id != TOWER)
                    {
                        self.expired += 1;
                    }
                    self.cached.insert(key, d);
                }
                let cached = if k == 0 { d } else { self.cached[&key] };
                let ok = d.agrees(f) && f.agrees(c) && cached.agrees(f);
                if !ok {
                    self.failures
                        .push(format!("{name}/{phase}/{id}/{effect:?}"));
                }
                if log || !ok {
                    let _ = writeln!(
                        self.csv,
                        "{name},{phase},{},{},{id},{effect:?},{dirty},{update},{tier:?},{},{},{origin},{},{},{},{},{ok}",
                        snap.change,
                        snap.id,
                        soup.tris.len(),
                        full_soup.tris.len(),
                        cached.csv(),
                        d.csv(),
                        f.csv(),
                        c.csv()
                    );
                }
            }
            self.last = Some((dynamic, full));
            last = Some(snap);
        }
        last.unwrap()
    }

    fn change(&mut self, name: &str, c: Change) -> Snapshot {
        let impact = self.apply(c);
        self.check(name, &impact, matches!(c, Change::Sun(_)))
    }

    /// An in-flight frame still traces its own snapshot after a deletion.
    fn replay(&mut self, name: &str, snap: &Snapshot, recorded: &[Obs; 9]) {
        let sun = unit(snap.sun.map(f64::from));
        let (raster, soup) = self.from_snapshot(snap);
        let (bits, origin) = self.variant(&soup, name, 0, false);
        assert!(
            origin.starts_with("reuse:"),
            "old snapshot AS was not retained"
        );
        let e = evaluate(&mut self.gpu, &self.variants[&bits].0, &soup, sun);
        assert_eq!((raster.raster().id, e.obs[0].id), (TOWER, TOWER));
        for (k,(actual,expected)) in e.obs.iter().zip(recorded.iter()).enumerate() {
            assert!(actual.agrees(*expected),"{name}: {:?} relit with a different snapshot",KEYS[k]);
        }
        println!("REPLAY {name} old_sun_rev={} now={:?} snapshot_sun={:?} probes={}", snap.sun_revision, self.sun,snap.sun,recorded.len());
        println!(
            "AS {name} snapshot={} variant={origin} primary={:?}",
            snap.id, e.obs[0]
        );
        let _ = writeln!(
            self.csv,
            "{name},0,{},{},0,Ray,false,false,Some(Proxy),{},-,{origin},{},{},-,-,-,-,-,-,-,-,-,-,true",
            snap.change,
            snap.id,
            soup.tris.len(),
            e.obs[0].csv(),
            e.obs[0].csv()
        );
    }

    fn ticket(&self) -> (Ticket, Proxy) {
        (
            self.reg.request(TOWER).unwrap(),
            self.authored[&TOWER].build(),
        )
    }

    fn land(&mut self, (ticket, p): (Ticket, Proxy), stale: bool) {
        let current = self.reg.revision(TOWER);
        let result = self.reg.land(ticket, Ok(p));
        println!("LAND {ticket:?} {result:?}");
        if stale {
            assert_eq!(result, Landing::Stale { current });
            self.stale += 1;
        } else {
            assert_eq!(result, Landing::Accepted);
        }
    }

    /// Analytic witnesses on both hardware results of the last frame, so a
    /// probe cannot pass merely by missing in both structures.
    fn expect(&self, main: u64, distance: f64, ids: [u64; 5]) {
        let (d, f) = self.last.as_ref().unwrap();
        for e in [d, f] {
            assert_eq!(e.obs[0].id, main);
            assert!(
                (e.obs[0].m - distance).abs() < 1e-3,
                "primary {:?}",
                e.obs[0]
            );
            for (k, want) in ids.into_iter().enumerate() {
                assert_eq!(e.obs[k + 1].id, want, "probe {:?}", KEYS[k + 1]);
            }
        }
    }
}

fn height(y: f32) -> Change {
    let mut bounds = blocks()[0].bounds;
    bounds.max[1] = y;
    Change::Deform { id: TOWER, bounds }
}

#[test]
#[ignore = "requires Metal hardware ray tracing (Apple9+)"]
fn proxy_metal() {
    objc::rc::autoreleasepool(|| {
        let mut w = World::new();
        println!("DEVICE {}", w.gpu.device.name());
        w.expect(TOWER, 25., [TOWER, 0, TOWER, TOWER, TOWER]);
        let held = w.check("stable", &Impact::default(), false);
        assert!(held
            .items
            .iter()
            .all(|it| it.tier(Effect::Ray) == Tier::Proxy));

        let recorded = w.last.as_ref().unwrap().0.obs;
        w.change("pending-before-delete", height(101.));
        let delayed = w.ticket();
        let removed = w.change("delete", Change::Remove(TOWER));
        assert!(removed.items.iter().all(|it| it.object != TOWER));
        w.expect(BACK, 70., [0, 0, BACK, BACK, 0]);
        w.replay("held-before-delete", &held, &recorded);
        w.land(delayed.clone(), true);
        w.change("undo", Change::Add(blocks()[0].object()));
        w.expect(TOWER, 25., [TOWER, 0, TOWER, TOWER, TOWER]);
        let fresh = w.ticket();
        w.land(fresh, false);
        w.land(delayed, true);
        w.check("undo-ready", &Impact::default(), false);

        w.change("repaint", Change::Tint(TOWER));
        assert!(w.reg.request(TOWER).is_none());
        // Replacing a material may change coverage. Force invalidation
        // even on this opaque fixture, whose replacement changes tint only.
        let prior = w.last.as_ref().unwrap().0.obs;
        let changed = w.apply(Change::Material { id: TOWER, reflective: false });
        assert_eq!(changed.invalidated, vec![TOWER]);
        for key in [KEYS[1], KEYS[3], KEYS[4], KEYS[5]] {
            assert!(changed.affected.iter().any(|&(id, eff, _)| (id, eff) == key),
                    "missing material dependency {key:?}");
        }
        let full = w.check("material-invalidated", &changed, false);
        let tower = full.items.iter().find(|it| it.object == TOWER).unwrap();
        assert!(tower.proxy.is_none());
        assert_eq!(tower.tier(Effect::Ray), Tier::Full);
        let now = w.last.as_ref().unwrap().0.obs;
        for i in [3, 4] {
            assert_eq!(now[i].id, TOWER);
            assert!((now[i].value - prior[i].value).abs() > 1e-4,
                    "probe {i} did not see the new material");
        }
        // A second material edit must retire the first pending build.
        let old_material = w.ticket();
        let second = w.apply(Change::Material { id: TOWER, reflective: false });
        w.land(old_material, true);
        w.check("material-edited-again", &second, false);
        let replacement = w.ticket();
        w.land(replacement, false);
        let ready = w.check("material-ready", &Impact::default(), false);
        assert_eq!(ready.items.iter().find(|it| it.object == TOWER).unwrap().tier(Effect::Ray),
                   Tier::Proxy);
        w.replay("held-after-material", &held, &recorded);
        let low = w.change("rotate-low", Change::Sun(direction(DUSK)));
        assert_ne!(held.sun_revision, low.sun_revision);
        assert_ne!(held.sun, low.sun);
        w.replay("held-after-rotation", &held, &recorded);
        w.expect(TOWER, 25., [0, TOWER, TOWER, TOWER, TOWER]);
        let long = w.last.as_ref().unwrap().0.obs[2];
        assert!((long.m - 550.729268).abs() < 1e-2, "long shadow {long:?}");
        let home = blocks()[0].bounds;
        let mut moved = home;
        moved.min[0] += 64.;
        moved.max[0] += 64.;
        w.change(
            "clear-long-shadow",
            Change::Move {
                id: TOWER,
                bounds: moved,
            },
        );
        w.expect(BACK, 70., [0, 0, BACK, BACK, TOWER]);
        w.change(
            "return-long-shadow",
            Change::Move {
                id: TOWER,
                bounds: home,
            },
        );
        w.change("no-direct", Change::Sun(direction(TWILIGHT)));
        assert_eq!(w.cached[&(DISTANT, Effect::Shadow)].value, -1.);
        w.change(
            "move-no-direct",
            Change::Move {
                id: TOWER,
                bounds: moved,
            },
        );
        w.expect(BACK, 70., [0, 0, BACK, BACK, TOWER]);
        w.replay("held-after-twilight", &held, &recorded);
        w.change("restore-sun", Change::Sun(direction(DAY)));
        w.change(
            "move-home",
            Change::Move {
                id: TOWER,
                bounds: home,
            },
        );
        w.expect(TOWER, 25., [TOWER, 0, TOWER, TOWER, TOWER]);

        println!(
            "SUMMARY stages={} snapshots={} full_as={} variant_as={} variant_reuse={} light_reuse={} as_builds={} passes={} rays={} proxy_switches={} expired_hits={} stale_rejected={} worst_m={:.3e} worst_value={:.3e} failures={:?}",
            w.stages, w.frame, w.full_builds, w.variants.len(), w.reuses, w.light_reuses,
            w.gpu.builds, w.gpu.passes, w.gpu.rays, w.switches, w.expired, w.stale,
            w.worst_m, w.worst_v, w.failures
        );
        if let Some(path) = std::env::var_os("SKYARC_PROXY_METAL_OUT") {
            std::fs::write(&path, &w.csv).expect("write SKYARC_PROXY_METAL_OUT");
            println!("CSV {}", std::path::Path::new(&path).display());
        }
        assert!(
            w.failures.is_empty(),
            "hardware mismatches: {:?}",
            w.failures
        );
        assert!(w.switches >= 2, "tower never switched to its proxy");
        assert!(w.expired >= 1, "no cached tower hit was retired");
        assert!(
            w.light_reuses >= 1,
            "light-only change rebuilt identical geometry"
        );
        assert_eq!(w.stale, 3);
        coverage_case(&mut w);
    });
}

// A binary coverage edit removes the front panel of one tower. Check a
// probe through that panel and one through a side that remains opaque.
// This models geometry cutouts, not alpha-tested or translucent textures.
fn coverage_case(w: &mut World) {
    let mut reg = Registry::new(direction(DAY), Reach::default());
    let tower = blocks()[0];
    let id = tower.id;
    reg.apply(Change::Add(tower.object()));
    let mut solid = Soup::default();
    solid.append(tower, None);
    let probes = [
        Probe { origin: EYE, direction: [0., 0., -1.], limit: 100. },
        Probe { origin: [25., 41.5, -2.5], direction: [-1., 0., 0.], limit: 100. },
    ];
    let (original, _) = w.variant(&solid, "coverage-solid", 1, false);
    let delayed = reg.request(id).unwrap();
    let edit = reg.apply(Change::Material { id, reflective: true });
    assert_eq!(edit.invalidated, vec![id]);
    assert_eq!(reg.land(delayed, Ok(tower.build())), Landing::Stale { current: reg.revision(id) });
    let mut open = Soup::default();
    for (i, tri) in solid.tris.iter().enumerate() {
        if tri.face != 6 {
            open.tris.push(*tri);
            open.points.extend_from_slice(&solid.points[3*i..3*i+3]);
        }
    }
    assert_eq!(open.tris.len(), 20);
    let (cutout, source) = w.variant(&open, "coverage-open", 1, false);
    assert_eq!(source, "build");
    assert_ne!(original, cutout);
    let mut complete = Soup::default();
    complete.append(tower, None);
    // The original mesh orders faces by axis then sign. The final four
    // triangles are the +Z face. Rebuild independently of the hit table.
    complete.points.truncate(60);
    complete.tris.truncate(20);
    let oracle = w.gpu.build(&complete);
    let actual = w.gpu.trace(&w.variants[&cutout].0, &probes);
    assert_eq!(actual, w.gpu.trace(&oracle, &probes));
    let old = w.gpu.trace(&w.variants[&original].0, &probes);
    // The hardware returns an f32 distance. Require the exact face,
    // independent rebuilt result above, and the oracle distance tolerance.
    for (geometry, hit, face, expected) in [
        (&solid, old[0], 6, 25.),
        (&open, actual[0], 5, 35.),
        (&solid, old[1], 2, 20.),
        (&open, actual[1], 2, 20.),
    ] {
        let (index, distance) = hit.expect("probe missed a panel");
        assert_eq!(geometry.tris[index].face, face);
        assert!((distance - expected).abs() <= 0.001 + 1e-5 * expected);
    }
    reg.apply(Change::Material { id, reflective: false });
    let (restored, source) = w.variant(&solid, "coverage-restored", 1, false);
    assert_eq!(restored, original);
    assert!(source.starts_with("reuse:"));
    assert_eq!(w.gpu.trace(&w.variants[&restored].0, &probes), old);
    println!("COVERAGE hardware 24->20 triangles, 25->35->25 m, control=20 m, stale=1");

    // An unknown sun may not authorize a smaller AS. Read the hardware hit
    // from the selected mesh without ever tracing in an invalid direction.
    let ticket = reg.request(id).unwrap();
    assert_eq!(reg.land(ticket, Ok(tower.build())), Landing::Accepted);
    let mut frame = 0;
    for sun in [[0., 0., 0.], [10., 0.5, 0.], [20., -0.5, 0.]] {
        reg.apply(Change::Sun(sun));
        for _ in 0..9 {
            frame += 1;
            let snap = reg.publish(frame, 1, |key| {
                assert!(!key.effect.traced());
                None
            });
            let it = &snap.items[0];
            assert_eq!(it.tier(Effect::Ray), Tier::Full);
            assert!(it.proxy.is_none());
            let mut selected = Soup::default();
            selected.append(tower, it.proxy.as_deref());
            let (key, _) = w.variant(&selected, "invalid-direction", frame as u32, true);
            assert_eq!(key, original);
            assert_eq!(w.gpu.trace(&w.variants[&key].0, &probes), old);
        }
    }
    println!("DIRECTION 27 invalid frames, 54 hardware hits, full AS");
}

