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
// HIT11 (Metal217): test-only RT witness, active only with HIT11 set.
#[cfg(all(test, target_os = "macos"))]
#[path = "hit11.rs"]
mod hit11;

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
            Scene, Targets, Programs,
        },
        revision, Case, DOME_T, EAST_T, LAKE_T,
    };
    use crate::session::Session;
    use crate::world::revision::{Ledger, Revision, HEADER};
    use super::hit11;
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
        hit11: Option<hit11::State>,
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
            let active=if self.t.size[0]==2853 {"hardware"} else if period==0 {"daylight"} else {"clear_dusk"};
            crate::apple::review::ACTIVE211.with(|x| x.set(active));
            s.ss_start();
            objc::rc::autoreleasepool(|| {
                let cmd = self.q.new_command_buffer();
                s.encode(&self.d, cmd, &self.t, &v, Some(&session), true);
                assert!(!s.streaming());
                cmd.commit();
                cmd.wait_until_completed();
                assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
            });
            crate::apple::review::ACTIVE211.with(|x| x.set(""));
            if env::var_os("DYN_DEPTH31").is_some(){
                let z=read(&self.d,&self.q,&self.t.depth);
                let mirror=s.planar_encoded.then(||read(&self.d,&self.q,&self.t.mirror_depth));
                let validate=|b:&[u8]| {
                    let mut valid=0u64;
                    for b in b.chunks_exact(4) {
                        let v=f32::from_ne_bytes(b.try_into().unwrap());
                        assert!((0.0..=1.0).contains(&v),"bad depth");
                        valid+=u64::from(v>0.);
                    }
                    (hash(b),valid)
                };
                let (h,n)=validate(&z);
                let (r,m)=mirror.as_ref().map_or((0,0),|x|validate(x));
                assert!(n>0);
                eprintln!("Z31 {i} {h:016x} {n} {r:016x} {m}");
            }
            let a=s.ss_finish();
            eprintln!("SS07 frame {} {} {} {} {} {} {} {} {} {}",i,active,a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]);
            assert_eq!(a[3]+a[4],0,"SS07 invalid certificate, reject and retain hardware");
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
            assert!(self.rays);
            if let Some(h) = self.hit11.as_mut() {
                h.scene(&self.d, &self.q, label, case, &s, &mut self.failures);
            }
            let dir=PathBuf::from(env::var_os("DYN_SS_SRC").expect("a designated library is required"));
            let test_fail=env::var("DYN_SS_FAIL_REVISION").is_ok_and(|v| v==label);
            // A dropped table must select exactly the 217 pipelines, never the previous revision.
            let ready=if test_fail {false} else {s.ss_init(&self.d)};
            assert_eq!(ready,!test_fail && env::var_os("SS07_FAIL").is_none());
            let tr=&s.rt.as_ref().unwrap().1;
            let mut surf=H(0x5DEE_CE66_D1CE_4E5B);surf.eat(contents(tr.surface_buffer()));
            let mut packed=H(0x5DEE_CE66_D1CE_4E5B);packed.eat(contents(s.inputs.blocks_buffer()));
            eprintln!("DYN31 snapshot {label} points={:016x} mats={:016x} blocks={:016x} tris={}",tr.id31,surf.0,packed.0,tr.triangles());
            let grid=tr.solar_stamp();
            assert_eq!(grid.is_some(),ready);
            eprintln!("SS07 snapshot {label} {case} {stamp:016x} {} {ready}",grid.map_or("-".into(),|g|format!("{g:016x}")));
            let spatial = if env::var_os("DYN_SS_QUICK").is_some(){1u8}else{0u8};
            let mut swaps: Vec<(&'static str, Programs)>=Vec::new();
            let libs=if self.t.size[0]==2853 {vec!["hardware"]} else {vec!["clear_dusk","daylight"]};
            for lib in libs {
                if env::var_os("DYN_EXTERNAL_A").is_some() {
                    let base_path=env::var_os("DYN_BASE31").map(PathBuf::from).unwrap_or_else(||PathBuf::from("/Volumes/SkyArcStorage/Diagnostics/Metal217/proof/AA"));
                    let base=fs::read_to_string(base_path.join(format!("{lib}.metal"))).unwrap();
                    assert!(!base.contains("solar31(") && !base.contains("ssCount"));
                    eprintln!("ID31 base {label} {lib} {:016x}",hash(base.as_bytes()));
                    let mut direct=objc::rc::autoreleasepool(||Programs::experiment(&self.d,&base)).unwrap();
                    s.exchange211(lib,&mut direct);
                }
                let src=fs::read_to_string(dir.join(format!("{lib}.metal"))).unwrap();
                let expected=hash(src.as_bytes());
                let text=Scene::ss_code(lib,src,ready);
                if ready { assert_eq!(expected,hash(text.as_bytes()),"unexpected AA fallback"); }
                eprintln!("ID31 alt {label} {lib} {:016x} {}",hash(text.as_bytes()),ready);
                if test_fail {assert!(!text.contains("solar31("));}
                let pipes=objc::rc::autoreleasepool(||Programs::experiment(&self.d,&text)).expect("SS07 compile");
                swaps.push((lib,pipes));
            }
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
            // Direct A first in one process family and direct A last in the reverse family.
            // A,A and X,X give a matched control, without rebuilding any AS between slots.
            let reverse=env::var_os("DYN_REVERSE").is_some();
            let order=if reverse { [true,false,false,true] } else { [false,true,true,false] };
            let mut frames=Vec::new();
            let mut experiment=Vec::new();
            for (slot,&experimental) in order.iter().enumerate() {
                eprintln!("SS07 slot {label} {slot} {experimental}");
                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }
                s.invalidate_shadows();
                let v:Vec<Frame>=(0..SHOTS.len()).map(|i| self.one(&mut s,i)).collect();
                if experimental && ready && env::var_os("SS07_WINNERS").is_some() {
                    let n=s.visible31.as_ref().expect("missing winner buffer").issued.get();
                    assert!(n>0,"no winner pass");
                }
                if experimental { for (lib,other) in &mut swaps {s.exchange211(lib,other);} }
                let old=if experimental {&mut experiment} else {&mut frames};
                if old.is_empty(){*old=v;}else{
                    for (i,&(shot,..)) in SHOTS.iter().enumerate(){
                        self.compare(&format!("{label}:same-{}",if experimental{"alt"}else{"orig"}),shot,&old[i],&v[i],true);
                    }
                }
            }
            for (i,&(shot,..)) in SHOTS.iter().enumerate(){
                if spatial==1 && i<2 {
                    for (side,frame)in [("orig",&frames[i]),("alt",&experiment[i])] {
                        fs::write(self.out.join(format!("raw-{i}-{side}.bgra")),&frame.color).unwrap();
                        if let Some(m)=&frame.mirror {fs::write(self.out.join(format!("raw-{i}-{side}-mirror.bgra")),m).unwrap();}
                    }
                }
                self.compare(&format!("{label}:cross"),shot,&frames[i],&experiment[i],true);
            }
            // The quick probe is for single-process attribution only; it
            // cannot be substituted for a full rebuild or rollback test.
            if spatial==1 {
                return Some(Done {frames,stamp,pages,rt,ledger:s.revision.clone()});
            }
            // Keep the candidate installed during rollback and overlap checks.
            for (lib,other) in &mut swaps {s.exchange211(lib,other);}
            s.invalidate_shadows();
            let frames=experiment;
            eprintln!("SS07 extra {label}");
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
            if let Some(h) = self.hit11.as_mut() {
                h.recheck(&self.d, &self.q, label, &s, &mut self.failures);
            }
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
                hit11: hit11::State::from_env(&out, size[0] as f32 / size[1] as f32, &SHOTS.map(|(n, t, _, f)| (n, t, f))),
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
                    let mut other = Scene::build_world(&run.d, &run.q, Default::default(), Some(&revision(Case::Towers, 3)));
                    let other_ready=other.as_mut().unwrap().ss_init(&run.d);
                    assert_eq!(other_ready,env::var_os("SS07_FAIL").is_none());
                    eprintln!("SS07 resident second {}",other_ready);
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
            if env::var_os("DYN_SS_QUICK").is_some(){
                failures=std::mem::take(&mut run.failures);return;
            }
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
            if let Some(h) = run.hit11.as_mut() {
                h.finish(&mut run.failures);
            }
            failures = std::mem::take(&mut run.failures);
        });
        fs::write(out.join("failures.txt"), failures.join("\n") + "\n").unwrap();
        assert!(failures.is_empty(), "{failures:#?}");
    }
}
