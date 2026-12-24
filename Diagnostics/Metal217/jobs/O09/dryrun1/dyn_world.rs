//! DYN (Metal217) · world revisions through `Scene::build_world`.
//!
//! A revision is a complete rebuild from the same generator, so the main
//! view, the planar mirror, district depth, the BLAS, the sun corridor
//! bounds and the reflection shells share one snapshot. The previous
//! complete Scene stays installed until the new one is ready. Failed and
//! superseded rebuilds never install. Placement uses the Nora chase camera
//! only to put objects where the benchmark looks; it is never a culling or
//! visibility rule. `Scene::build` (no revision) is the unchanged 217 path.
use super::{
    super::{render::Gate, route::nora},
    Scene,
};
use crate::world::revision::{Op, Revision, Target};
use glam::Vec3;
use std::{
    sync::mpsc,
    time::{Duration, Instant},
};

pub(in crate::apple) const DOME_T: f32 = 9.1;
#[cfg_attr(not(test), allow(dead_code))]
pub(in crate::apple) const LAKE_T: f32 = 14.8;
pub(in crate::apple) const EAST_T: f32 = 16.8;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(in crate::apple) enum Case {
    Baseline,
    Towers,
    TowersMoved,
    Remove,
    Move,
    Invalid,
}
impl Case {
    pub(in crate::apple) fn parse(s: &str) -> Option<Self> {
        Some(match s {
            "baseline" => Self::Baseline,
            "towers" => Self::Towers,
            "towers-moved" => Self::TowersMoved,
            "remove" => Self::Remove,
            "move" => Self::Move,
            "invalid" => Self::Invalid,
            _ => return None,
        })
    }
    pub(in crate::apple) fn name(self) -> &'static str {
        match self {
            Self::Baseline => "baseline",
            Self::Towers => "towers",
            Self::TowersMoved => "towers-moved",
            Self::Remove => "remove",
            Self::Move => "move",
            Self::Invalid => "invalid",
        }
    }
}

/// Ground point under the Nora chase camera's centre ray at `t`, with the
/// camera's horizontal forward and right axes.
pub(in crate::apple) fn aim(t: f32) -> (Vec3, Vec3, Vec3) {
    let pose = nora::at(t);
    let (eye, _) = nora::camera(pose, 1536. / 1081.);
    let origin = pose.p + eye;
    let dir = (-eye).normalize();
    let flat = Vec3::new(dir.x, 0., dir.z).normalize();
    let right = Vec3::new(-flat.z, 0., flat.x);
    let floor = |p: Vec3| sky_world::floor(p.x as f64, p.z as f64) as f32;
    let hit = (1..=800)
        .map(|i| origin + dir * (i as f32 * 5.))
        .find(|&p| p.y <= floor(p))
        .unwrap_or(origin + flat * 1200.);
    (Vec3::new(hit.x, 0., hit.z), flat, right)
}

fn target(var: &str, near: Vec3) -> Target {
    let manual = std::env::var(var).ok().and_then(|s| {
        let (x, z) = s.split_once(',')?;
        Some(Vec3::new(x.trim().parse().ok()?, 0., z.trim().parse().ok()?))
    });
    match manual {
        Some(p) => Target::Nearest { near: p },
        None => Target::Tallest { near, radius: 450., min_height: 24. },
    }
}

/// The fixed DYN revisions. Same `case` always resolves to the same edit.
pub(in crate::apple) fn revision(case: Case, id: u64) -> Revision {
    let (dome, dome_f, dome_r) = aim(DOME_T);
    let (east, east_f, east_r) = aim(EAST_T);
    let shift = if case == Case::TowersMoved { 140. } else { 0. };
    let ops = match case {
        Case::Baseline => vec![],
        Case::Towers | Case::TowersMoved => vec![
            Op::Tower {
                label: "DYN-T1 dome",
                near: dome - dome_r * 140. + dome_f * shift,
                along: dome_f,
                size: Vec3::new(36., 150., 36.),
            },
            Op::Tower {
                label: "DYN-T2 east",
                near: east - east_r * 160. + east_f * shift,
                along: east_f,
                size: Vec3::new(34., 115., 34.),
            },
        ],
        Case::Remove => vec![Op::Remove {
            label: "DYN-R1 dome",
            target: target("SKYARC_DYN_PICK_DOME", dome),
        }],
        Case::Move => vec![Op::Move {
            label: "DYN-M1 east",
            target: target("SKYARC_DYN_PICK_EAST", east),
            along: east_r,
        }],
        // Deliberately unresolvable: exercises keep-the-previous-scene.
        Case::Invalid => vec![Op::Remove {
            label: "DYN-X1 invalid",
            target: Target::Tallest { near: dome, radius: 1., min_height: 1.0e4 },
        }],
    };
    Revision { id, ops }
}

/// Only the newest request may install, and only once.
#[derive(Default)]
pub(in crate::apple) struct Arbiter {
    latest: u64,
    installed: u64,
}
impl Arbiter {
    pub(in crate::apple) fn request(&mut self) -> u64 {
        self.latest += 1;
        self.latest
    }
    pub(in crate::apple) fn accept(&mut self, id: u64) -> bool {
        let ok = id == self.latest && id > self.installed;
        if ok {
            self.installed = id;
        }
        ok
    }
}

type Built = (u64, Case, Result<Scene, String>);

/// Opt-in live switch for the running app (visual check only, not timing).
/// SKYARC_DYN_LIVE=towers,baseline,remove,move cycles the listed revisions
/// every SKYARC_DYN_EVERY seconds (default 10). Unset: never constructed.
pub(in crate::apple) struct Live {
    cycle: Vec<Case>,
    next: usize,
    every: Duration,
    due: Option<Instant>,
    arbiter: Arbiter,
    busy: bool,
    tx: mpsc::Sender<Built>,
    rx: mpsc::Receiver<Built>,
}
impl Live {
    pub(in crate::apple) fn from_env() -> Option<Self> {
        let spec = std::env::var("SKYARC_DYN_LIVE").ok()?;
        let cycle: Vec<Case> = spec.split(',').filter_map(|s| Case::parse(s.trim())).collect();
        if cycle.is_empty() {
            eprintln!("DYN live: no valid revision in {spec:?}, off");
            return None;
        }
        let every = std::env::var("SKYARC_DYN_EVERY")
            .ok()
            .and_then(|s| s.parse::<f32>().ok())
            .filter(|s| s.is_finite() && *s >= 1.)
            .unwrap_or(10.);
        let (tx, rx) = mpsc::channel();
        eprintln!("DYN live: {cycle:?} every {every}s");
        Some(Self {
            cycle,
            next: 0,
            every: Duration::from_secs_f32(every),
            due: None,
            arbiter: Arbiter::default(),
            busy: false,
            tx,
            rx,
        })
    }
    /// Returns a finished scene to install at the caller's frame boundary.
    pub(in crate::apple) fn poll(
        &mut self,
        d: &metal::DeviceRef,
        gate: &Gate,
        ready: bool,
    ) -> Option<(u64, Scene)> {
        let mut install = None;
        while let Ok((id, case, result)) = self.rx.try_recv() {
            self.busy = false;
            self.due = Some(Instant::now() + self.every);
            match result {
                Ok(scene) if self.arbiter.accept(id) => {
                    eprintln!("DYN live: revision {id} {} ready", case.name());
                    install = Some((id, scene));
                }
                Ok(_) => eprintln!("DYN live: revision {id} {} superseded, dropped", case.name()),
                Err(e) => eprintln!(
                    "DYN live: revision {id} {} failed, keeping current scene: {e}",
                    case.name()
                ),
            }
        }
        if install.is_none() && ready && !self.busy && self.due.map_or(true, |t| Instant::now() >= t)
        {
            let case = self.cycle[self.next % self.cycle.len()];
            self.next += 1;
            let id = self.arbiter.request();
            let rev = revision(case, id);
            let (worker, gate, tx) = (d.to_owned(), gate.clone(), self.tx.clone());
            self.busy = true;
            let spawned = std::thread::Builder::new()
                .name("SkyArc DYN rebuild".into())
                .spawn(move || {
                    objc::rc::autoreleasepool(|| {
                        let started = Instant::now();
                        let queue = worker.new_command_queue();
                        let result = Scene::build_world(&worker, &queue, gate, Some(&rev));
                        eprintln!("DYN live: revision {id} built in {:?}", started.elapsed());
                        let _ = tx.send((id, case, result));
                    })
                });
            if let Err(e) = spawned {
                self.busy = false;
                eprintln!("DYN live: cannot start rebuild: {e}");
            }
        }
        install
    }
}

#[cfg(test)]
#[test]
fn superseded_revisions_never_install() {
    let mut a = Arbiter::default();
    let first = a.request();
    let second = a.request();
    assert!(!a.accept(first));
    assert!(a.accept(second));
    assert!(!a.accept(second));
    assert!(!a.accept(first));
    assert_eq!(Case::parse("towers-moved").map(Case::name), Some("towers-moved"));
    assert!(Case::parse("Towers").is_none());
}

/// Offscreen full-rebuild check. Main thread only (GPU, serial).
#[cfg(all(test, target_os = "macos"))]
mod rebuild {
    use super::{
        super::{
            super::{render::View, route::nora},
            Scene, Targets,
        },
        revision, Case, DOME_T, EAST_T, LAKE_T,
    };
    use crate::session::Session;
    use crate::world::revision::{Ledger, Revision, HEADER};
    use metal::*;
    use objc::{class, msg_send, runtime::Object, sel, sel_impl};
    use std::{
        cell::{Cell, RefCell},
        env, fs,
        io::Write,
        path::PathBuf,
        time::Instant,
    };

    /// Name, Nora time, period (0 day, 1 clear dusk), camera flipped.
    const SHOTS: [(&str, f32, u8, bool); 12] = [
        ("dome-dusk", DOME_T, 1, false),
        ("dome-day", DOME_T, 0, false),
        ("dome-dusk-relit", DOME_T, 1, false),
        ("dome-flip", DOME_T, 1, true),
        ("dome-dusk-unflip", DOME_T, 1, false),
        ("lake-dusk", LAKE_T, 1, false),
        ("lake-day", LAKE_T, 0, false),
        ("east-dusk", EAST_T, 1, false),
        ("east-day", EAST_T, 0, false),
        ("east-flip", EAST_T, 1, true),
        ("east-dusk-unflip", EAST_T, 1, false),
        // Rendered after invalidate_shadows(): cache-free reference.
        ("dome-dusk-fresh", DOME_T, 1, false),
    ];
    const FRESH: usize = 11;
    /// Pairs inside one scene that must be pixel-identical: light switch
    /// round trip, camera flip round trip, cached versus fresh shadows.
    const SAME: [(usize, usize); 4] = [(0, 2), (0, 4), (7, 10), (0, FRESH)];

    struct Frame {
        color: Vec<u8>,
        mirror: Option<Vec<u8>>,
        district: Option<Vec<u8>>,
        // O09: None unless SKYARC_DYN_EVIDENCE / ARMS / DEEP.
        ev: Option<Ev>,
        deep: Option<Vec<(&'static str, Vec<u8>)>>,
    }
    /// O09: non-intrusive per-draw evidence, read after the draw completed.
    struct Ev {
        draw: u64,
        ctx: String,
        reread: bool,
        image: u64,
        cloud: u64,
        depth: u64,
        shadow: u64,
        foliage: u64,
        district: u64,
        landing: u64,
        uni: Vec<u64>,
        view: u64,
        stream: u64,
        cell: u64,
        leaves: u64,
        lib: &'static str,
        res: u64,
        rt: u64,
        thermal: isize,
    }
    fn pt(x: &TextureRef) -> usize {
        x as *const TextureRef as usize
    }
    fn pb(x: &BufferRef) -> usize {
        x as *const BufferRef as usize
    }
    fn hash_words(v: &[u64]) -> u64 {
        hash(&v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())
    }
    fn hash_ptrs(v: &[usize]) -> u64 {
        hash_words(&v.iter().map(|&x| x as u64).collect::<Vec<u64>>())
    }
    /// O09: same blit as `read`, any bytes per pixel (depth 4, RGBA16F 8).
    fn read_px(d: &DeviceRef, q: &CommandQueueRef, t: &TextureRef, bpp: u64) -> Vec<u8> {
        let (w, h) = (t.width(), t.height());
        let n = w * h * bpp;
        let buf = d.new_buffer(n, MTLResourceOptions::StorageModeShared);
        objc::rc::autoreleasepool(|| {
            let cmd = q.new_command_buffer();
            let blit = cmd.new_blit_command_encoder();
            blit.copy_from_texture_to_buffer(
                t,
                0,
                0,
                MTLOrigin { x: 0, y: 0, z: 0 },
                MTLSize { width: w, height: h, depth: 1 },
                &buf,
                0,
                w * bpp,
                n,
                MTLBlitOption::None,
            );
            blit.end_encoding();
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
        });
        contents(&buf).to_vec()
    }
    fn thermal09() -> isize {
        // SAFETY: NSProcessInfo is always available; read-only property.
        unsafe {
            let info: *mut Object = msg_send![class!(NSProcessInfo), processInfo];
            msg_send![info, thermalState]
        }
    }
    fn arms09() -> Vec<&'static str> {
        env::var("SKYARC_DYN_ARMS").map_or(vec![], |s| {
            s.split(',')
                .map(|x| match x.trim() {
                    "solo" => "solo",
                    "same" => "same",
                    "towers" => "towers",
                    other => panic!("SKYARC_DYN_ARMS: unknown arm {other:?} (solo, same, towers)"),
                })
                .collect()
        })
    }
    struct Done {
        frames: Vec<Frame>,
        stamp: u64,
        pages: u64,
        rt: u64,
        ledger: Option<Ledger>,
    }
    struct H(u64);
    impl H {
        fn eat(&mut self, bytes: &[u8]) {
            let mut h = self.0;
            let mut words = bytes.chunks_exact(8);
            for w in &mut words {
                h = (h ^ u64::from_le_bytes(w.try_into().unwrap()))
                    .wrapping_mul(0x9E37_79B9_7F4A_7C15)
                    .rotate_left(27);
            }
            for &b in words.remainder() {
                h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01B3);
            }
            self.0 = h ^ bytes.len() as u64;
        }
    }
    fn hash(bytes: &[u8]) -> u64 {
        let mut h = H(0xcbf2_9ce4_8422_2325);
        h.eat(bytes);
        h.0
    }
    fn contents(b: &BufferRef) -> &[u8] {
        // SAFETY: every hashed buffer is a CPU-visible shared allocation and
        // the scene is idle (all command buffers have completed).
        unsafe { std::slice::from_raw_parts(b.contents() as *const u8, b.length() as usize) }
    }
    /// Content identity of one snapshot: raster pages, ranges, beacons, the
    /// reflection grid with sun bounds, and the RT surface table.
    fn stamp(s: &Scene) -> (u64, u64, u64) {
        let mut h = H(0x5DEE_CE66_D1CE_4E5B);
        h.eat(&(s.block_count as u64).to_le_bytes());
        let mut pages = 0u64;
        for g in &s.city {
            h.eat(&[g.len, g.casters.start, g.casters.end, u32::from(g.facade)].map(u32::to_le_bytes).concat());
            for t in &g.scenery {
                h.eat(&[t.far.start, t.far.end, t.reach.to_bits()].map(u32::to_le_bytes).concat());
            }
            h.eat(contents(&g.v));
            h.eat(contents(g.index_buffer()));
            pages += u64::from(g.len / 3);
        }
        if let Some(b) = &s.beacons {
            h.eat(contents(b));
        }
        h.eat(contents(s.inputs.blocks_buffer()));
        let mut rt = 0;
        if let Some((_, trace)) = &s.rt {
            h.eat(contents(trace.surface_buffer()));
            rt = trace.triangles() as u64;
            h.eat(&rt.to_le_bytes());
        }
        (h.0, pages, rt)
    }
    fn read(d: &DeviceRef, q: &CommandQueueRef, t: &TextureRef) -> Vec<u8> {
        let (w, h) = (t.width(), t.height());
        let n = w * h * 4;
        let buf = d.new_buffer(n, MTLResourceOptions::StorageModeShared);
        objc::rc::autoreleasepool(|| {
            let cmd = q.new_command_buffer();
            let blit = cmd.new_blit_command_encoder();
            blit.copy_from_texture_to_buffer(
                t,
                0,
                0,
                MTLOrigin { x: 0, y: 0, z: 0 },
                MTLSize { width: w, height: h, depth: 1 },
                &buf,
                0,
                w * 4,
                n,
                MTLBlitOption::None,
            );
            blit.end_encoding();
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
        });
        contents(&buf).to_vec()
    }
    fn diff(a: &[u8], b: &[u8], w: usize) -> (usize, String) {
        let (mut n, mut bb) = (0, [usize::MAX, usize::MAX, 0, 0]);
        for (i, (x, y)) in a.chunks_exact(4).zip(b.chunks_exact(4)).enumerate() {
            if x != y {
                n += 1;
                let (px, py) = (i % w, i / w);
                bb = [bb[0].min(px), bb[1].min(py), bb[2].max(px), bb[3].max(py)];
            }
        }
        if a.len() != b.len() {
            return (usize::MAX, "size".into());
        }
        let bbox = if n == 0 { "-".into() } else { format!("{};{};{};{}", bb[0], bb[1], bb[2], bb[3]) };
        (n, bbox)
    }

    struct Run {
        d: Device,
        q: CommandQueue,
        t: Targets,
        rays: bool,
        save: bool,
        out: PathBuf,
        frames: fs::File,
        pairs: fs::File,
        scenes: fs::File,
        ledger: fs::File,
        failures: Vec<String>,
        // O09 (all inert unless an O09 variable is set).
        ev_on: bool,
        deep_on: bool,
        ev_out: RefCell<Option<fs::File>>,
        evdiff: Option<fs::File>,
        arms_out: Option<fs::File>,
        draw: Cell<u64>,
        ctx: RefCell<String>,
    }
    impl Run {
        fn one(&self, s: &mut Scene, i: usize) -> Frame {
            let (_, time, period, flip) = SHOTS[i];
            if i == FRESH {
                s.invalidate_shadows();
            }
            let mut session = Session::new(10, true);
            session.set_weather(0);
            session.visibility = 0;
            let mut pose = nora::fly(&mut session, time);
            if flip {
                pose.yaw += 180.;
            }
            let (eye, vp) = nora::camera(pose, self.t.size[0] as f32 / self.t.size[1] as f32);
            let v = View {
                eye,
                vp,
                pose: session.sample(),
                camera: 0,
                period,
                quality: if self.t.size[0]==2853 {2} else {1},
                preview: false,
                map: false,
                rays: self.rays,
            };
            s.settle_only(&self.d, &v);
            if self.ev_on {
                let _ = super::super::sent09(true);
            }
            let started = Instant::now();
            objc::rc::autoreleasepool(|| {
                let cmd = self.q.new_command_buffer();
                s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
                assert!(!s.streaming());
                cmd.commit();
                cmd.wait_until_completed();
                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            });
            let ms = started.elapsed().as_secs_f64() * 1e3;
            let sent = if self.ev_on { super::super::sent09(false) } else { None };
            let direct = period <= 1;
            let mut frame = Frame {
                color: read(&self.d, &self.q, &self.t.color),
                mirror: s.planar_encoded.then(|| read(&self.d, &self.q, &self.t.mirror)),
                district: (!self.rays && direct).then(|| read(&self.d, &self.q, &s.district)),
                ev: None,
                deep: None,
            };
            if self.ev_on {
                self.evidence(s, &v, i, flip, ms, sent.unwrap_or_default(), &mut frame);
            }
            frame
        }
        /// O09: everything here reads state after the draw completed; it never
        /// encodes into the measured command buffer or changes Scene state.
        #[allow(clippy::too_many_arguments)]
        fn evidence(&self, s: &Scene, v: &View, i: usize, flip: bool, ms: f64, uni: Vec<u64>, f: &mut Frame) {
            let n = self.draw.get();
            self.draw.set(n + 1);
            let ctx = self.ctx.borrow().clone();
            let (d, q, t) = (&self.d, &self.q, &self.t);
            // Same completed texture, second readback: separates readback or
            // synchronisation faults from rendering differences.
            let color2 = read(d, q, &t.color);
            let color_ok = color2 == f.color;
            if !color_ok {
                fs::write(self.out.join(format!("reread-{n:05}-color-1.bgra")), &f.color).unwrap();
                fs::write(self.out.join(format!("reread-{n:05}-color-2.bgra")), &color2).unwrap();
            }
            let mirror_ok = match &f.mirror {
                Some(m) => {
                    let m2 = read(d, q, &t.mirror);
                    let ok = m2 == *m;
                    if !ok {
                        fs::write(self.out.join(format!("reread-{n:05}-mirror-1.bgra")), m).unwrap();
                        fs::write(self.out.join(format!("reread-{n:05}-mirror-2.bgra")), &m2).unwrap();
                    }
                    ok
                }
                None => true,
            };
            let image = read_px(d, q, &t.image, 4);
            let cloud = read_px(d, q, &t.cloud, 8);
            let shadow = read_px(d, q, &s.shadow, 4);
            let foliage = read_px(d, q, &s.foliage, 4);
            let district = read_px(d, q, &s.district, 4);
            let landing = s.landing_depth.as_deref().map(|x| read_px(d, q, x, 4));
            let depth = super::super::keep_depth09().then(|| read_px(d, q, &t.depth, 4));
            let opt = |x: &Option<Vec<u8>>| x.as_deref().map_or(0, hash);
            // Streaming set: tile id, geometry identity, length, tree flag.
            let mut keys: Vec<[u64; 4]> = s
                .stream
                .active
                .iter()
                .map(|(id, g)| [*id as u64, pb(&g.v) as u64, u64::from(g.len), u64::from(g.has_trees())])
                .collect();
            keys.sort_unstable();
            let stream = hash_words(&keys.concat());
            let cell = hash(format!("{:?}", s.cell).as_bytes());
            let leaves = s.leaves.as_ref().map_or(0, |k| {
                let mut h = H(0x09);
                h.eat(&k.center.map(f32::to_bits).map(u32::to_le_bytes).concat());
                h.eat(&[u8::from(k.specialized), u8::from(k.clear)]);
                h.eat(format!("{:?}", k.time).as_bytes());
                h.eat(&k.tiles.map(u64::to_le_bytes).concat());
                h.0
            });
            // Derived from the shadow key the draw itself wrote (direct sun).
            let hw = self.rays && s.rt.is_some();
            let lib = s.leaves.as_ref().map_or("-", |k| {
                if k.clear {
                    "clear_dusk"
                } else if k.specialized {
                    "daylight"
                } else if hw {
                    "hardware"
                } else {
                    "raster"
                }
            });
            let mut res = vec![
                pt(&t.color), pt(&t.image), pt(&t.mirror), pt(&t.depth), pt(&t.cloud),
                pt(&s.shadow), pt(&s.foliage), pt(&s.district),
                pb(s.inputs.blocks_buffer()), pb(&s.land.v),
            ];
            res.extend(s.landing_depth.as_deref().map(pt));
            res.extend(s.city.iter().map(|g| pb(&g.v)));
            res.extend(s.beacons.as_deref().map(pb));
            let rt_ids = s.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default();
            let mut vh = H(0x0909);
            vh.eat(&v.vp.to_cols_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.eye.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.pose.p.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&v.pose.q.to_array().map(f32::to_bits).map(u32::to_le_bytes).concat());
            vh.eat(&[v.period, u8::from(flip), u8::from(v.rays)]);
            let ev = Ev {
                draw: n,
                ctx: ctx.clone(),
                reread: color_ok && mirror_ok,
                image: hash(&image),
                cloud: hash(&cloud),
                depth: opt(&depth),
                shadow: hash(&shadow),
                foliage: hash(&foliage),
                district: hash(&district),
                landing: opt(&landing),
                view: vh.0,
                stream,
                cell,
                leaves,
                lib,
                res: hash_ptrs(&res),
                rt: hash_ptrs(&rt_ids),
                thermal: thermal09(),
                uni,
            };
            if let Some(w) = self.ev_out.borrow_mut().as_mut() {
                writeln!(
                    w,
                    "{n},{ctx},{i},{},{flip},{ms:.3},{:016x},{color_ok},{},{mirror_ok},{:016x},{:016x},{:016x},{:016x},{:016x},{:016x},{:016x},{},{:016x},{},{:016x},{},{:016x},{:016x},{:016x},{lib},{},{},{:016x},{:016x},{},{},{}",
                    SHOTS[i].0,
                    hash(&f.color),
                    f.mirror.as_deref().map_or("-".into(), |m| format!("{:016x}", hash(m))),
                    ev.image, ev.cloud, ev.depth, ev.shadow, ev.foliage, ev.district, ev.landing,
                    ev.uni.len(),
                    hash_words(&ev.uni),
                    ev.uni.iter().map(|x| format!("{:08x}", x >> 32)).collect::<Vec<_>>().join(";"),
                    ev.view,
                    keys.len(),
                    ev.stream, ev.cell, ev.leaves,
                    s.planar_encoded,
                    s.sea_hidden,
                    ev.res, ev.rt,
                    rt_ids.len(),
                    ev.thermal,
                    self.d.current_allocated_size() >> 20,
                )
                .unwrap();
            }
            if self.deep_on {
                let mut kinds = vec![
                    ("image", image), ("cloud", cloud), ("shadow", shadow),
                    ("foliage", foliage), ("district", district),
                ];
                if let Some(x) = landing {
                    kinds.push(("landing", x));
                }
                if let Some(x) = depth {
                    kinds.push(("depth", x));
                }
                // Only the base shots the loop schedule compares against (0 1 3 4 5 6).
                if ctx == "A-base" && matches!(i, 0 | 1 | 3 | 4 | 5 | 6) {
                    for (k, b) in &kinds {
                        fs::write(self.out.join(format!("deep/A-base-{i:02}-{k}.raw")), b).unwrap();
                    }
                } else if !ctx.ends_with("-base") {
                    f.deep = Some(kinds);
                }
            }
            f.ev = Some(ev);
        }
        fn compare(&mut self, check: &str, shot: &str, a: &Frame, b: &Frame, same: bool) -> usize {
            let (n, bbox) = diff(&a.color, &b.color, self.t.size[0] as usize);
            let side = |x: &Option<Vec<u8>>, y: &Option<Vec<u8>>, w: u64| match (x, y) {
                (Some(x), Some(y)) => diff(x, y, w as usize).0.to_string(),
                (None, None) => "-".to_string(),
                _ => "pass-mismatch".to_string(),
            };
            let mirror = side(&a.mirror, &b.mirror, self.t.mirror.width());
            let district = side(&a.district, &b.district, 2048);
            let quiet = |m: &str| m == "-" || m == "0";
            let pass = if same { n == 0 && quiet(&mirror) && quiet(&district) } else { n > 0 };
            writeln!(
                self.pairs,
                "{check},{shot},{},{n},{bbox},{mirror},{district},{pass}",
                if same { "equal" } else { "differ" }
            )
            .unwrap();
            if same && self.ev_on {
                if let (Some(x), Some(y), Some(w)) = (&a.ev, &b.ev, self.evdiff.as_mut()) {
                    let eq = |p: u64, q: u64| if p == q { "=" } else { "x" };
                    let tail = x.uni.ends_with(&y.uni) || y.uni.ends_with(&x.uni);
                    writeln!(
                        w,
                        "{check},{shot},{n},{pass},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
                        x.draw, x.ctx, y.draw, y.ctx,
                        x.reread && y.reread,
                        eq(x.image, y.image), eq(x.cloud, y.cloud), eq(x.depth, y.depth),
                        eq(x.shadow, y.shadow), eq(x.foliage, y.foliage), eq(x.district, y.district),
                        eq(x.landing, y.landing),
                        eq(hash_words(&x.uni), hash_words(&y.uni)), if tail { "=" } else { "x" },
                        eq(x.view, y.view), eq(x.stream, y.stream), eq(x.cell, y.cell), eq(x.leaves, y.leaves),
                        x.lib, y.lib, eq(x.res, y.res), eq(x.rt, y.rt), x.thermal, y.thermal,
                    )
                    .unwrap();
                }
            }
            if same && !pass {
                let tag=format!("mismatch-{:03}", self.failures.len());
                for (suffix,point) in [("A",a),("B",b)] {
                    fs::write(self.out.join(format!("{tag}-{suffix}.bgra")),&point.color).unwrap();
                    if let Some(m)=&point.mirror {
                        fs::write(self.out.join(format!("{tag}-{suffix}-mirror.bgra")),m).unwrap();
                    }
                }
                // O09: raw stage buffers (only with SKYARC_DYN_DEEP). The base side
                // of a loop or arm pair is deep/A-base-<shot index>-<kind>.raw.
                for (suffix, point) in [("A", a), ("B", b)] {
                    for (k, bytes) in point.deep.iter().flatten() {
                        fs::write(self.out.join(format!("{tag}-{suffix}-{k}.raw")), bytes).unwrap();
                    }
                }
                eprintln!("{tag} check={check} shot={shot} bounds={bbox}");
                self.failures.push(format!("{check} {shot}: {n} px, mirror {mirror}, district {district}"));
            }
            n
        }
        fn repeats(&mut self,scene:&mut Scene,base:&[Frame],tag:&str) {
            let count=env::var("DYN_CYCLES").ok().map_or(0,|s|s.parse::<u32>().unwrap());
            for i in 0..count {
                let k=match i%24 { 6=>1, 7=>6, 14=>3, 15=>4, 16=>5,_=>0 };
                if i%24==12 {scene.invalidate_shadows();}
                let name=format!("{tag}-{:03}",i);
                *self.ctx.borrow_mut() = name.clone();
                let trial=self.one(scene,k);
                self.compare(&name,SHOTS[k].0,&base[k],&trial,true);
            }
        }
        /// O09: the `repeats` schedule with an explicit count.
        fn cycle(&mut self, scene: &mut Scene, base: &[Frame], tag: &str, count: u32) {
            for i in 0..count {
                let k = match i % 24 { 6 => 1, 7 => 6, 14 => 3, 15 => 4, 16 => 5, _ => 0 };
                if i % 24 == 12 {
                    scene.invalidate_shadows();
                }
                let name = format!("{tag}-{i:03}");
                *self.ctx.borrow_mut() = name.clone();
                let trial = self.one(scene, k);
                self.compare(&name, SHOTS[k].0, &base[k], &trial, true);
            }
        }
        /// O09: single-variable arms on scene A. The resident scene is built
        /// through the same path as the original overlap and never drawn.
        fn arms(&mut self, s: &mut Scene, base: &[Frame], spec: &[&'static str]) {
            if spec.is_empty() {
                return;
            }
            let count = env::var("SKYARC_DYN_ARM_CYCLES").ok().map_or(48, |x| x.parse::<u32>().unwrap());
            let a_stamp = stamp(s).0;
            let a_rt = s.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default();
            for (n, &arm) in spec.iter().enumerate() {
                let tag = format!("arm{n}-{arm}");
                let before = self.d.current_allocated_size() >> 20;
                let first_fail = self.failures.len();
                let (rev, built) = match arm {
                    "same" => {
                        let id = 20 + n as u64;
                        (id, Some(Scene::build_world(&self.d, &self.q, Default::default(), Some(&revision(Case::Baseline, id)))))
                    }
                    "towers" => {
                        let id = 40 + n as u64;
                        (id, Some(Scene::build_world(&self.d, &self.q, Default::default(), Some(&revision(Case::Towers, id)))))
                    }
                    _ => (0, None),
                };
                let other = match built {
                    None => None,
                    Some(Ok(o)) => Some(o),
                    Some(Err(e)) => {
                        self.failures.push(format!("{tag}: build failed: {e}"));
                        continue;
                    }
                };
                let peak = self.d.current_allocated_size() >> 20;
                let (o_stamp, o_rt) = other.as_ref().map_or((0, vec![]), |o| {
                    (stamp(o).0, o.rt.as_ref().map(|(_, tr)| tr.ident09()).unwrap_or_default())
                });
                let shared = o_rt.iter().filter(|p| a_rt.contains(p)).count();
                let first_draw = self.draw.get();
                self.cycle(s, base, &tag, count);
                let last_draw = self.draw.get();
                let a_after = stamp(s).0;
                drop(other);
                let after = self.d.current_allocated_size() >> 20;
                let fails = self.failures.len() - first_fail;
                if let Some(w) = self.arms_out.as_mut() {
                    writeln!(
                        w,
                        "{n},{arm},{rev},{count},{first_draw},{last_draw},{fails},{a_stamp:016x},{o_stamp:016x},{},{a_after:016x},{},{},{shared},{before},{peak},{after}",
                        arm == "same" && o_stamp == a_stamp,
                        a_rt.len(),
                        o_rt.len(),
                    )
                    .unwrap();
                }
                if arm == "same" && o_stamp != a_stamp {
                    self.failures.push(format!("{tag}: resident A' stamp {o_stamp:016x} != A {a_stamp:016x}"));
                }
                if a_after != a_stamp {
                    self.failures.push(format!("{tag}: A snapshot changed during the arm"));
                }
                if shared != 0 {
                    self.failures.push(format!("{tag}: resident scene shares {shared} RT objects with A"));
                }
            }
        }
        fn scene(
            &mut self,
            label: &str,
            case: &str,
            rev: Option<&Revision>,
            extra: impl FnOnce(&mut Self, &mut Scene, &[Frame]),
        ) -> Option<Done> {
            let started = Instant::now();
            let built = match rev {
                None => Scene::build(&self.d, &self.q, Default::default()),
                Some(r) => Scene::build_world(&self.d, &self.q, Default::default(), Some(r)),
            };
            let mut s = match built {
                Ok(s) => s,
                Err(e) => {
                    self.failures.push(format!("{label}: build failed: {e}"));
                    return None;
                }
            };
            let seconds = started.elapsed().as_secs_f64();
            if self.rays && !s.supports_rt() {
                self.failures.push(format!("{label}: hardware RT unavailable"));
                return None;
            }
            let (stamp, pages, rt) = stamp(&s);
            let id = rev.map_or(0, |r| r.id);
            writeln!(
                self.scenes,
                "{label},{id},{case},{stamp:016x},pages_tris={pages} rt_tris={rt} blocks={},{seconds:.2},{}",
                s.block_count,
                self.d.current_allocated_size() >> 20
            )
            .unwrap();
            if let Some(l) = &s.revision {
                for line in &l.lines {
                    writeln!(self.ledger, "{line}").unwrap();
                }
            }
            *self.ctx.borrow_mut() = format!("{label}-base");
            let frames: Vec<Frame> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();
            *self.ctx.borrow_mut() = format!("{label}-extra");
            for (i, f) in frames.iter().enumerate() {
                let (name, time, period, flip) = SHOTS[i];
                let file = format!("{label}-{i:02}-{name}");
                let keep = self.save && !matches!(label, "S0" | "A2" | "B2");
                if keep {
                    fs::write(self.out.join(format!("{file}.bgra")), &f.color).unwrap();
                    if let Some(m) = &f.mirror {
                        fs::write(self.out.join(format!("{file}-mirror.bgra")), m).unwrap();
                    }
                }
                writeln!(
                    self.frames,
                    "{label},{id},{stamp:016x},{name},{time},{period},{flip},{},{:016x},{},{},{}",
                    f.mirror.is_some(),
                    hash(&f.color),
                    f.mirror.as_deref().map_or("-".into(), |m| format!("{:016x}", hash(m))),
                    f.district.as_deref().map_or("-".into(), |m| format!("{:016x}", hash(m))),
                    if keep { file } else { "-".into() }
                )
                .unwrap();
            }
            for (a, b) in SAME {
                let check = format!("{label}:{}={}", SHOTS[a].0, SHOTS[b].0);
                self.compare(&check, SHOTS[a].0, &frames[a], &frames[b], true);
            }
            extra(self, &mut s, &frames);
            let ledger = s.revision.clone();
            drop(s);
            writeln!(self.scenes, "{label}-dropped,{id},{case},-,-,-,{}", self.d.current_allocated_size() >> 20).unwrap();
            Some(Done { frames, stamp, pages, rt, ledger })
        }
        fn identity(&mut self, case: Case, base: &Done, done: &Done) {
            let l = done.ledger.clone().unwrap_or_default();
            let dp = done.pages as i64 - base.pages as i64;
            let dr = done.rt as i64 - base.rt as i64;
            let want = l.added as i64 - l.removed as i64;
            let rt_ok = match case {
                Case::Baseline => dr == 0 && done.stamp == base.stamp,
                Case::Towers | Case::TowersMoved => dr == want,
                Case::Move => dr == 0,
                Case::Remove => dr <= 0 && dr >= -(l.removed as i64),
                Case::Invalid => false,
            };
            let pass = dp == want && rt_ok && (case == Case::Baseline || done.stamp != base.stamp);
            writeln!(
                self.pairs,
                "identity:{},raster={dp} rt={dr} ledger={want} removed={} added={} moved={},snapshot,{:016x}>{:016x},-,-,-,{pass}",
                case.name(),
                l.removed,
                l.added,
                l.moved,
                base.stamp,
                done.stamp
            )
            .unwrap();
            if !pass {
                self.failures.push(format!("identity {}: raster {dp}, rt {dr}, ledger {want}", case.name()));
            }
        }
    }

    #[test]
    #[ignore = "Mac Metal DYN: full rebuild per revision, identity, rollback"]
    fn dyn_world_rebuild() {
        let out = PathBuf::from(env::var_os("SKYARC_DYN_OUT").expect("SKYARC_DYN_OUT"));
        fs::create_dir(&out).unwrap();
        let rays = env::var_os("SKYARC_RASTER").is_none();
        let size = match env::var("SKYARC_DYN_SIZE").as_deref() {
            Ok("q2") => [2853, 2007],
            _ => [1536, 1081],
        };
        let cases: Vec<Case> = env::var("SKYARC_DYN_CASES")
            .unwrap_or_else(|_| "towers,towers-moved,remove,move".into())
            .split(',')
            .filter_map(|s| Case::parse(s.trim()))
            .filter(|c| !matches!(c, Case::Baseline | Case::Invalid))
            .collect();
        let file = |name: &str| fs::File::create_new(out.join(name)).unwrap();
        let mut failures = vec![];
        // O09: parse first so a bad spec fails before any scene is built.
        let arms = arms09();
        let deep_on = env::var_os("SKYARC_DYN_DEEP").is_some();
        let ev_on = deep_on || !arms.is_empty() || env::var_os("SKYARC_DYN_EVIDENCE").is_some();
        if deep_on {
            fs::create_dir(out.join("deep")).unwrap();
        }
        objc::rc::autoreleasepool(|| {
            let d = Device::system_default().unwrap();
            let q = d.new_command_queue();
            let t = Targets::new(&d, size).unwrap();
            fs::write(
                out.join("dims.csv"),
                format!("kind,w,h\ncolor,{},{}\nmirror,{},{}\n", size[0], size[1], t.mirror.width(), t.mirror.height()),
            )
            .unwrap();
            let mut run = Run {
                d,
                q,
                t,
                rays,
                save: env::var_os("SKYARC_DYN_NOSAVE").is_none(),
                out: out.clone(),
                frames: file("frames.csv"),
                pairs: file("pairs.csv"),
                scenes: file("scenes.csv"),
                ledger: file("ledger.csv"),
                failures: vec![],
                ev_on,
                deep_on,
                ev_out: RefCell::new(ev_on.then(|| file("evidence.csv"))),
                evdiff: ev_on.then(|| file("evdiff.csv")),
                arms_out: ev_on.then(|| file("arms.csv")),
                draw: Cell::new(0),
                ctx: RefCell::new(String::new()),
            };
            if let Some(w) = run.ev_out.borrow_mut().as_mut() {
                writeln!(w, "draw,ctx,shot,name,flip,ms,color,color_reread,mirror,mirror_reread,image,cloud,depth,shadow,foliage,district,landing,uni_n,uni,uni_list,view,stream_n,stream,cell,leaves,lib,planar,sea_hidden,res,rt,rt_n,thermal,mib").unwrap();
            }
            if let Some(w) = run.evdiff.as_mut() {
                writeln!(w, "check,shot,diff_px,pass,a_draw,a_ctx,b_draw,b_ctx,reread_ok,image,cloud,depth,shadow,foliage,district,landing,uni,uni_tail,view,stream,cell,leaves,lib_a,lib_b,res,rt,thermal_a,thermal_b").unwrap();
            }
            if let Some(w) = run.arms_out.as_mut() {
                writeln!(w, "arm,name,revision,cycles,first_draw,end_draw,failures,a_stamp,resident_stamp,same_version,a_stamp_after,a_rt_n,resident_rt_n,shared_rt,mib_before,mib_built,mib_after").unwrap();
            }
            writeln!(run.frames, "scene,revision,stamp,shot,t,period,flip,planar,color,mirror,district,file").unwrap();
            writeln!(run.pairs, "check,shot,expect,diff_px,bbox,mirror_px,district_px,pass").unwrap();
            writeln!(run.scenes, "scene,revision,case,stamp,summary,build_s,mib").unwrap();
            writeln!(run.ledger, "{HEADER}").unwrap();

            // A: empty revision through the edit plumbing. Inside it, a failed
            // revision must leave A untouched, and so must a resident B.
            let a = run.scene("A", "baseline", Some(&revision(Case::Baseline, 1)), |run, s, frames| {
                run.repeats(s,frames,"repeat");
                match Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Invalid, 2))) {
                    Ok(_) => run.failures.push("invalid revision built".into()),
                    Err(e) => writeln!(run.scenes, "rollback,2,invalid,-,{},-,-", e.replace(',', ";")).unwrap(),
                }
                let again = run.one(s, 0);
                run.compare("rollback:A-after-failed-revision", SHOTS[0].0, &frames[0], &again, true);
                if env::var_os("SKYARC_DYN_OVERLAP").is_some() {
                    let before = run.d.current_allocated_size() >> 20;
                    let other = Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Towers, 3)));
                    let peak = run.d.current_allocated_size() >> 20;
                    writeln!(run.scenes, "overlap,3,towers,-,resident {} built {},-,{before}>{peak}", "A", other.is_ok()).unwrap();
                    let again = run.one(s, 0);
                    run.compare("overlap:A-while-B-resident", SHOTS[0].0, &frames[0], &again, true);
                    assert!(other.is_ok(), "2nd scene not ready");
                    run.repeats(s,frames,"with-resident");
                    drop(other);
                    run.repeats(s,frames,"released");
                }
                // O09: no-op unless SKYARC_DYN_ARMS is set.
                run.arms(s, frames, &arms);
            });
            let Some(a) = a else {
                failures = std::mem::take(&mut run.failures);
                return;
            };
            // S0: the unchanged default entry must equal the empty revision.
            if let Some(s0) = run.scene("S0", "default", None, |_, _, _| {}) {
                for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                    run.compare("S0=A", name, &a.frames[i], &s0.frames[i], true);
                }
                if s0.stamp != a.stamp {
                    run.failures.push(format!("S0 stamp {:016x} != A {:016x}", s0.stamp, a.stamp));
                }
            }
            let mut towers: Option<Done> = None;
            for (k, &case) in cases.iter().enumerate() {
                let label = ["B", "C", "D", "E", "F", "G"][k.min(5)];
                let Some(done) = run.scene(label, case.name(), Some(&revision(case, 10 + k as u64)), |_, _, _| {}) else {
                    continue;
                };
                let mut seen = vec![];
                for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                    if run.compare(&format!("{label}:{}-vs-A", case.name()), name, &a.frames[i], &done.frames[i], false) > 0 {
                        seen.push(i);
                    }
                }
                if seen.is_empty() {
                    run.failures.push(format!("{}: edit invisible in every shot", case.name()));
                }
                if case == Case::Towers && !(seen.contains(&0) && seen.contains(&7)) {
                    run.failures.push("towers: not visible at dome-dusk and east-dusk".into());
                }
                run.identity(case, &a, &done);
                if case == Case::TowersMoved {
                    if let Some(b) = &towers {
                        let moved = (0..SHOTS.len())
                            .filter(|&i| run.compare("towers-moved-vs-towers", SHOTS[i].0, &b.frames[i], &done.frames[i], false) > 0)
                            .count();
                        if moved == 0 || b.ledger.as_ref().map(|l| &l.boxes) == done.ledger.as_ref().map(|l| &l.boxes) {
                            run.failures.push("towers-moved: same placement as towers".into());
                        }
                    }
                }
                if case == Case::Towers {
                    towers = Some(done);
                }
            }
            // A2: rebuilding the same (empty) revision reproduces A exactly.
            if let Some(a2) = run.scene("A2", "baseline", Some(&revision(Case::Baseline, 99)), |_, _, _| {}) {
                for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                    run.compare("A2=A", name, &a.frames[i], &a2.frames[i], true);
                }
                run.identity(Case::Baseline, &a, &a2);
            }
            // B2: rebuilding the same tower revision reproduces B exactly.
            if env::var_os("SKYARC_DYN_TWICE").is_some() {
                if let (Some(b), Some(b2)) = (
                    towers.as_ref(),
                    run.scene("B2", "towers", Some(&revision(Case::Towers, 100)), |_, _, _| {}),
                ) {
                    for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                        run.compare("B2=B", name, &b.frames[i], &b2.frames[i], true);
                    }
                    if b.stamp != b2.stamp {
                        run.failures.push("B2 stamp differs from B".into());
                    }
                }
            }
            failures = std::mem::take(&mut run.failures);
        });
        fs::write(out.join("failures.txt"), failures.join("\n") + "\n").unwrap();
        assert!(failures.is_empty(), "{failures:#?}");
    }
}
