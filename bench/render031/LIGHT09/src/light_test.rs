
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
