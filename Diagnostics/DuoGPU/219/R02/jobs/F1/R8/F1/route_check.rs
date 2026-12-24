// CPU-only. host_check.py injects the original 218 selector and C03 picked()
// function with its two source reads mediated by ordinary().
use super::jf1_caps::{Command, PageKey, Pending, Plan, Publication, Upload};
use super::world::Tile;
use std::sync::Arc;

#[derive(PartialEq, Clone, Copy, Debug)]
enum TimeOfDay {
    Day,
    Dusk,
    Night,
    Sunset,
}
impl TimeOfDay {
    fn sun(self) -> Vec3 {
        Vec3([0., 1., 0.])
    }
}
#[derive(PartialEq)]
struct Vec3([f32; 3]);
impl Vec3 {
    fn from_slice(v: &[f32]) -> Self {
        Self([v[0], v[1], v[2]])
    }
}
#[derive(Clone, Copy)]
struct View {
    quality: u8,
    map: bool,
    preview: bool,
    rays: bool,
}
#[derive(Clone, Copy, Default)]
struct Uniforms {
    origin: [f32; 4],
    sun: [f32; 4],
    optics: [f32; 4],
    canopy_origin: [f32; 4],
    climate: [f32; 4],
    atmosphere: [f32; 4],
}

// ORIGINAL_GATES
struct Stats {
    library: u8,
}
struct Scene {
    view: Option<Programs>,
    rt: Option<(u8, ())>,
    raster: u8,
    daylight: Option<u8>,
    clear_dusk: Option<u8>,
    nocturnal: Option<u8>,
    experiment218: Stats,
}
impl Scene {
    fn select(
        &mut self,
        v: &View,
        time: TimeOfDay,
        map: bool,
        u: Uniforms,
        simulated_i2: bool,
        finite_vp: bool,
    ) -> Request {
        // ORIGINAL_HARDWARE
        // This copy only asks the 218 predicate if period inputs are canonical.
        // Original v and actual 218 program selection are unmodified.
        let valid = use_daylight(
            time,
            &View { quality: 1, ..*v },
            !map,
            hardware.is_some(),
            &u,
        );
        // ORIGINAL_DAY
        // A hypothetical wider selector, enabled only in the CPU fixture.
        let specialized =
            specialized || (simulated_i2 && v.quality == 2 && valid && self.daylight.is_some());
        // ORIGINAL_CLEAR
        // ORIGINAL_NIGHT
        // ORIGINAL_STATS
        assert_eq!(*pipes, self.experiment218.library);
        Request {
            view: self.view,
            selected: self.experiment218.library,
            quality: v.quality,
            main_day_or_dusk: valid
                && finite_vp
                && [
                    u.origin,
                    u.sun,
                    u.optics,
                    u.canopy_origin,
                    u.climate,
                    u.atmosphere,
                ]
                .iter()
                .flatten()
                .all(|v| v.is_finite()),
            pass: Pass::Main,
        }
    }
}

fn matrix() {
    use TimeOfDay::*;
    let mut count = 0;
    let mut hits = [[0usize; 6]; 4];
    for mask in 0..8192usize {
        let bit = |k: usize| mask & (1 << k) != 0;
        let mut scene = Scene {
            view: None,
            rt: (!bit(4)).then_some((1, ())),
            raster: 0,
            daylight: (!bit(5)).then_some(2),
            clear_dusk: (!bit(6)).then_some(3),
            nocturnal: (!bit(12)).then_some(4),
            experiment218: Stats { library: 0 },
        };
        for quality in 0..=3 {
            for time in [Day, Dusk, Night, Sunset] {
                let v = View {
                    quality,
                    map: bit(0),
                    preview: bit(1),
                    rays: !bit(2),
                };
                let mut u = Uniforms {
                    sun: [
                        0.,
                        1.,
                        0.,
                        match time {
                            Day => 1.,
                            Dusk => 0.24,
                            _ => 0.,
                        },
                    ],
                    optics: [1., 1., 0., 0.],
                    ..Uniforms::default()
                };
                if bit(7) {
                    u.origin[3] = 1.;
                }
                if bit(8) {
                    u.climate[0] = 1.;
                }
                if bit(9) {
                    u.canopy_origin[3] = 1.;
                }
                if bit(11) {
                    u.atmosphere[0] = 16000.;
                }
                let i2 = bit(10);
                let r = scene.select(&v, time, bit(3), u, i2, true);
                let valid = mask & 31 == 0 && matches!(time, Day | Dusk) && !bit(7) && !bit(9);
                let expected = if !valid || !matches!(quality, 1 | 2) {
                    0
                } else if bit(5) || (quality == 2 && !i2) {
                    if quality == 2 {
                        1
                    } else {
                        0
                    }
                } else if time == Dusk && !bit(8) && !bit(6) && !bit(11) {
                    3
                } else {
                    2
                };
                for lib in ALL {
                    let allow = r.allows(lib);
                    assert_eq!(
                        allow,
                        expected != 0 && lib_id(lib) == expected,
                        "{mask} {quality} {time:?}"
                    );
                    if allow {
                        hits[quality as usize][expected as usize] += 1;
                        assert!(!scene.select(&v, time, bit(3), u, i2, false).allows(lib));
                        for bad in 0..7 {
                            let mut x = u;
                            match bad {
                                0 => x.sun[0] = 1.,
                                1 => x.sun[3] = f32::NAN,
                                2 => x.sun[1] = -1.,
                                3 => x.optics[0] = 0.,
                                4 => x.origin[3] = f32::INFINITY,
                                5 => x.atmosphere[0] = f32::NAN,
                                _ => x.climate[0] = f32::INFINITY,
                            }
                            let invalid = scene.select(&v, time, bit(3), x, i2, true);
                            assert!(ALL.into_iter().all(|other| !invalid.allows(other)));
                        }
                    }
                    count += 1;
                }
            }
        }
    }
    assert_eq!(hits[1][1], 0);
    assert!(hits[1][2..=3].iter().chain(&hits[2][1..=3]).all(|n| *n > 0));
    println!("CPU gates {count}, synthetic accepted counts by actual library {hits:?}");
}

fn inventory() -> Vec<PageKey> {
    TILES
        .iter()
        .filter(|&&(_, _, i, _, _, _)| i == 0)
        .map(|&(district, slot, _, _, _, _)| PageKey {
            district,
            slot,
            upload: 1000 + slot as u64,
        })
        .collect()
}

fn city(ids: &[PageKey], zero: Option<u32>) -> Vec<Upload> {
    ids.iter()
        .map(|&id| {
            let mut tiles = Vec::new();
            let mut flags = Vec::new();
            let mut start = 0;
            for &(d, s, i, a, b, ok) in TILES {
                if (d, s) == (id.district, id.slot) {
                    assert_eq!(start, a);
                    assert_eq!(tiles.len(), i);
                    assert!(b > a && (b - a) % 3 == 0);
                    tiles.push(Tile { id: i, far: a..b });
                    flags.push(ok && zero != Some(s));
                    start = b;
                }
            }
            Upload::fixture(7, 23, id, tiles, flags)
        })
        .collect()
}

fn publish(zero: Option<u32>) -> Arc<Publication> {
    let ids = inventory();
    Publication::publish(7, 23, [7; 14], true, &ids, city(&ids, zero)).unwrap()
}

fn plan(p: &Arc<Publication>, r: Request) -> Plan {
    p.stage(
        r.permit().unwrap(),
        Command::register(true).unwrap(),
        |_, _| true,
    )
    .unwrap()
}

// Independent of the frozen flag replay. Small 22-page meshes exercise
// Page::build, including a real all-false proof after a material edit.
// Two synthetic triangles per tile. No claim about full-scene geometry.
fn material_edit(r: Request) {
    use super::jf1_caps::{Frame, Page};
    let mut prior: Option<(Arc<Publication>, Option<Pending>, super::jf1_caps::Key)> = None;
    for (world, glass) in [(8u64, false), (9, true), (10, false)] {
        let mut ids = inventory();
        let mut uploads = Vec::new();
        for id in &mut ids {
            id.upload = super::jf1_caps::generation();
            let mut tiles = Vec::new();
            let mut vertices = Vec::new();
            for &(d, s, i, _, _, _) in TILES {
                if (d, s) != (id.district, id.slot) {
                    continue;
                }
                let lo = vertices.len() as u32;
                tiles.push(Tile {
                    id: i,
                    far: lo..lo + 6,
                });
                let k = if glass && id.slot == 0 { 37. } else { 33. };
                vertices.extend([super::vertex(k); 6]);
            }
            let count = vertices.len() as u32;
            let ix: Vec<u32> = (0..count).collect();
            let table = Page::build(id.upload, &vertices, &ix, &tiles).unwrap();
            let flags = table.flags_cpu(id.upload, &tiles, count).unwrap();
            assert!(flags.iter().all(|&f| f == (!glass || id.slot != 0)));
            for visible in [false, true] {
                let mut a = Frame::default();
                a.encode(&tiles, None, |_| visible, |short, _| assert!(!short));
                assert_eq!(
                    (a.hidden_pages, a.zero_capability_pages, a.no_table),
                    (u64::from(!visible), 0, u64::from(visible))
                );
                assert!(!a.counts_valid());
            }
            uploads.push(Upload {
                world,
                table_generation: world + 21,
                key: *id,
                table: Some(table),
                tiles,
                count,
            });
        }
        let p = Publication::publish(world, world + 21, [world; 14], true, &ids, uploads).unwrap();
        if let Some((old, mut late, k)) = prior.take() {
            old.revoke();
            assert!(Pending::complete(&mut late, k.command, true, Some((k, &p))).is_none());
        }
        let reloaded = boot(Mode::On, Some(&p), |kind, _, _| {
            assert_eq!(kind, Kind::Companion);
            Ok(())
        })
        .unwrap();
        assert!(r.permit().is_none());
        let r = Request {
            view: Some(reloaded),
            ..r
        };
        let staged = plan(&p, r);
        let k = staged.key();
        let mut receipt = Pending::submit(staged, k, &p);
        let f = Pending::complete(&mut receipt, k.command, true, Some((k, &p))).unwrap();
        assert_eq!(
            (f.pages, f.visible_tiles, f.visible_triangles, f.no_table),
            (22, 455, 910, 0)
        );
        assert_eq!(
            (f.short_tiles, f.zero_capability_pages),
            if glass { (416, 1) } else { (455, 0) }
        );
        let delayed = plan(&p, r);
        let delayed_key = delayed.key();
        let mut pending = Pending::submit(delayed, delayed_key, &p);
        assert!(pending.is_some());
        if world < 10 {
            prior = Some((p, pending, delayed_key));
        } else {
            assert!(Pending::complete(
                &mut pending,
                delayed_key.command,
                false,
                Some((delayed_key, &p))
            )
            .is_none());
        }
    }
    println!("PASS synthetic meshes 22 pages x 3 generations, 33 -> 37 -> 33, 455 -> 416 -> 455 short tiles, stale receipts rejected");
}

fn multi_page(r: Request) {
    let ids = inventory();
    assert_eq!(ids.len(), 22);
    assert!(Command::register(false).is_none());
    for i in 0..ids.len() {
        for attack in 0..9 {
            let mut data = city(&ids, None);
            match attack {
                0 => {
                    data.remove(i);
                }
                1 => data[i].table = None,
                2 => data[i].key.upload += 1,
                3 => data[i].world -= 1,
                4 => data[i].table_generation -= 1,
                5 => data[i].count += 3,
                6 => data[i].tiles[0].id += 1,
                7 => data.swap(i, (i + 1) % ids.len()),
                _ => data[i].table = city(&ids, None).remove((i + 1) % ids.len()).table,
            }
            assert!(Publication::publish(7, 23, [7; 14], true, &ids, data).is_none());
        }
    }
    for i in 0..14 {
        let mut e = [7; 14];
        e[i] = 6;
        assert!(Publication::publish(7, 23, e, true, &ids, city(&ids, None)).is_none());
    }
    for ill in 0..6 {
        let mut x = inventory();
        let mut data = city(&x, None);
        match ill {
            0 => {
                x[1].upload = x[0].upload;
                data = city(&x, None);
            }
            1 => {
                x[0].upload = 0;
                data = city(&x, None);
            }
            2 => {
                x[0] = x[1];
                data = city(&x, None);
            }
            3 => {
                data.push(city(&x, None).remove(0));
            }
            4 => {
                data.truncate(1);
            }
            _ => (),
        }
        assert!(Publication::publish(7, 23, [7; 14], ill != 5, &x, data).is_none());
    }
    // Exact ordered ranges from all 22 pages, without allocating millions
    // of actual vertices. Check every Tile against the emitted run list.
    let p = publish(None);
    assert!(matches!(
        r.route(None, Command::register(true), |_, _| true),
        Decision::Reject
    ));
    assert!(matches!(
        r.route(Some(&p), Command::register(false), |_, _| true),
        Decision::Reject
    ));
    for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
        let other = Request { pass, ..r };
        assert!(matches!(
            other.route(Some(&p), Command::register(true), |_, _| panic!(
                "ineligible pass"
            )),
            Decision::A(_)
        ));
    }
    assert!(matches!(
        r.route(Some(&p), Command::register(true), |_, _| false),
        Decision::A(_)
    ));
    let revoked = publish(None);
    assert!(matches!(
        r.route(Some(&revoked), Command::register(true), |_, _| {
            revoked.revoke();
            true
        }),
        Decision::Reject
    ));
    let Decision::Short(valid) = r.route(Some(&p), Command::register(true), |_, _| true) else {
        panic!("expected short plan");
    };
    let mut it = valid.draws().iter();
    let mut current = None;
    for &(d, s, _, lo, hi, eligible) in TILES {
        if current.is_none() {
            current = it.next();
            assert_eq!(current.unwrap().2.start, lo);
        }
        let (id, short, range) = current.unwrap();
        assert_eq!((id.district, id.slot, *short), (d, s, eligible));
        assert!(range.end >= hi);
        if range.end == hi {
            current = None;
        }
    }
    assert!(it.next().is_none() && current.is_none());
    let key = valid.key();
    let mut ticket = Pending::submit(valid, key, &p);
    let f = Pending::complete(&mut ticket, key.command, true, Some((key, &p))).unwrap();
    assert_eq!(
        (f.pages, f.hidden_pages, f.zero_capability_pages, f.no_table),
        (22, 0, 0, 0)
    );
    assert_eq!(
        (
            f.visible_tiles,
            f.short_tiles,
            f.visible_triangles,
            f.short_triangles
        ),
        (455, 259, 8366240, 4021377)
    );
    assert!(Pending::complete(&mut ticket, key.command, true, Some((key, &p))).is_none());
    println!("22-page CPU all-visible model: {} tiles, {} short, {} runs, {} ordinary runs before splitting",
             f.visible_tiles,f.short_tiles,f.runs,f.baseline_runs);
    let mixed = publish(Some(0));
    for hide in [false, true] {
        let x = mixed
            .stage(
                r.permit().unwrap(),
                Command::register(true).unwrap(),
                |id, _| !hide || id.slot != 0,
            )
            .unwrap();
        assert!(x
            .draws()
            .iter()
            .all(|(id, short, _)| id.slot != 0 || !short));
        let k = x.key();
        let mut slot = Pending::submit(x, k, &mixed);
        let f = Pending::complete(&mut slot, k.command, true, Some((k, &mixed))).unwrap();
        assert_eq!(
            (f.pages, f.hidden_pages, f.zero_capability_pages, f.no_table),
            (22, u64::from(hide), 1, 0)
        );
        assert_eq!(f.visible_tiles, if hide { 416 } else { 455 });
    }
    assert!(mixed
        .stage(
            r.permit().unwrap(),
            Command::register(true).unwrap(),
            |_, _| false
        )
        .is_none());
    assert!(mixed
        .stage(
            r.permit().unwrap(),
            Command::register(true).unwrap(),
            |id, _| id.slot == 0
        )
        .is_none());
    // All credentials below look well formed. Binding to the actual ordinary
    // record, chosen companion and sealed full-source row must still reject them.
    for attack in 0..13 {
        let x = plan(&p, r);
        let mut k = x.key();
        let foreign = pair(Lib::Hardware, Mode::Split).unwrap();
        match attack {
            0 => k.binding.full_sha = foreign.full_sha,
            1 => k.binding.companion_sha = foreign.companion_sha,
            2 => k.binding.ordinary_sha = foreign.full_sha,
            3 => k.binding.origin = "other",
            4 => k.binding.library = 4,
            5 => k.quality = 0,
            6 => k.command = Command::register(true).unwrap().id(),
            7 => k.table += 1,
            8 => k.world += 1,
            9 => k.serial += 1,
            10 => k.binding = Binding::from_row(foreign, k.binding.resource),
            11 => k.binding.resource.0 += 1,
            _ => k.binding.resource.1 += 1,
        }
        if attack < 5 || attack >= 10 {
            assert!(!bound(k.binding));
        }
        assert!(Pending::submit(x, k, &p).is_none());
    }
    let x = plan(&p, r);
    let k = x.key();
    assert!(Pending::submit(x, k, &mixed).is_none());
    for failure in 0..7 {
        let current = publish(None);
        let plan = plan(&current, r);
        let original = plan.key();
        let mut k = original;
        if failure == 0 {
            current.revoke();
        }
        let mut ticket = Pending::submit(plan, k, &current);
        assert_eq!(ticket.is_none(), failure == 0);
        if failure == 1 {
            current.revoke();
        }
        if failure == 2 {
            k.command = Command::register(true).unwrap().id();
        }
        if failure == 3 {
            k.binding.companion_sha = "wrong";
        }
        let now = if failure == 4 { &mixed } else { &current };
        let got = Pending::complete(&mut ticket, k.command, failure != 5, Some((k, now)));
        assert_eq!(got.is_some(), failure == 6);
        assert_eq!(ticket.is_some(), failure == 2);
        if failure == 2 {
            assert!(Pending::complete(
                &mut ticket,
                original.command,
                true,
                Some((original, &current))
            )
            .is_some());
        }
        assert!(Pending::complete(
            &mut ticket,
            original.command,
            true,
            Some((original, &current))
        )
        .is_none());
    }
    let old = publish(None);
    let new = publish(None);
    let a = plan(&old, r);
    let b = plan(&new, r);
    let (ka, kb) = (a.key(), b.key());
    let mut ta = Pending::submit(a, ka, &old);
    let mut tb = Pending::submit(b, kb, &new);
    let held = Arc::downgrade(&old);
    old.revoke();
    drop(old);
    assert!(held.upgrade().is_some());
    assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &new))).is_some());
    assert!(Pending::complete(&mut ta, ka.command, true, Some((ka, &new))).is_none());
    assert!(held.upgrade().is_none());
    material_edit(r);
    println!("PASS 22 x 9 page faults, 14 dependency epochs, zero and hidden pages, 13 bad credentials, revocation and out-of-order completion");
}

fn frame_switches(programs: &Programs, case: usize) {
    let mut scene = Scene {
        view: Some(*programs),
        rt: Some((1, ())),
        raster: 0,
        daylight: programs.available[2].then_some(2),
        clear_dusk: programs.available[3].then_some(3),
        nocturnal: programs.available[4].then_some(4),
        experiment218: Stats { library: 0 },
    };
    let mut view = View {
        quality: 1,
        map: false,
        preview: true,
        rays: true,
    };
    let mut u = Uniforms {
        sun: [0., 1., 0., 1.],
        optics: [1., 1., 0., 0.],
        ..Uniforms::default()
    };
    let before = lab::seal();
    let distinct = programs.companion_seal;
    assert!(scene
        .select(&view, TimeOfDay::Day, true, u, false, true)
        .permit()
        .is_none());
    view.preview = false;
    for (time, q, i2, haze) in [
        (TimeOfDay::Day, 1, false, false),
        (TimeOfDay::Dusk, 1, false, false),
        (TimeOfDay::Dusk, 1, false, true),
        (TimeOfDay::Night, 1, false, false),
        (TimeOfDay::Day, 2, false, false),
        (TimeOfDay::Day, 2, true, false),
        (TimeOfDay::Dusk, 2, true, false),
        (TimeOfDay::Day, 1, false, false),
    ] {
        view.quality = q;
        u.sun[3] = match time {
            TimeOfDay::Day => 1.,
            TimeOfDay::Dusk => 0.24,
            _ => 0.,
        };
        u.atmosphere[0] = if haze { 16000. } else { 0. };
        let main = scene.select(&view, time, false, u, i2, true);
        if time == TimeOfDay::Night {
            assert_eq!(main.selected, if programs.available[4] { 4 } else { 1 });
        }
        let mut rev = u;
        rev.origin[3] = 1.;
        // Real sequence uses the same chosen pipes and rev before main.
        for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
            assert!(Request { pass, ..main }.permit().is_none());
        }
        assert!(scene
            .select(&view, time, false, rev, i2, true)
            .permit()
            .is_none());
        let permit = main.permit();
        let should = matches!(time, TimeOfDay::Day | TimeOfDay::Dusk)
            && matches!((q, main.selected), (1, 2 | 3) | (2, 1..=3))
            && distinct[main.selected as usize - 1].is_some();
        assert_eq!(permit.is_some(), should);
        if let Some(t) = permit {
            let p = publish(None);
            let x = p
                .stage(t, Command::register(true).unwrap(), |_, _| true)
                .unwrap();
            let k = x.key();
            let mut pending = Pending::submit(x, k, &p);
            assert!(Pending::complete(&mut pending, k.command, true, Some((k, &p))).is_some());
        }
        assert_eq!(lab::actual(), "A");
        assert_eq!(lab::partial(), "");
        assert_eq!(lab::seal(), before);
        assert_eq!(programs.companion_seal, distinct);
    }
    if case == 0 {
        multi_page(scene.select(&view, TimeOfDay::Day, false, u, false, true));
    }
}

pub(super) fn exercise(case: usize) {
    if case == 0 {
        matrix();
    }
    let mode = match case {
        1 => Mode::Split,
        2 => Mode::Off,
        _ => Mode::On,
    };
    lab::init(
        &[
            "--experiment219".into(),
            if case == 12 { "F" } else { "A" }.into(),
        ],
        true,
    );
    if case == 12 {
        // Reproduce R4's mixed-origin metadata bug only in this throw-away
        // process. The new boot must reject the ordinary variant request.
        assert!(boot(mode, None, |_, _, _| panic!("no build")).is_err());
        let d = pair(Lib::Daylight, Mode::On).unwrap();
        assert!(lab::freeze(
            Lib::Daylight,
            Pick {
                src: d.full,
                origin: "F",
                sha: d.full_sha,
                note: ""
            }
        ));
        assert!(lab::freeze(
            Lib::Nocturnal,
            Pick {
                src: A_INPUT[4].0,
                origin: "A",
                sha: A_INPUT[4].1,
                note: "missing"
            }
        ));
        assert_eq!(lab::actual(), "F*");
        assert_eq!(lab::partial(), "missing");
        println!(
            "case 12 historical negative only: mixed origins -> F* / missing; new boot rejected"
        );
        return;
    }
    if case == 13 {
        assert!(lab::freeze(
            Lib::Hardware,
            Pick {
                src: "bad",
                origin: "A",
                sha: A_INPUT[1].1,
                note: ""
            }
        ));
    }
    let mut events = Vec::new();
    let result = boot(mode, None, |kind, lib, src| {
        events.push((kind, lib));
        let id = lib_id(lib) as usize;
        if kind == Kind::Ordinary {
            assert_eq!(src, A_INPUT[id].0);
            if case == 10 && id == 1 {
                assert!(lab::freeze(
                    lib,
                    Pick {
                        src: "bad",
                        origin: "F",
                        sha: "bad",
                        note: ""
                    }
                ));
            }
            if case == 11 && id == 1 {
                assert!(lab::freeze(
                    lib,
                    Pick {
                        src: "bad",
                        origin: "A",
                        sha: A_INPUT[id].1,
                        note: ""
                    }
                ));
            }
            if matches!(
                (case, id),
                (3 | 37, 4) | (4, 4 | 5) | (5, 2) | (6, 3) | (9, 1)
            ) {
                return Err("CPU ordinary refusal".into());
            }
        } else {
            panic!("companion built before resources");
        }
        Ok(())
    });
    if matches!(case, 9..=11 | 13 | 14) {
        assert!(result.is_err());
        if case == 14 {
            assert!(checked_fallback(Lib::ClearDusk, A_INPUT[3].0).is_err());
            assert!(events.is_empty() && ALL.iter().all(|&l| lab::lib_sha(lib_id(l)).is_empty()));
        }
        if case == 13 {
            assert!(events.is_empty());
        }
        println!(
            "case {case} refused safely, build attempts {}",
            events.len()
        );
        return;
    }

    let ordinary = result.unwrap();
    let city = publish(None);
    assert_eq!(ordinary.companion_seal, [None; 3]);
    assert_eq!(
        boot(mode, Some(&city), never).unwrap().companion_seal,
        [None; 3]
    );
    let pre = lab::seal();
    lab::freeze_resources([22, 455, 259, 8366240, 4021377]);
    let before = lab::seal();
    assert_ne!(pre, before);
    let mismatched = if mode == Mode::Off {
        Mode::On
    } else {
        Mode::Off
    };
    let wrong = boot(mismatched, Some(&city), never).unwrap();
    assert_plain(wrong, &city);
    if case >= 24 {
        closing_cases(case, city, wrong, ordinary);
        return;
    }
    if case >= 15 {
        generation_cases(case, &city, before);
        return;
    }
    let p = boot(mode, Some(&city), |kind, lib, src| {
        assert_eq!(kind, Kind::Companion);
        events.push((kind, lib));
        let row = pair(lib, mode).unwrap();
        assert_eq!(src, row.companion);
        assert_ne!(src, row.full);
        assert_eq!(src.matches("fragment ").count(), 1);
        if (case == 7 && lib == Lib::Daylight) || case == 8 {
            return Err("CPU companion refusal".into());
        }
        Ok(())
    })
    .unwrap();
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    for (i, lib) in ALL.into_iter().enumerate() {
        assert_eq!(lib_id(lib) as usize, i);
        assert_eq!(
            lab::actual_for(i as u8),
            if p.available[i] { "A" } else { "-" }
        );
        if (1..=3).contains(&i) {
            assert_eq!(
                p.companion_seal[i - 1].is_some(),
                p.available[i] && mode != Mode::Off && !matches!(case, 7 | 8)
            );
        }
    }
    match case {
        3 => assert!(!p.available[4] && p.available[5]),
        4 => assert!(!p.available[4] && !p.available[5]),
        5 => assert!(!p.available[2] && !p.available[3]),
        6 => assert!(p.available[2] && !p.available[3]),
        7 | 8 => assert_plain(p, &city),
        _ => (),
    }
    assert_eq!(boot(mode, Some(&city), never).unwrap(), p);
    let other = boot(mismatched, Some(&city), never).unwrap();
    assert_plain(other, &city);
    assert_eq!(boot(mode, Some(&city), never).unwrap(), p);
    frame_switches(&p, case);
    assert_eq!(lab::seal(), before);
    let loaded: Vec<u8> = p
        .companion_seal
        .iter()
        .flatten()
        .map(|b| b.library)
        .collect();
    println!("case {case} mode {mode:?} actual A partial empty ordinary_seal {before} companion_ids {loaded:?}");
}

fn never(_: Kind, _: Lib, _: &str) -> Result<(), String> {
    panic!("unexpected rebuild")
}
fn side_only(kind: Kind, _: Lib, _: &str) -> Result<(), String> {
    assert_eq!(kind, Kind::Companion);
    Ok(())
}
fn request(p: Programs) -> Request {
    Request {
        view: Some(p),
        selected: 2,
        quality: 1,
        main_day_or_dusk: true,
        pass: Pass::Main,
    }
}
fn plain_request(p: Programs) -> Request {
    if p.available[2] {
        request(p)
    } else {
        Request {
            selected: 1,
            quality: 2,
            ..request(p)
        }
    }
}
fn plain_plan(r: Request, scene: &Arc<Publication>) -> super::jf1_caps::PlainPlan {
    let Decision::A(plan) = r.route(Some(scene), Command::register(true), |_, _| {
        panic!("unexpected short path")
    }) else {
        panic!("expected verified A plan");
    };
    plan
}
fn rejected(r: Request, scene: &Arc<Publication>) {
    assert!(matches!(
        r.route(Some(scene), Command::register(true), |_, _| panic!(
            "rejected input must not stage"
        )),
        Decision::Reject
    ));
}
fn assert_plain(p: Programs, scene: &Arc<Publication>) {
    assert_eq!(p.companion_seal, [None; 3]);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    assert!(p.available[0] && p.available[1]);
    let r = plain_request(p);
    assert!(r.permit().is_none());
    let plan = plain_plan(r, scene);
    let key = plan.key();
    let mut pending = plan.submit(key, scene);
    assert!(Pending::complete_plain(
        &mut pending,
        key.command,
        true,
        Some((key, scene))
    ));
    assert!(pending.is_none());
}
fn inert(p: Programs, scene: &Arc<Publication>) {
    assert_eq!(p.companion_seal, [None; 3]);
    rejected(plain_request(p), scene);
}
fn next_epoch(world: u64, table: u64) -> Arc<Publication> {
    let ids = inventory();
    let mut uploads = city(&ids, None);
    for page in &mut uploads {
        page.world = world;
        page.table_generation = table;
    }
    Publication::publish(world, table, [world; 14], true, &ids, uploads).unwrap()
}
fn generation_cases(case: usize, old: &Arc<Publication>, before: String) {
    let newer = next_epoch(7, 24);
    let newest = next_epoch(8, 25);
    let mut calls = 0;
    let trial = prepare(
        Mode::On,
        Some(old),
        |lib, m| match (case, lib) {
            (15, _) | (16, Lib::Daylight) => None,
            (17, Lib::Daylight) => pair(lib, Mode::Split),
            (18, Lib::ClearDusk) => pair(Lib::Hardware, m),
            _ => pair(lib, m),
        },
        |kind, lib, src| {
            assert_eq!(kind, Kind::Companion);
            assert_eq!(src, pair(lib, Mode::On).unwrap().companion);
            calls += 1;
            match (case, calls) {
                (19, 3) => return Err("last slot failed".into()),
                (20, 1) => old.revoke(),
                (21, 1) => {
                    // A reservation is ordinary-only, and a later completion wins.
                    assert_plain(boot(Mode::On, Some(old), never).unwrap(), old);
                    let next = boot(Mode::On, Some(&newer), side_only).unwrap();
                    assert!(request(next).permit().is_some());
                }
                (22, 1) => {
                    // A seal drift is not a missing sidecar. Do not accept A.
                    assert!(lab::freeze(
                        Lib::Night,
                        Pick {
                            src: A_INPUT[5].0,
                            origin: "A",
                            sha: A_INPUT[5].1,
                            note: ""
                        }
                    ));
                }
                _ => (),
            }
            Ok(())
        },
    );
    if case == 22 {
        assert!(trial.is_err());
        assert_ne!(lab::seal(), before);
        assert!(boot(Mode::On, Some(&newer), never).is_err());
        println!("case 22 PASS integrity drift stops ordinary and companion");
        return;
    }
    let first = trial.unwrap();
    if case == 23 {
        // Do not let a revoked A/companion receipt through on a new resource
        // merely because the process SHA, counts and library are unchanged.
        let r = request(first);
        let staged = plan(old, r);
        let key = staged.key();
        let mut pending = Pending::submit(staged, key, old);
        assert!(pending.is_some());
        let unsubmitted = plan(old, r);
        let k = unsubmitted.key();
        let old_permit = r.permit().unwrap();
        assert!(newer
            .stage(
                r.permit().unwrap(),
                Command::register(true).unwrap(),
                |_, _| true
            )
            .is_none());
        let mut changed = false;
        assert!(old
            .stage(old_permit, Command::register(true).unwrap(), |_, _| {
                if !changed {
                    changed = true;
                    assert_plain(boot(Mode::Split, Some(&newer), never).unwrap(), &newer);
                }
                true
            })
            .is_none());
        assert!(changed);
        assert!(r.permit().is_none());
        assert!(Pending::submit(unsubmitted, k, old).is_none());
        assert!(Pending::complete(&mut pending, key.command, true, Some((key, old))).is_none());
        assert!(pending.is_none());
    } else {
        if matches!(case, 20 | 21) {
            inert(first, old);
        } else {
            assert_plain(first, old);
        }
        assert_eq!(calls, [0, 1, 1, 2, 3, 1, 1][case - 15]);
    }
    let old_view = boot(Mode::On, Some(old), never).unwrap();
    if matches!(case, 20 | 21 | 23) {
        inert(old_view, old);
    } else {
        assert_plain(old_view, old);
    }
    // A new serial alone never authorizes retry or revives a stale request.
    let same_generation = next_epoch(7, 23);
    let same_view = boot(Mode::On, Some(&same_generation), never).unwrap();
    if matches!(case, 21 | 23) {
        inert(same_view, &same_generation);
    } else {
        assert_plain(same_view, &same_generation);
    }
    let mut retried = 0;
    let next = boot(Mode::On, Some(&newer), |kind, l, s| {
        retried += 1;
        side_only(kind, l, s)
    })
    .unwrap();
    assert_eq!(retried, if case == 21 { 0 } else { 3 });
    assert!(next.companion_seal.iter().all(Option::is_some));
    assert_eq!(boot(Mode::On, Some(&newer), never).unwrap(), next);
    assert_plain(boot(Mode::Off, Some(&newer), never).unwrap(), &newer);
    assert!(request(next).permit().is_some());
    let short = plan(&newer, request(next));
    let k = short.key();
    let mut receipt = Pending::submit(short, k, &newer);
    assert!(Pending::complete(&mut receipt, k.command, true, Some((k, &newer))).is_some());
    inert(boot(Mode::On, Some(old), never).unwrap(), old);
    let last = boot(Mode::On, Some(&newest), side_only).unwrap();
    assert!(request(last).permit().is_some());
    assert!(request(next).permit().is_none());
    inert(boot(Mode::On, Some(&newer), never).unwrap(), &newer);
    assert_eq!(lab::seal(), before);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    println!("case {case} PASS attempts {calls} retry {retried} epochs 7/23 7/24 8/25, A unchanged, stale refused");
}

// Ordinary drift cancels any not-yet-submitted work, even after a successful
// sidecar build. Actual and partial alone still appear healthy in this case.
fn drift() {
    let before = lab::seal();
    assert!(lab::freeze(
        Lib::Night,
        Pick {
            src: A_INPUT[5].0,
            origin: "A",
            sha: A_INPUT[5].1,
            note: "",
        }
    ));
    assert_ne!(lab::seal(), before);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    assert!(healthy(ORDINARY.get().unwrap()).is_err());
}

fn closing_cases(case: usize, scene: Arc<Publication>, plain: Programs, early: Programs) {
    let good = boot(Mode::On, Some(&scene), side_only).unwrap();
    let short = request(good);
    let fallback = request(plain);
    let cmd = || Command::register(true);
    let other = || cmd().unwrap().id();
    let alternate = publish(None);
    assert_plain(plain, &scene);
    let outcome = match case {
        24 => {
            assert!(short.permit().is_some());
            drift();
            rejected(short, &scene);
            "prepared view lost A before route"
        }
        25 => {
            let mut first = true;
            let d = short.route(Some(&scene), cmd(), |_, _| {
                if first {
                    first = false;
                    drift();
                }
                true
            });
            assert!(!first && matches!(d, Decision::Reject));
            "A drift inside visibility callback"
        }
        26 => {
            drift();
            rejected(fallback, &scene);
            for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
                rejected(Request { pass, ..short }, &scene);
            }
            "empty slot and non-main passes lose A"
        }
        27 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            drift();
            assert!(a.submit(ka, &scene).is_none());
            assert!(Pending::submit(b, kb, &scene).is_none());
            "A and short rejected at submit"
        }
        28 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            let mut ta = a.submit(ka, &scene);
            let mut tb = Pending::submit(b, kb, &scene);
            assert!(ta.is_some() && tb.is_some());
            drift();
            assert!(!Pending::complete_plain(
                &mut ta,
                ka.command,
                true,
                Some((ka, &scene))
            ));
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &scene))).is_none());
            assert!(ta.is_none() && tb.is_none());
            "drift after submit discards both results"
        }
        29 => {
            rejected(request(early), &scene);
            rejected(
                Request {
                    view: None,
                    ..fallback
                },
                &scene,
            );
            rejected(
                Request {
                    selected: 5,
                    ..fallback
                },
                &scene,
            );
            rejected(
                Request {
                    selected: u8::MAX,
                    ..fallback
                },
                &scene,
            );
            let mut modified = plain;
            modified.available[1] = false;
            rejected(request(modified), &scene);
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            assert!(a.submit(k, &alternate).is_none());
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            let newer = next_epoch(7, 24);
            assert_plain(boot(Mode::Off, Some(&newer), never).unwrap(), &newer);
            assert!(a.submit(k, &scene).is_none());
            rejected(fallback, &scene);
            rejected(fallback, &newer);
            rejected(short, &scene);
            "missing view library unsealed early view and stale epoch"
        }
        30 => {
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            scene.revoke();
            assert!(a.submit(k, &scene).is_none());
            rejected(fallback, &scene);
            rejected(short, &scene);
            assert!(matches!(
                fallback.route(None, cmd(), |_, _| false),
                Decision::Reject
            ));
            assert!(matches!(
                fallback.route(Some(&alternate), None, |_, _| false),
                Decision::Reject
            ));
            "scene revoked or no registered terminal"
        }
        31 => {
            let a = plan(&scene, short);
            let b = plan(&alternate, short);
            let (ka, kb) = (a.key(), b.key());
            assert_ne!(ka.command, kb.command);
            let mut ta = Pending::submit(a, ka, &scene);
            let mut tb = Pending::submit(b, kb, &alternate);
            let weak = Arc::downgrade(&scene);
            scene.revoke();
            drop(scene);
            assert_eq!(weak.strong_count(), 1);
            // Wrong callback, even with superficially matching data.
            assert!(Pending::complete(&mut ta, kb.command, true, Some((ka, &alternate))).is_none());
            assert!(Pending::complete(&mut tb, ka.command, false, None).is_none());
            assert!(ta.is_some() && tb.is_some() && weak.upgrade().is_some());
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &alternate))).is_some());
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &alternate))).is_none());
            assert!(Pending::complete(&mut ta, kb.command, true, Some((kb, &alternate))).is_none());
            assert!(weak.upgrade().is_some());
            assert!(Pending::complete(&mut ta, ka.command, true, Some((ka, &alternate))).is_none());
            assert!(weak.upgrade().is_none() && ta.is_none());
            assert!(Pending::complete(&mut ta, ka.command, false, None).is_none());
            "two commands reversed wrong duplicate revoked Weak 1->1->0"
        }
        32 => {
            let a = plan(&scene, short);
            let k = a.key();
            let mut t = Pending::submit(a, k, &scene);
            for success in [false, true] {
                assert!(Pending::complete(&mut t, other(), success, Some((k, &scene))).is_none());
                assert!(t.is_some());
            }
            assert!(Pending::complete(&mut t, k.command, true, Some((k, &scene))).is_some());
            assert!(Pending::complete(&mut t, k.command, true, Some((k, &scene))).is_none());
            "foreign failure and success keep valid slot for exactly one result"
        }
        33 => {
            for fault in 0..4 {
                let owner = publish(None);
                let a = plan(&owner, short);
                let k = a.key();
                let mut t = Pending::submit(a, k, &owner);
                let weak = Arc::downgrade(&owner);
                drop(owner);
                assert!(Pending::complete(&mut t, other(), false, None).is_none());
                assert_eq!(weak.strong_count(), 1);
                let mut observed = k;
                if fault == 2 {
                    observed.command = other();
                }
                if fault == 3 {
                    observed.binding.origin = "bad";
                }
                let live = weak.upgrade().unwrap();
                let data = (fault != 1).then_some((observed, &*live));
                assert!(Pending::complete(&mut t, k.command, fault != 0, data).is_none());
                drop(live);
                assert!(weak.upgrade().is_none() && t.is_none());
            }
            "matching terminal retires failed absent or corrupt readback without output"
        }
        34 => {
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            let mut t = a.submit(k, &scene);
            let weak = Arc::downgrade(&scene);
            let next = next_epoch(8, 25);
            assert_plain(boot(Mode::Off, Some(&next), never).unwrap(), &next);
            drop(scene);
            assert!(!Pending::complete_plain(&mut t, other(), false, None));
            assert!(t.is_some() && weak.upgrade().is_some());
            let live = weak.upgrade().unwrap();
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &live))
            ));
            drop(live);
            assert!(weak.upgrade().is_none() && t.is_none());
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &next))
            ));
            "ordinary wrong terminal held stale epoch retires without writeback"
        }
        35 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            let mut ta = a.submit(ka, &scene);
            let mut tb = Pending::submit(b, kb, &scene);
            let weak = Arc::downgrade(&scene);
            drop(scene);
            assert_eq!(weak.strong_count(), 2);
            assert!(!Pending::complete_plain(&mut ta, kb.command, false, None));
            assert!(Pending::complete(&mut tb, ka.command, true, None).is_none());
            assert_eq!(weak.strong_count(), 2);
            assert!(Pending::complete(&mut tb, kb.command, false, None).is_none());
            assert_eq!(weak.strong_count(), 1);
            assert!(Pending::complete(&mut tb, kb.command, false, None).is_none());
            let live = weak.upgrade().unwrap();
            assert!(Pending::complete_plain(
                &mut ta,
                ka.command,
                true,
                Some((ka, &live))
            ));
            drop(live);
            assert!(weak.upgrade().is_none());
            "shared publication failed short plus live ordinary Weak 2->2->1->0"
        }
        36 | 37 => {
            for lib in [Lib::Night, Lib::Nocturnal] {
                for mode in [Mode::On, Mode::Split, Mode::Off] {
                    assert!(pair(lib, mode).is_none());
                }
                let id = lib_id(lib);
                assert_eq!(
                    good.available[id as usize],
                    id == if case == 36 { 4 } else { 5 }
                );
                for pass in [Pass::Main, Pass::Dry, Pass::Wet, Pass::Shadow] {
                    for daylight in [false, true] {
                        let night = Request {
                            selected: id,
                            main_day_or_dusk: daylight,
                            pass,
                            ..short
                        };
                        assert!(night.permit().is_none());
                        if good.available[id as usize] {
                            let plan = plain_plan(night, &scene);
                            let key = plan.key();
                            let mut t = plan.submit(key, &scene);
                            assert!(Pending::complete_plain(
                                &mut t,
                                key.command,
                                true,
                                Some((key, &scene))
                            ));
                        } else {
                            rejected(night, &scene);
                        }
                    }
                }
            }
            let dynamic = Request {
                selected: 1,
                quality: 2,
                main_day_or_dusk: false,
                ..short
            };
            assert!(dynamic.permit().is_none());
            let _ordinary = plain_plan(dynamic, &scene);
            if case == 36 {
                "Nocturnal ordinary only no night pair"
            } else {
                "Night fallback ordinary only no night pair"
            }
        }
        38 => {
            for r in [
                Request {
                    pass: Pass::Wet,
                    ..fallback
                },
                Request {
                    quality: 2,
                    ..fallback
                },
                Request {
                    selected: 1,
                    ..fallback
                },
            ] {
                let p = plain_plan(fallback, &scene);
                let mut forged = plain_plan(r, &scene).key();
                forged.command = p.key().command;
                assert!(p.submit(forged, &scene).is_none());
            }
            let p = plain_plan(fallback, &scene);
            let k = p.key();
            let mut t = p.submit(k, &scene);
            assert!(t.is_some());
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &alternate))
            ));
            assert!(t.is_none());
            "A pass quality selected library and same epoch different serial rejected"
        }
        39 => {
            let next = next_epoch(8, 25);
            let mut changed = false;
            let d = short.route(Some(&scene), cmd(), |_, _| {
                if !changed {
                    changed = true;
                    let newer = boot(Mode::On, Some(&next), side_only).unwrap();
                    assert!(request(newer).permit().is_some());
                }
                true
            });
            assert!(changed && matches!(d, Decision::Reject));
            rejected(short, &scene);
            rejected(fallback, &scene);
            let current = boot(Mode::Off, Some(&next), never).unwrap();
            assert_plain(current, &next);
            "overtaken visibility callback cannot fall back to stale A"
        }
        40 => {
            for slot in 0..3 {
                let mut changed = good;
                changed.companion_seal[slot] = good.companion_seal[(slot + 1) % 3];
                for selected in 1..=3 {
                    let r = Request {
                        view: Some(changed),
                        selected,
                        quality: 2,
                        ..short
                    };
                    assert!(r.permit().is_none());
                    let a = plain_plan(r, &scene);
                    let k = a.key();
                    let mut t = a.submit(k, &scene);
                    assert!(Pending::complete_plain(
                        &mut t,
                        k.command,
                        true,
                        Some((k, &scene))
                    ));
                }
            }
            "wrong live companion in one slot invalidates all three without losing A"
        }
        _ => unreachable!(),
    };
    println!("case {case} PASS {outcome}");
}
