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

/// LIGHT09 · lit revisions. A separate enum keeps `Case`, the DYN test and
/// the live switch unchanged. The same case always resolves to the same edit.
/// Real buildings are chosen only through a beacon they alone own; the
/// towers carry their own beacons and street lamps.
#[cfg_attr(not(test), allow(dead_code))]
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(in crate::apple) enum LitCase {
    Towers,
    TowersMoved,
    Remove,
    Move,
    Swap,
    BeaconsOnly,
    LampsOnly,
}
#[cfg_attr(not(test), allow(dead_code))]
impl LitCase {
    pub(in crate::apple) const ALL: [Self; 7] = [
        Self::Towers,
        Self::TowersMoved,
        Self::Remove,
        Self::Move,
        Self::Swap,
        Self::BeaconsOnly,
        Self::LampsOnly,
    ];
    pub(in crate::apple) fn parse(s: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|c| c.name() == s)
    }
    pub(in crate::apple) fn name(self) -> &'static str {
        match self {
            Self::Towers => "lit-towers",
            Self::TowersMoved => "lit-towers-moved",
            Self::Remove => "lit-remove",
            Self::Move => "lit-move",
            Self::Swap => "lit-swap",
            Self::BeaconsOnly => "beacons-only",
            Self::LampsOnly => "lamps-only",
        }
    }
}

/// Beacon owner nearest to the camera aim, or to a manual `x,z` pick.
#[cfg_attr(not(test), allow(dead_code))]
fn lit_target(var: &str, near: Vec3) -> Target {
    let manual = std::env::var(var).ok().and_then(|s| {
        let (x, z) = s.split_once(',')?;
        Some(Vec3::new(x.trim().parse().ok()?, 0., z.trim().parse().ok()?))
    });
    match manual {
        Some(p) => Target::Beacon { near: p, radius: 60. },
        None => Target::Beacon { near, radius: 900. },
    }
}

#[cfg_attr(not(test), allow(dead_code))]
pub(in crate::apple) fn lit_revision(case: LitCase, id: u64) -> Revision {
    let (dome, dome_f, dome_r) = aim(DOME_T);
    let (east, east_f, east_r) = aim(EAST_T);
    let shift = if case == LitCase::TowersMoved { 140. } else { 0. };
    let dome_pick = || lit_target("SKYARC_LIGHT_PICK_DOME", dome);
    let east_pick = || lit_target("SKYARC_LIGHT_PICK_EAST", east);
    let ops = match case {
        // Same sites as the DYN towers, which were seen at dome and east.
        LitCase::Towers | LitCase::TowersMoved => vec![
            Op::LitTower {
                label: "LIGHT-T1 dome",
                near: dome - dome_r * 140. + dome_f * shift,
                along: dome_f,
                size: Vec3::new(36., 150., 36.),
            },
            Op::LitTower {
                label: "LIGHT-T2 east",
                near: east - east_r * 160. + east_f * shift,
                along: east_f,
                size: Vec3::new(34., 115., 34.),
            },
        ],
        LitCase::Remove => vec![Op::Remove { label: "LIGHT-R1 dome", target: dome_pick() }],
        LitCase::Move => vec![Op::Move { label: "LIGHT-M1 east", target: east_pick(), along: east_r }],
        LitCase::Swap => vec![Op::Swap { label: "LIGHT-S1 east", a: east_pick(), radius: 700. }],
        LitCase::BeaconsOnly => vec![Op::BeaconsOnly { label: "LIGHT-B1 dome", target: dome_pick() }],
        LitCase::LampsOnly => vec![Op::LampsOnly { label: "LIGHT-L1 dome", target: dome_pick() }],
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
    use std::{env, fs, io::Write, path::PathBuf, time::Instant};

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
            objc::rc::autoreleasepool(|| {
                let cmd = self.q.new_command_buffer();
                s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
                assert!(!s.streaming());
                cmd.commit();
                cmd.wait_until_completed();
                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            });
            let direct = period <= 1;
            Frame {
                color: read(&self.d, &self.q, &self.t.color),
                mirror: s.planar_encoded.then(|| read(&self.d, &self.q, &self.t.mirror)),
                district: (!self.rays && direct).then(|| read(&self.d, &self.q, &s.district)),
            }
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
            if same && !pass {
                let tag=format!("mismatch-{:03}", self.failures.len());
                for (suffix,point) in [("A",a),("B",b)] {
                    fs::write(self.out.join(format!("{tag}-{suffix}.bgra")),&point.color).unwrap();
                    if let Some(m)=&point.mirror {
                        fs::write(self.out.join(format!("{tag}-{suffix}-mirror.bgra")),m).unwrap();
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
                let trial=self.one(scene,k);
                self.compare(&name,SHOTS[k].0,&base[k],&trial,true);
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
            let frames: Vec<Frame> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();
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
            };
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

    /// LIGHT09 · lit full rebuilds, same-snapshot comparison. Separate test and
    /// output; reuses the DYN helpers above. Hardware RT is required: a scene
    /// without it is a failure, never a raster fallback.
    mod light {
        use super::super::{lit_revision, revision, Case, LitCase, DOME_T, EAST_T, LAKE_T};
        use super::{diff, hash, read, stamp, Frame, Scene, Targets, View, nora};
        use crate::period::TimeOfDay;
        use crate::session::Session;
        use crate::world::revision::{Ledger, Op, Revision, Target, HEADER};
        use glam::{Mat4, Vec3};
        use metal::*;
        use std::{env, fs, io::Write, path::PathBuf, time::Instant};

        /// Name, Nora time, period (0 day, 1 clear dusk = low sun, 2 sunset
        /// without direct sun, 3 night), camera flipped.
        const SHOTS: [(&str, f32, u8, bool); 19] = [
            ("dome-dusk", DOME_T, 1, false),
            ("dome-day", DOME_T, 0, false),
            ("dome-night", DOME_T, 3, false),
            ("dome-dusk-relit", DOME_T, 1, false),
            ("dome-sunset", DOME_T, 2, false),
            ("dome-flip", DOME_T, 1, true),
            ("dome-night-flip", DOME_T, 3, true),
            ("dome-dusk-unflip", DOME_T, 1, false),
            ("lake-dusk", LAKE_T, 1, false),
            ("lake-night", LAKE_T, 3, false),
            ("east-dusk", EAST_T, 1, false),
            ("east-day", EAST_T, 0, false),
            ("east-night", EAST_T, 3, false),
            ("east-sunset", EAST_T, 2, false),
            ("east-flip", EAST_T, 1, true),
            ("east-night-flip", EAST_T, 3, true),
            ("east-night-relit", EAST_T, 3, false),
            // Rendered after invalidate_shadows(): cache-free references.
            ("dome-night-fresh", DOME_T, 3, false),
            ("dome-dusk-fresh", DOME_T, 1, false),
        ];
        const FRESH: [usize; 2] = [17, 18];
        /// Same scene, same camera: light round trips (dusk → day → night →
        /// dusk, night → … → night), flip round trip, cached versus fresh.
        const SAME: [(usize, usize); 5] = [(0, 3), (0, 7), (12, 16), (2, 17), (0, 18)];
        /// Sprite and lamp screen margins (pixels).
        const SPRITE_PAD: f32 = 40.;

        struct Shot {
            f: Frame,
            vp: Mat4,
            origin: Vec3,
        }
        struct Done {
            shots: Vec<Shot>,
            stamp: u64,
            pages: u64,
            rt: u64,
            ledger: Option<Ledger>,
        }
        #[derive(Clone, Copy)]
        enum Rect {
            Off,
            Unknown,
            On([f32; 4]),
        }
        impl Rect {
            fn holds(&self, x: f32, y: f32) -> bool {
                match self {
                    Rect::Off => false,
                    Rect::Unknown => true,
                    Rect::On(r) => x >= r[0] && y >= r[1] && x <= r[2] && y <= r[3],
                }
            }
        }
        /// Screen rectangle of a world box: clip = vp · (world − pose.p).
        /// `point` boxes behind the camera are invisible (Off); larger boxes
        /// that cross the camera plane are Unknown (whole screen).
        fn project(s: &Shot, lo: Vec3, hi: Vec3, w: f32, h: f32, pad: f32, point: bool) -> Rect {
            let mut r = [f32::INFINITY, f32::INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY];
            for k in 0..8 {
                let p = Vec3::new(
                    if k & 1 == 0 { lo.x } else { hi.x },
                    if k & 2 == 0 { lo.y } else { hi.y },
                    if k & 4 == 0 { lo.z } else { hi.z },
                );
                let c = s.vp * (p - s.origin).extend(1.);
                if c.w <= 0.05 {
                    return if point { Rect::Off } else { Rect::Unknown };
                }
                let (x, y) = ((c.x / c.w * 0.5 + 0.5) * w, (0.5 - c.y / c.w * 0.5) * h);
                r = [r[0].min(x), r[1].min(y), r[2].max(x), r[3].max(y)];
            }
            let r = [r[0] - pad, r[1] - pad, r[2] + pad, r[3] + pad];
            if r[2] < 0. || r[3] < 0. || r[0] >= w || r[1] >= h {
                Rect::Off
            } else {
                Rect::On(r)
            }
        }
        /// Flat-ground shadow volume of one box for the shot's sun (none at
        /// sunset and night: no direct sun). Same growth as the DYN ledger.
        fn shade(lo: Vec3, hi: Vec3, period: u8) -> Option<(Vec3, Vec3)> {
            let time = [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night][period as usize];
            let sun = time.sun();
            if !time.direct_sun() || sun.y <= 0.02 {
                return None;
            }
            let floor = lo.y - 30.;
            let off = Vec3::new(-sun.x, 0., -sun.z) * ((hi.y - floor) / sun.y);
            let a = lo.min(lo + off) - Vec3::splat(64.);
            let b = hi.max(hi + off) + Vec3::splat(64.);
            Some((Vec3::new(a.x, floor, a.z), Vec3::new(b.x, hi.y, b.z)))
        }
        #[derive(Default, Clone, Copy)]
        struct Split {
            total: usize,
            object: usize,
            sprite: usize,
            lamp: usize,
            shade: usize,
            other: usize,
            /// Changed pixels inside any beacon sprite rectangle, regardless
            /// of the other regions (a beacon sits on its building's roof).
            sprite_any: usize,
            view: &'static str,
        }

        struct LRun {
            d: Device,
            q: CommandQueue,
            t: Targets,
            save: bool,
            out: PathBuf,
            frames: fs::File,
            pairs: fs::File,
            scenes: fs::File,
            ledger: fs::File,
            regions: fs::File,
            summary: fs::File,
            failures: Vec<String>,
        }
        impl LRun {
            fn one(&self, s: &mut Scene, i: usize) -> Shot {
                let (_, time, period, flip) = SHOTS[i];
                if FRESH.contains(&i) {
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
                    quality: if self.t.size[0] == 2853 { 2 } else { 1 },
                    preview: false,
                    map: false,
                    rays: true,
                };
                s.settle_only(&self.d, &v);
                objc::rc::autoreleasepool(|| {
                    let cmd = self.q.new_command_buffer();
                    s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
                    assert!(!s.streaming());
                    cmd.commit();
                    cmd.wait_until_completed();
                    assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                });
                Shot {
                    f: Frame {
                        color: read(&self.d, &self.q, &self.t.color),
                        mirror: s.planar_encoded.then(|| read(&self.d, &self.q, &self.t.mirror)),
                        district: None,
                    },
                    vp,
                    origin: pose.p,
                }
            }
            /// Returns (colour px, mirror px or None). Equal pairs that differ
            /// are dumped as BGRA for inspection.
            fn compare(&mut self, check: &str, shot: &str, a: &Frame, b: &Frame, same: bool) -> (usize, Option<usize>) {
                let (n, bbox) = diff(&a.color, &b.color, self.t.size[0] as usize);
                let mirror = match (&a.mirror, &b.mirror) {
                    (Some(x), Some(y)) => Some(diff(x, y, self.t.mirror.width() as usize).0),
                    (None, None) => None,
                    _ => Some(usize::MAX),
                };
                let mtext = mirror.map_or("-".into(), |m| if m == usize::MAX { "pass-mismatch".into() } else { m.to_string() });
                let pass = if same { n == 0 && mirror.map_or(true, |m| m == 0) } else { n > 0 };
                writeln!(self.pairs, "{check},{shot},{},{n},{bbox},{mtext},-,{pass}", if same { "equal" } else { "differ" }).unwrap();
                if same && !pass {
                    let tag = format!("mismatch-{:03}", self.failures.len());
                    for (suffix, f) in [("A", a), ("B", b)] {
                        fs::write(self.out.join(format!("{tag}-{suffix}.bgra")), &f.color).unwrap();
                        if let Some(m) = &f.mirror {
                            fs::write(self.out.join(format!("{tag}-{suffix}-mirror.bgra")), m).unwrap();
                        }
                    }
                    eprintln!("LIGHT09 {tag} check={check} shot={shot} bounds={bbox}");
                    self.failures.push(format!("{check} {shot}: {n} px, mirror {mtext}"));
                }
                (n, mirror)
            }
            fn scene(&mut self, label: &str, case: &str, rev: &Revision) -> Option<Done> {
                let started = Instant::now();
                let mut s = match Scene::build_world(&self.d, &self.q, Default::default(), Some(rev)) {
                    Ok(s) => s,
                    Err(e) => {
                        self.failures.push(format!("{label} {case}: build failed: {e}"));
                        return None;
                    }
                };
                let seconds = started.elapsed().as_secs_f64();
                if !s.supports_rt() {
                    self.failures.push(format!("{label}: hardware RT unavailable"));
                    return None;
                }
                let (stamp, pages, rt) = stamp(&s);
                writeln!(
                    self.scenes,
                    "{label},{},{case},{stamp:016x},pages_tris={pages} rt_tris={rt} blocks={},{seconds:.2},{}",
                    rev.id,
                    s.block_count,
                    self.d.current_allocated_size() >> 20
                )
                .unwrap();
                if let Some(l) = &s.revision {
                    for line in &l.lines {
                        writeln!(self.ledger, "{label},{line}").unwrap();
                    }
                }
                let shots: Vec<Shot> = (0..SHOTS.len()).map(|i| self.one(&mut s, i)).collect();
                for (i, x) in shots.iter().enumerate() {
                    let (name, time, period, flip) = SHOTS[i];
                    let file = format!("{label}-{i:02}-{name}");
                    let keep = self.save && !label.starts_with('R') && label != "A2";
                    if keep {
                        fs::write(self.out.join(format!("{file}.bgra")), &x.f.color).unwrap();
                        if let Some(m) = &x.f.mirror {
                            fs::write(self.out.join(format!("{file}-mirror.bgra")), m).unwrap();
                        }
                    }
                    writeln!(
                        self.frames,
                        "{label},{},{stamp:016x},{name},{time},{period},{flip},{},{:016x},{},{}",
                        rev.id,
                        x.f.mirror.is_some(),
                        hash(&x.f.color),
                        x.f.mirror.as_deref().map_or("-".into(), |m| format!("{:016x}", hash(m))),
                        if keep { file } else { "-".into() }
                    )
                    .unwrap();
                }
                for (a, b) in SAME {
                    let check = format!("{label}:{}={}", SHOTS[a].0, SHOTS[b].0);
                    self.compare(&check, SHOTS[a].0, &shots[a].f, &shots[b].f, true);
                }
                let ledger = s.revision.clone();
                drop(s);
                writeln!(self.scenes, "{label}-dropped,{},{case},-,-,-,{}", rev.id, self.d.current_allocated_size() >> 20).unwrap();
                Some(Done { shots, stamp, pages, rt, ledger })
            }
            /// Attribute every changed pixel of one shot to the first region
            /// that holds it: edited object (old or new box), beacon sprite,
            /// lamp pool, flat shadow volume, or other (reflections in glass
            /// and lake, sea mirror composite, off-box effects).
            fn split(&self, base: &Shot, x: &Shot, l: &Ledger, period: u8) -> Split {
                let (w, h) = (self.t.size[0] as f32, self.t.size[1] as f32);
                let boxes: Vec<(Vec3, Vec3)> = l.old_boxes.iter().chain(&l.new_boxes).copied().collect();
                let object: Vec<Rect> = boxes.iter().map(|&(lo, hi)| project(base, lo, hi, w, h, 2., false)).collect();
                let up = Vec3::Y * 1.07;
                let sprite: Vec<Rect> = l
                    .beacons_old
                    .iter()
                    .chain(&l.beacons_new)
                    .map(|&p| project(base, p + up, p + up, w, h, SPRITE_PAD, true))
                    .collect();
                let reach = Vec3::new(34., 0., 34.);
                let lamp: Vec<Rect> = l
                    .lamps_old
                    .iter()
                    .chain(&l.lamps_new)
                    .map(|&p| project(base, p - reach - Vec3::Y * 8., p + reach + Vec3::Y * 66., w, h, 4., false))
                    .collect();
                let shade: Vec<Rect> = boxes
                    .iter()
                    .filter_map(|&(lo, hi)| shade(lo, hi, period))
                    .map(|(lo, hi)| project(base, lo, hi, w, h, 4., false))
                    .collect();
                let any = |v: &[Rect], px: f32, py: f32| v.iter().any(|r| r.holds(px, py));
                let mut out = Split::default();
                let width = self.t.size[0] as usize;
                for (i, (p, q)) in base.f.color.chunks_exact(4).zip(x.f.color.chunks_exact(4)).enumerate() {
                    if p == q {
                        continue;
                    }
                    let (px, py) = ((i % width) as f32 + 0.5, (i / width) as f32 + 0.5);
                    out.total += 1;
                    out.sprite_any += usize::from(any(&sprite, px, py));
                    if any(&object, px, py) {
                        out.object += 1;
                    } else if any(&sprite, px, py) {
                        out.sprite += 1;
                    } else if any(&lamp, px, py) {
                        out.lamp += 1;
                    } else if any(&shade, px, py) {
                        out.shade += 1;
                    } else {
                        out.other += 1;
                    }
                }
                let on = object.iter().any(|r| matches!(r, Rect::On(_)));
                let unknown = object.iter().any(|r| matches!(r, Rect::Unknown));
                out.view = if object.is_empty() { "none" } else if on { "on" } else if unknown { "unknown" } else { "off" };
                out
            }
            fn identity(&mut self, case: LitCase, a: &Done, done: &Done) -> (i64, i64) {
                let l = done.ledger.clone().unwrap_or_default();
                let dp = done.pages as i64 - a.pages as i64;
                let dr = done.rt as i64 - a.rt as i64;
                let want = l.added as i64 - l.removed as i64;
                let rt_ok = match case {
                    LitCase::Towers | LitCase::TowersMoved => dr == want,
                    LitCase::Move | LitCase::Swap => dr == 0,
                    LitCase::Remove => dr <= 0 && dr >= -(l.removed as i64),
                    LitCase::BeaconsOnly | LitCase::LampsOnly => dr == 0 && want == 0,
                };
                let c = l.lights;
                let text = format!(
                    "beacons -{} m{} +{} lamps -{} m{} +{} receivers {}",
                    c.beacons_removed, c.beacons_moved, c.beacons_added, c.lamps_removed, c.lamps_moved, c.lamps_added, c.lamp_receivers
                );
                let lights_ok = match case {
                    LitCase::Towers | LitCase::TowersMoved => c.beacons_added == 4 * l.towers && c.lamps_added == 2 * l.towers && l.towers == 2,
                    LitCase::Remove => c.beacons_removed > 0,
                    LitCase::Move => c.beacons_moved > 0,
                    LitCase::Swap => c.beacons_moved > 0 && l.picks.len() == 2,
                    LitCase::BeaconsOnly => c.beacons_removed > 0 && c.lamps_removed == 0,
                    LitCase::LampsOnly => c.lamps_removed > 0 && c.beacons_removed == 0,
                };
                let pass = dp == want && rt_ok && lights_ok && done.stamp != a.stamp;
                writeln!(
                    self.pairs,
                    "identity:{},raster={dp} rt={dr} ledger={want} removed={} added={} moved={} {text},snapshot,{:016x}>{:016x},-,-,-,{pass}",
                    case.name(),
                    l.removed,
                    l.added,
                    l.moved,
                    a.stamp,
                    done.stamp
                )
                .unwrap();
                if !pass {
                    self.failures.push(format!("identity {}: raster {dp}, rt {dr}, ledger {want}, {text}, stamp changed {}", case.name(), done.stamp != a.stamp));
                }
                (dp, dr)
            }
            /// Lights-only isolation: the same towers without beacons or lamps
            /// (DYN `Case::Towers`, same site search) against the lit towers.
            /// Geometry, BLAS and pages must be equal; the stamp must differ.
            /// Day, dusk and sunset: only beacon sprites may change (lamps are
            /// night-only, beacons are not in mirror or BLAS). Night: recorded,
            /// since lamp light also reaches glass and lake reflections.
            fn dark_towers(&mut self, lit: &Done, l: &Ledger) {
                let Some(dark) = self.scene("T0", "towers-dark", &revision(Case::Towers, 50)) else { return };
                let d = dark.ledger.clone().unwrap_or_default();
                if d.new_boxes != l.new_boxes || dark.pages != lit.pages || dark.rt != lit.rt || dark.stamp == lit.stamp {
                    self.failures.push(format!(
                        "towers-dark: sites {} pages {}/{} rt {}/{} stamp equal {}",
                        d.new_boxes == l.new_boxes, dark.pages, lit.pages, dark.rt, lit.rt, dark.stamp == lit.stamp
                    ));
                }
                let mut only = l.clone();
                only.old_boxes.clear();
                only.new_boxes.clear();
                let (mut seen, mut night) = (0, 0);
                for (i, &(name, _, period, flip)) in SHOTS.iter().enumerate() {
                    let (n, m) = self.compare("T0:lights-only", name, &dark.shots[i].f, &lit.shots[i].f, false);
                    let sp = self.split(&dark.shots[i], &lit.shots[i], &only, period);
                    let mp = m.unwrap_or(0);
                    writeln!(
                        self.regions,
                        "T0vsL,lights-only,{name},{period},{flip},{},{},{},{},{},{},{},{}",
                        sp.total, sp.object, sp.sprite, sp.lamp, sp.shade, sp.other,
                        m.map_or("-".into(), |m| m.to_string()), sp.view
                    )
                    .unwrap();
                    seen += usize::from(sp.sprite_any > 0);
                    night += usize::from(period == 3 && n > 0);
                    if period < 3 && (sp.total != sp.sprite_any || mp != 0) {
                        self.failures.push(format!(
                            "towers lights-only {name}: {} px outside beacon sprites, mirror {mp}",
                            sp.total - sp.sprite_any
                        ));
                    }
                }
                writeln!(self.scenes, "T0vsL,-,lights-only,-,beacon_shots={seen} night_changed_shots={night},-,-").unwrap();
                if seen == 0 {
                    self.failures.push("towers lights-only: beacons never visible in any shot".into());
                }
                if night == 0 {
                    self.failures.push("towers lights-only: no night shot changed by tower lights".into());
                }
            }
        }

        #[test]
        #[ignore = "Mac Metal LIGHT09: lit full rebuilds, same-snapshot comparison"]
        fn dyn_light_rebuild() {
            let out = PathBuf::from(env::var_os("SKYARC_LIGHT_OUT").expect("SKYARC_LIGHT_OUT"));
            fs::create_dir(&out).unwrap();
            let size = match env::var("SKYARC_LIGHT_SIZE").as_deref() {
                Ok("q2") => [2853, 2007],
                _ => [1536, 1081],
            };
            let cases: Vec<LitCase> = match env::var("SKYARC_LIGHT_CASES") {
                Ok(s) => s.split(',').map(|x| LitCase::parse(x.trim()).unwrap_or_else(|| panic!("unknown LIGHT09 case {x:?}"))).collect(),
                Err(_) => LitCase::ALL.to_vec(),
            };
            let twice: Vec<LitCase> = match env::var("SKYARC_LIGHT_TWICE").as_deref() {
                Ok("none") => vec![],
                Ok(s) => s.split(',').map(|x| LitCase::parse(x.trim()).expect("SKYARC_LIGHT_TWICE")).collect(),
                Err(_) => vec![LitCase::Remove, LitCase::Swap],
            };
            let file = |name: &str| fs::File::create_new(out.join(name)).unwrap();
            let mut failures = vec![];
            objc::rc::autoreleasepool(|| {
                let d = Device::system_default().unwrap();
                let q = d.new_command_queue();
                let t = Targets::new(&d, size).unwrap();
                fs::write(
                    out.join("dims.csv"),
                    format!("kind,w,h\ncolor,{},{}\nmirror,{},{}\n", size[0], size[1], t.mirror.width(), t.mirror.height()),
                )
                .unwrap();
                let mut run = LRun {
                    d,
                    q,
                    t,
                    save: env::var_os("SKYARC_LIGHT_NOSAVE").is_none(),
                    out: out.clone(),
                    frames: file("frames.csv"),
                    pairs: file("pairs.csv"),
                    scenes: file("scenes.csv"),
                    ledger: file("ledger.csv"),
                    regions: file("regions.csv"),
                    summary: file("summary.csv"),
                    failures: vec![],
                };
                writeln!(run.frames, "scene,revision,stamp,shot,t,period,flip,planar,color,mirror,file").unwrap();
                writeln!(run.pairs, "check,shot,expect,diff_px,bbox,mirror_px,district_px,pass").unwrap();
                writeln!(run.scenes, "scene,revision,case,stamp,summary,build_s,mib").unwrap();
                writeln!(run.ledger, "scene,{HEADER}").unwrap();
                writeln!(run.regions, "scene,case,shot,period,flip,diff_px,object_px,sprite_px,lamp_px,shade_px,other_px,mirror_px,object_view").unwrap();
                writeln!(run.summary, "scene,case,revision,picks,beacons_removed,beacons_moved,beacons_added,lamps_removed,lamps_moved,lamps_added,lamp_receivers,raster_delta,rt_delta,shots_changed,night_sprite_shots,offscreen_changed_shots,mirror_changed_shots").unwrap();

                // A: empty revision through the same plumbing (S0 = A is a DYN result).
                let Some(a) = run.scene("A", "baseline", &revision(Case::Baseline, 1)) else {
                    failures = std::mem::take(&mut run.failures);
                    return;
                };
                // Negative control: an unresolvable lit revision must fail and leave A.
                {
                    let bad = Revision {
                        id: 2,
                        ops: vec![Op::Remove {
                            label: "LIGHT-X1 invalid",
                            target: Target::Beacon { near: Vec3::new(-20000., 0., -20000.), radius: 1. },
                        }],
                    };
                    match Scene::build_world(&run.d, &run.q, Default::default(), Some(&bad)) {
                        Ok(_) => run.failures.push("invalid lit revision built".into()),
                        Err(e) => writeln!(run.scenes, "rollback,2,invalid-lit,-,{},-,-", e.replace(',', ";")).unwrap(),
                    }
                }
                let mut kept: Vec<(LitCase, Done)> = vec![];
                for (k, &case) in cases.iter().enumerate() {
                    let label = format!("L{}", k + 1);
                    let rev = lit_revision(case, 30 + k as u64);
                    let Some(done) = run.scene(&label, case.name(), &rev) else { continue };
                    let l = done.ledger.clone().unwrap_or_default();
                    let (dp, dr) = run.identity(case, &a, &done);
                    let (mut changed, mut night_sprite, mut offscreen, mut mirrored) = (0, 0, 0, 0);
                    let mut leaks = vec![];
                    for (i, &(name, _, period, flip)) in SHOTS.iter().enumerate() {
                        let day_like = period < 3;
                        let expect_equal = case == LitCase::LampsOnly && day_like;
                        let (n, m) = run.compare(&format!("{label}:{}-vs-A", case.name()), name, &a.shots[i].f, &done.shots[i].f, expect_equal);
                        let sp = run.split(&a.shots[i], &done.shots[i], &l, period);
                        let mp = m.unwrap_or(0);
                        writeln!(
                            run.regions,
                            "{label},{},{name},{period},{flip},{},{},{},{},{},{},{},{}",
                            case.name(),
                            sp.total,
                            sp.object,
                            sp.sprite,
                            sp.lamp,
                            sp.shade,
                            sp.other,
                            m.map_or("-".into(), |m| m.to_string()),
                            sp.view
                        )
                        .unwrap();
                        changed += usize::from(n > 0);
                        night_sprite += usize::from(period == 3 && sp.sprite_any > 0);
                        offscreen += usize::from(sp.view == "off" && n > 0);
                        mirrored += usize::from(mp > 0);
                        if case == LitCase::BeaconsOnly && (sp.total != sp.sprite_any || mp != 0) {
                            leaks.push(format!("{name}: {} px outside sprites, mirror {mp}", sp.total - sp.sprite_any));
                        }
                    }
                    let c = l.lights;
                    writeln!(
                        run.summary,
                        "{label},{},{},{},{},{},{},{},{},{},{},{dp},{dr},{changed},{night_sprite},{offscreen},{mirrored}",
                        case.name(),
                        rev.id,
                        l.picks.iter().map(|(n, i)| format!("{n}#{i}")).collect::<Vec<_>>().join(";"),
                        c.beacons_removed,
                        c.beacons_moved,
                        c.beacons_added,
                        c.lamps_removed,
                        c.lamps_moved,
                        c.lamps_added,
                        c.lamp_receivers
                    )
                    .unwrap();
                    if changed == 0 {
                        run.failures.push(format!("{}: edit invisible in every shot", case.name()));
                    }
                    if case == LitCase::Towers {
                        run.dark_towers(&done, &l);
                    }
                    if !leaks.is_empty() {
                        // Beacons are emissive sprites only: a change elsewhere
                        // means they light geometry, or the projection is off.
                        run.failures.push(format!("beacons-only leaked: {}", leaks.join(" | ")));
                    }
                    kept.push((case, done));
                }
                // Object choice must not depend on the edit: every dome case
                // picks the same real building.
                let dome: Vec<(LitCase, usize)> = kept
                    .iter()
                    .filter(|(c, _)| matches!(c, LitCase::Remove | LitCase::BeaconsOnly | LitCase::LampsOnly))
                    .filter_map(|(c, d)| Some((*c, d.ledger.as_ref()?.picks.first()?.1)))
                    .collect();
                writeln!(run.scenes, "picks,-,dome,-,{},-,-", dome.iter().map(|(c, i)| format!("{}=#{i}", c.name())).collect::<Vec<_>>().join(";")).unwrap();
                if dome.windows(2).any(|w| w[0].1 != w[1].1) {
                    run.failures.push(format!("dome pick unstable across cases: {dome:?}"));
                }
                let moved_east: Vec<usize> = kept
                    .iter()
                    .filter(|(c, _)| matches!(c, LitCase::Move | LitCase::Swap))
                    .filter_map(|(_, d)| Some(d.ledger.as_ref()?.picks.first()?.1))
                    .collect();
                if moved_east.windows(2).any(|w| w[0] != w[1]) {
                    run.failures.push(format!("east pick unstable across cases: {moved_east:?}"));
                }
                if let (Some(t), Some(m)) = (
                    kept.iter().find(|(c, _)| *c == LitCase::Towers),
                    kept.iter().find(|(c, _)| *c == LitCase::TowersMoved),
                ) {
                    let n = (0..SHOTS.len())
                        .filter(|&i| run.compare("lit-towers-moved-vs-lit-towers", SHOTS[i].0, &t.1.shots[i].f, &m.1.shots[i].f, false).0 > 0)
                        .count();
                    if n == 0 {
                        run.failures.push("lit-towers-moved: same images as lit-towers".into());
                    }
                }
                // Same revision rebuilt from scratch: identical snapshot,
                // ledger (object ids included) and every image.
                for (k, &case) in twice.iter().enumerate() {
                    let Some((_, first)) = kept.iter().find(|(c, _)| *c == case) else { continue };
                    let label = format!("R{}2", k + 1);
                    let Some(again) = run.scene(&label, case.name(), &lit_revision(case, 60 + k as u64)) else { continue };
                    for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                        run.compare(&format!("{label}={}", case.name()), name, &first.shots[i].f, &again.shots[i].f, true);
                    }
                    let lines = |d: &Done| {
                        d.ledger.as_ref().map(|l| l.lines.iter().map(|x| x.split_once(',').map_or(x.clone(), |y| y.1.to_string())).collect::<Vec<_>>())
                    };
                    if first.stamp != again.stamp || lines(first) != lines(&again) {
                        run.failures.push(format!("{}: rebuild differs (stamp or ledger)", case.name()));
                    }
                }
                // Switch back: the empty revision again reproduces A exactly.
                if let Some(a2) = run.scene("A2", "baseline", &revision(Case::Baseline, 99)) {
                    for (i, &(name, ..)) in SHOTS.iter().enumerate() {
                        run.compare("A2=A", name, &a.shots[i].f, &a2.shots[i].f, true);
                    }
                    if a2.stamp != a.stamp {
                        run.failures.push("A2 stamp differs from A".into());
                    }
                }
                failures = std::mem::take(&mut run.failures);
            });
            fs::write(out.join("failures.txt"), failures.join("\n") + "\n").unwrap();
            assert!(failures.is_empty(), "{failures:#?}");
        }
    }
}
