//! Independent CPU test of Registry::apply / land / publish. Run with
//! rustc --edition=2021 --test -O. The fixture never opens a GPU device.
mod geometry;
#[path = "../../../../graphics/src/world/proxy.rs"]
#[allow(dead_code)]
mod proxy;

use geometry::*;
use proxy::*;
use std::collections::{BTreeMap, BTreeSet};

// graphics/src/world/lighting/period.rs. These are light-only edits to an
// isolated fixture; the production route and its weather are untouched.
const DAY: V = [0.63, 0.92, 0.42];
const DUSK: V = [-0.46, 0.162, -1.];
const TWILIGHT: V = [-0.285, -0.038128457, -1.];
const RECEIVERS: [(u64, Effect); 9] = [
    (NEIGHBOUR, Effect::Shadow),
    (DISTANT, Effect::Shadow),
    (GLASS, Effect::Reflection),
    (WATER, Effect::Reflection),
    (DIFFUSE, Effect::Indirect),
    (CONTROL, Effect::Texture),
    (CONTROL, Effect::Shadow),
    (FAR_WALL, Effect::Indirect),
    (FAR_GLASS, Effect::Reflection),
];

fn direction(v: V) -> [f32; 3] {
    unit(v).map(|x| x as f32)
}

fn sample(s: &Scene, id: u64, effect: Effect, sun: V) -> Hit {
    let reach = Reach::default();
    match effect {
        Effect::Shadow => s.shadow(id, sun),
        Effect::Reflection => s.mirror(id, sun, reach.reflection_m.into()),
        Effect::Indirect => s.indirect(id, sun, reach.indirect_m.into()),
        Effect::Texture => s.texture(id),
        _ => unreachable!(),
    }
}

type Job = (Ticket, Proxy);
struct World {
    reg: Registry,
    // Full authoring data and the revision-addressed render table are
    // separate. An unrefreshed transform or albedo must fail the comparison.
    authored: BTreeMap<u64, Box3>,
    versions: BTreeMap<(u64, u64), Box3>,
    cached: BTreeMap<(u64, Effect), Hit>,
    sun: [f32; 3],
    frame: u64,
    errors: BTreeSet<String>,
    recomputed: usize,
    reused: usize,
    excess: usize,
    stale: usize,
    verbose: bool,
}

impl World {
    fn new(verbose: bool) -> Self {
        let sun = direction(DAY);
        let mut w = Self {
            reg: Registry::new(sun, Reach::default()),
            authored: BTreeMap::new(),
            versions: BTreeMap::new(),
            cached: BTreeMap::new(),
            sun,
            frame: 0,
            errors: BTreeSet::new(),
            recomputed: 0,
            reused: 0,
            excess: 0,
            stale: 0,
            verbose,
        };
        for block in blocks() {
            w.apply("seed", Change::Add(block.object()));
            let t = w.reg.request(block.id).unwrap();
            assert_eq!(w.reg.land(t, Ok(block.build())), Landing::Accepted);
        }
        w.check("base", &Impact::default());
        w
    }

    fn apply(&mut self, name: &str, change: Change) -> Impact {
        let mut impact = self.reg.apply(change);
        match change {
            Change::Add(o) => {
                let b = blocks().into_iter().find(|b| b.id == o.id).unwrap();
                assert_eq!(b.bounds, o.bounds);
                self.authored.insert(b.id, b);
            }
            Change::Remove(id) => {
                self.authored.remove(&id).unwrap();
            }
            Change::Move { id, bounds } | Change::Deform { id, bounds } => {
                let b = self.authored.get_mut(&id).unwrap();
                assert_eq!(impact.region, Some(b.bounds.union(bounds)));
                b.bounds = bounds;
            }
            Change::Material(id) => self.authored.get_mut(&id).unwrap().tint = 0.36,
            Change::Sun(sun) => self.sun = sun,
        }
        for (&id, &rev) in &impact.new_revision {
            assert!(self
                .versions
                .insert((id, rev), self.authored[&id])
                .is_none());
        }
        impact.affected.sort();
        impact.reused.sort();
        if self.verbose {
            println!("EDIT {name} {change:?} {impact:?}");
        }
        impact
    }

    fn full(&self) -> Scene {
        let mut s = Scene::default();
        for b in self.authored.values() {
            s.append(*b, None);
        }
        s
    }

    fn snapshot(&mut self) -> Snapshot {
        self.frame += 1;
        // Only for an exact local cuboid fixture. Two conservative near
        // bounds below every probe distance exercise the selector, not LOD.
        let sun_y = self.sun[1];
        self.reg.publish(self.frame, 1, |_, _| {
            Some(Evidence {
                frame: 0,
                object: 0,
                view_id: 0,
                view: View::UpscaledFlight,
                effect: Effect::Visual,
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

    fn from_snapshot(&self, snap: &Snapshot) -> (Scene, Scene) {
        let (mut raster, mut rays) = (Scene::default(), Scene::default());
        for it in &snap.items {
            let b = self.versions[&(it.object, it.revision)];
            let append = |s: &mut Scene, effect| {
                let p = match it.tier(effect) {
                    Tier::Full => None,
                    Tier::Proxy => Some(it.proxy.as_deref().unwrap()),
                    Tier::Hidden => panic!("no occlusion proof in fixture"),
                };
                s.append(b, p);
            };
            assert_eq!(it.tier(Effect::Shadow), it.tier(Effect::Ray));
            assert_eq!(it.tier(Effect::Reflection), it.tier(Effect::Ray));
            append(&mut raster, Effect::Visual);
            append(&mut rays, Effect::Ray);
        }
        (raster, rays)
    }

    fn check(&mut self, name: &str, impact: &Impact) -> Snapshot {
        let sun = unit(self.sun.map(f64::from));
        let mut last = None;
        for phase in 1..=9 {
            let snap = self.snapshot();
            assert_eq!(snap.change, self.reg.change_id());
            assert_eq!(
                snap.items.iter().map(|it| it.object).collect::<Vec<_>>(),
                self.authored.keys().copied().collect::<Vec<_>>()
            );
            let (visual, rays) = self.from_snapshot(&snap);
            let full = self.full();
            let (pixel, ray, reference) = (visual.raster(), rays.primary(), full.primary());
            assert!(
                pixel.agrees(reference) && ray.agrees(reference) && full.raster().agrees(reference),
                "{name} mismatch {pixel:?} {ray:?} {reference:?}"
            );
            let log = self.verbose && matches!(phase, 1 | 8 | 9);
            if log {
                let tier = snap
                    .items
                    .iter()
                    .find(|it| it.object == TOWER)
                    .map(|it| (it.revision, it.tier(Effect::Visual), it.tier(Effect::Ray)));
                println!("FRAME {name} phase={phase} change={} snapshot={} sun={sun:?} tower={tier:?} pixel={pixel:?} rt={ray:?} reference={reference:?}",snap.change,snap.id);
            }
            for key @ (id, effect) in RECEIVERS {
                let dirty = impact
                    .affected
                    .iter()
                    .any(|&(i, e, _)| i == id && e == effect);
                let dynamic = sample(&rays, id, effect, sun);
                let reference = sample(&full, id, effect, sun);
                assert!(
                    dynamic.agrees(reference),
                    "{name} dynamic mismatch {key:?} {dynamic:?} {reference:?}"
                );
                // Only explicit registry impacts may refresh a pre-existing
                // cache. Never repair it using the oracle or scene revision.
                let update = !self.cached.contains_key(&key) || (phase == 1 && dirty);
                if update {
                    if id == CONTROL && self.cached.contains_key(&key) {
                        assert_ne!(effect, Effect::Texture, "invariant texture invalidated");
                        if !impact.affected.contains(&(id, effect, Reason::SunMoved)) {
                            self.excess += 1;
                            if self.verbose {
                                println!("EXCESS {name} {key:?}");
                            }
                        }
                    }
                    self.cached.insert(key, dynamic);
                    self.recomputed += 1;
                } else {
                    self.reused += 1;
                }
                let cached = self.cached[&key];
                let ok = cached.agrees(reference);
                if !ok {
                    self.errors.insert(format!("{name}/{id}/{effect:?}"));
                }
                if self.verbose {
                    println!("ROW {name},{phase},{},{},{id},{effect:?},{dirty},{update},{},{},{},{:.9},{:.9},{},{},{},{:.9},{:.9},{},{},{},{:.9},{:.9},{ok}",
                        snap.change,snap.id,cached.id,cached.primitive,cached.face,cached.distance,cached.value,
                        dynamic.id,dynamic.primitive,dynamic.face,dynamic.distance,dynamic.value,
                        reference.id,reference.primitive,reference.face,reference.distance,reference.value);
                }
            }
            last = Some(snap);
        }
        last.unwrap()
    }

    fn change(&mut self, name: &str, c: Change) -> Snapshot {
        let imp = self.apply(name, c);
        self.check(name, &imp)
    }

    fn ticket(&self) -> Job {
        (
            self.reg.request(TOWER).unwrap(),
            self.authored[&TOWER].build(),
        )
    }

    fn land(&mut self, (ticket, p): Job, stale: bool) {
        let current = self.reg.revision(TOWER);
        let result = self.reg.land(ticket, Ok(p));
        if self.verbose {
            println!("LAND {ticket:?} {result:?}");
        }
        if stale {
            assert_eq!(result, Landing::Stale { current });
            self.stale += 1;
        } else {
            assert_eq!(result, Landing::Accepted);
        }
    }

    fn expected(
        &self,
        main: u64,
        distance: f64,
        close: u64,
        far: u64,
        glass: u64,
        water: u64,
        gi: u64,
    ) {
        // Analytic witnesses: otherwise a wrongly aimed probe could agree
        // with its full recomputation simply because it always missed.
        let f = self.full();
        let sun = unit(self.sun.map(f64::from));
        assert_eq!(f.primary().id, main);
        assert!((f.primary().distance - distance).abs() < 1e-6);
        for ((id, e), want) in RECEIVERS.into_iter().zip([close, far, glass, water, gi]) {
            assert_eq!(sample(&f, id, e, sun).id, want, "probe {id} {e:?}");
        }
    }
}

fn height(y: f32) -> Change {
    let mut bounds = blocks()[0].bounds;
    bounds.max[1] = y;
    Change::Deform { id: TOWER, bounds }
}

#[test]
fn replacement_and_removal_track_the_old_seam() {
    let tile = |id, x: f32, group| Object {
        id,
        class: Class::Terrain,
        reflective: false,
        local_space: true,
        bounds: Aabb {
            min: [x, 0., 0.],
            max: [x + 10., 1., 10.],
        },
        seam_group: Some(group),
    };
    for change in [Change::Remove(1), Change::Add(tile(1, 100., 2))] {
        let mut r = Registry::new(direction(DAY), Reach::default());
        for t in [tile(1, 0., 1), tile(2, 10., 1), tile(3, 110., 2)] {
            r.apply(Change::Add(t));
        }
        let material = r.apply(Change::Material(1));
        assert_eq!(material.region, Some(tile(1, 0., 1).bounds));
        assert!(material.invalidated.is_empty());
        assert!(!material
            .affected
            .iter()
            .any(|(_, _, why)| matches!(why, Reason::SeamNeighbour(_))));
        let imp = r.apply(change);
        let marked = |id| {
            imp.affected
                .contains(&(id, Effect::Visual, Reason::SeamNeighbour(1)))
        };
        assert!(marked(2));
        assert_eq!(marked(3), matches!(change, Change::Add(_)));
    }
}

#[test]
fn deliberate_missing_water_invalidation_is_detected() {
    let mut world = World::new(false);
    let mut deletion = world.apply("injected", Change::Remove(TOWER));
    deletion
        .affected
        .retain(|&(id, e, _)| !(id == WATER && e == Effect::Reflection));
    world.check("injected", &deletion);
    assert!(world.errors.contains("injected/5/Reflection"));
    assert_eq!(world.cached[&(WATER, Effect::Reflection)].id, TOWER);
    assert_eq!(world.full().mirror(WATER, unit(DAY), 4000.).id, BACK);
}

#[test]
fn compare_incremental_with_full_triangle_scene() {
    let mut w = World::new(true);
    w.expected(TOWER, 25., TOWER, 0, TOWER, TOWER, TOWER);
    let held = w.check("stable", &Impact::default());
    assert!(held
        .items
        .iter()
        .all(|it| it.tier(Effect::Ray) == Tier::Proxy));

    w.change("pending-before-delete", height(101.));
    let delayed = w.ticket();
    let removed = w.change("delete", Change::Remove(TOWER));
    assert!(removed.items.iter().all(|it| it.object != TOWER));
    w.expected(BACK, 70., 0, 0, BACK, BACK, 0);
    // An old in-flight snapshot keeps its own geometry until released.
    let (raster, rays) = w.from_snapshot(&held);
    assert_eq!((raster.raster().id, rays.primary().id), (TOWER, TOWER));
    w.land(delayed.clone(), true);
    w.change("undo", Change::Add(blocks()[0].object()));
    w.expected(TOWER, 25., TOWER, 0, TOWER, TOWER, TOWER);
    w.land(w.ticket(), false);
    w.land(delayed, true);
    w.check("undo-ready", &Impact::default());

    w.change("repaint", Change::Material(TOWER));
    assert!(w.reg.request(TOWER).is_none());
    w.change("rotate-low", Change::Sun(direction(DUSK)));
    w.expected(TOWER, 25., 0, TOWER, TOWER, TOWER, TOWER);
    let home = blocks()[0].bounds;
    let mut moved = home;
    moved.min[0] += 64.;
    moved.max[0] += 64.;
    let roof = |w: &World| w.full().indirect(FAR_WALL, unit(DUSK), 120.);
    let shaded = roof(&w);
    let mirror = |w: &World| w.full().mirror(FAR_GLASS, unit(DUSK), 4000.);
    let dark = mirror(&w);
    w.change(
        "clear-long-shadow",
        Change::Move {
            id: TOWER,
            bounds: moved,
        },
    );
    w.expected(BACK, 70., 0, 0, BACK, BACK, TOWER);
    let lit = roof(&w);
    let bright = mirror(&w);
    assert_eq!((dark.id, bright.id), (DISTANT, DISTANT));
    assert!((dark.distance - bright.distance).abs() < 1e-6 && bright.value > dark.value);
    assert_eq!((shaded.id, lit.id), (DISTANT, DISTANT));
    assert!((shaded.distance - lit.distance).abs() < 1e-6 && lit.value > shaded.value);
    w.change(
        "return-long-shadow",
        Change::Move {
            id: TOWER,
            bounds: home,
        },
    );
    assert!(shaded.agrees(roof(&w)));
    assert!(dark.agrees(mirror(&w)));
    w.change("no-direct", Change::Sun(direction(TWILIGHT)));
    assert_eq!(w.cached[&(DISTANT, Effect::Shadow)].value, -1.);
    w.change(
        "move-no-direct",
        Change::Move {
            id: TOWER,
            bounds: moved,
        },
    );
    assert!(w.reg.request(TOWER).is_none());
    w.expected(BACK, 70., 0, 0, BACK, BACK, TOWER);
    w.change("restore-sun", Change::Sun(direction(DAY)));
    w.change(
        "move-home",
        Change::Move {
            id: TOWER,
            bounds: home,
        },
    );
    w.expected(TOWER, 25., TOWER, 0, TOWER, TOWER, TOWER);

    w.change("shorten", height(24.));
    w.expected(BACK, 70., 0, 0, BACK, TOWER, TOWER);
    let old = w.ticket();
    w.change("raise", height(95.));
    let latest = w.ticket();
    w.land(latest, false);
    w.land(old, true);
    let after = w.check("newest-ready", &Impact::default());
    assert_eq!(
        after
            .items
            .iter()
            .find(|it| it.object == TOWER)
            .unwrap()
            .tier(Effect::Ray),
        Tier::Proxy
    );
    w.expected(TOWER, 25., TOWER, 0, TOWER, TOWER, TOWER);
    assert_eq!(w.stale, 3);
    println!("SUMMARY snapshots={} comparisons={} recomputed={} reused={} stale_rejected={} excess_control={} mismatches={:?}",
        w.frame,w.recomputed+w.reused,w.recomputed,w.reused,w.stale,w.excess,w.errors);
    assert!(w.errors.is_empty(), "stale cache entries: {:?}", w.errors);
    assert_eq!(w.excess, 0, "unrelated control recomputed for a local edit");
}
