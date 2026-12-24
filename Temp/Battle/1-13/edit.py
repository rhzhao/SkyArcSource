f='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/1-13/graphics/src/gpu/fire_fx.rs'
s=open(f).read()
def r(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
r("""//! Everything except the smoke behind a moving wreck is a pure function of the
//! snapshot. Those trails need the path already flown, so a small per-thread
//! history advances once per snapshot time. Further views at the same time
//! (shadow, reflection) reuse it and see the same smoke.
""","""//! Smoke outlives its source: a trail needs the path already flown, and a
//! column still hangs over a fire that has left the snapshot. A small
//! per-thread history keeps both. It belongs to one `Snapshot::generation` and
//! advances once per snapshot time, so further views at the same time (such as
//! the reflection) see the same smoke. All else is a pure function of the snapshot.
""")
s=s.replace("TRAILS","PAST").replace("RefCell<Trails>","RefCell<Past>").replace("Trails::default()","Past::default()").replace("struct Trails {","struct Past {").replace("for Trails {","for Past {").replace("impl Trails {","impl Past {")
r("""    PAST.with(|t| {
        let mut t = t.borrow_mut();
        t.update(s);
        t.draw(s, &mut pen);
    });
""","""    let burning = PAST.with(|past| {
        let mut past = past.borrow_mut();
        past.update(s);
        past.draw(s, &mut pen);
        past.fires(s)
    });
""")
r("""    fires(s, &mut pen);
    events(s, &mut pen);
""","""    fires(s, &burning, &mut pen);
    events(s, &burning, &mut pen);
""")
r("""    time: f32,
    /// Aircraft already seen in normal flight. Their smoke starts now, not earlier.
    seen: Vec<Id>,
    list: Vec<Trail>,
}""","""    generation: u64,
    time: f32,
    /// Aircraft already seen in normal flight.
    seen: Vec<Id>,
    list: Vec<Trail>,
    /// Fires of the last snapshot and those whose smoke has not cleared yet.
    fires: Vec<Fire>,
}""")
r("""            time: f32::NEG_INFINITY,
            seen: vec![],
            list: vec![],
""","""            generation: 0,
            time: f32::NEG_INFINITY,
            seen: vec![],
            list: vec![],
            fires: vec![],
""")
a=s.index("        if s.time == self.time {\n"); b=s.index("        for d in &s.debris {\n            let smoke")
s=s[:a]+"""        // Nothing survives a new match, not even at the same clock reading.
        if s.generation != self.generation || s.time < self.time {
            *self = Self {
                generation: s.generation,
                ..Self::default()
            };
        }
        if s.time == self.time {
            return;
        }
        let last = self.time;
        self.time = s.time;
        for p in &s.planes {
            let falling = p.status == Status::Falling;
            let smoke = match p.status {
                Status::Falling => 1.,
                Status::Flying if p.hp < 0.5 => 0.3,
                _ => 0.,
            };
            let seen = self.seen.contains(&p.id);
            if smoke > 0. {
                // The smoke starts with the damage. Without a report of it, after
                // the last healthy sight, or a few seconds ago when never seen.
                let since = s
                    .events
                    .iter()
                    .filter(|e| {
                        e.target == p.id
                            && match e.kind {
                                EventKind::Breakup | EventKind::Destroyed => falling,
                                EventKind::Hit => !falling,
                                _ => false,
                            }
                    })
                    .map(|e| e.time)
                    .min_by(f32::total_cmp)
                    .unwrap_or(if seen { last } else { s.time - 4. });
                let drop = if falling { 4.9 } else { 0. };
                self.push(p.id * 8, s.time, wound(p), p.pose.v, smoke, since, drop);
            }
            if p.status == Status::Flying && !seen {
                self.seen.push(p.id);
            }
        }
"""+s[b:]
r("self.push(key, s.time, d.pose.p, d.pose.v, smoke, s.time - d.age);","self.push(key, s.time, d.pose.p, d.pose.v, smoke, s.time - d.age, 4.9);")
r("""        self.list.retain(|t| !t.samples.is_empty());
    }

    fn push(&mut self, key: u32, t: f32, p: Vec3, v: Vec3, smoke: f32, since: f32) {""","""        self.list.retain(|t| !t.samples.is_empty());

        for old in &mut self.fires {
            if !s.fires.iter().any(|f| same_fire(f, old)) {
                // Out, by burning down or by being removed. Only its smoke goes on.
                old.life = old.life.min(s.time - old.start);
            }
        }
        for f in &s.fires {
            match self.fires.iter_mut().find(|old| same_fire(f, old)) {
                Some(old) => *old = *f,
                None => self.fires.push(*f),
            }
        }
        self.fires
            .retain(|f| s.time < f.start + f.life + smoke_life(f.size));
    }

    /// Burning now, followed by those that only smoke.
    fn fires(&self, s: &Snapshot) -> Vec<Fire> {
        let mut all = s.fires.clone();
        all.extend(
            self.fires
                .iter()
                .filter(|old| !s.fires.iter().any(|f| same_fire(f, old))),
        );
        all
    }

    /// `drop` is half the downward acceleration assumed before the first sample.
    #[allow(clippy::too_many_arguments)]
    fn push(&mut self, key: u32, t: f32, p: Vec3, v: Vec3, smoke: f32, since: f32, drop: f32) {""")
r("""                // First seen already burning: estimate the last seconds as free fall.
""","""                // First seen already burning: estimate the last seconds, but
                // nothing from before the damage or the start of the match.
""")
r("(t - since).clamp(0., 4.)","(t - since.max(0.)).clamp(0., 4.)")
r("Vec3::Y * (4.9 * back * back)","Vec3::Y * (drop * back * back)")
r("Vec3::Y * (9.8 * back)","Vec3::Y * (2. * drop * back)")
r("            cut = p.distance(last.p) > reach;","            cut = dt > 3. || p.distance(last.p) > reach;")
r("""fn fires(s: &Snapshot, pen: &mut Pen) {
    let mut near: Vec<&Fire> = s.fires.iter().collect();""","""/// The engine may extend `life` and `size` of a fire, never the rest.
fn same_fire(a: &Fire, b: &Fire) -> bool {
    a.p == b.p && a.start == b.start && a.building == b.building
}
/// 0.25 for a smouldering bullet hole, 1 from about a room on fire upwards.
fn spread(size: f32) -> f32 {
    (size / 6.).clamp(0.25, 1.)
}
/// Time one puff takes to dissolve.
fn smoke_life(size: f32) -> f32 {
    (9. + 0.4 * size.clamp(1., 17.)) * (0.4 + 0.6 * spread(size))
}

fn fires(s: &Snapshot, burning: &[Fire], pen: &mut Pen) {
    let mut near: Vec<&Fire> = burning.iter().collect();""")
r("let life = 9. + 0.4 * size.min(17.);","let life = smoke_life(size);\n    let spread = spread(size);")
r("(0.3 * size + 0.6 * age)","(0.3 * size + 0.6 * spread * age)")
r("let radius = 0.45 * size + 1.5 * age;","let radius = 0.45 * size + 1.5 * spread * age;")
r("""/// Two reports of the same strike.
fn same_strike(a: &Event, b: &Event) -> bool {
    (a.time - b.time).abs() < 0.25 && a.p.distance(b.p) < 25.
}
""","""/// Two reports of one strike. The engine and the weapons copy place, time,
/// source and building from the hit into its Explosion.
fn same_strike(a: &Event, b: &Event) -> bool {
    a.source == b.source
        && a.building == b.building
        && (a.time - b.time).abs() < 0.02
        && a.p.distance_squared(b.p) < 1.
}
/// A fuselage going in: reported by the engine with the aircraft as its own
/// source and target. Ordnance never hits its owner.
fn is_crash(s: &Snapshot, e: &Event) -> bool {
    e.source == e.target
        && e.part == Part::Body
        && s.plane(e.source).is_some_and(|p| p.status == Status::Gone)
}
""")
r("fn events(s: &Snapshot, pen: &mut Pen) {","fn events(s: &Snapshot, burning: &[Fire], pen: &mut Pen) {")
a=s.index("        // An aircraft going in burns bigger"); b=s.index("        let scale = energy.cbrt()")
s=s[:a]+"""        // It burns bigger than a single warhead.
        if is_crash(s, e) {
            energy = energy.max(4.);
        }
"""+s[b:]
r("same_strike(x, e) && is_ours(x)","same_strike(x, e)")
r("            EventKind::Impact if !paired() => {","            EventKind::Impact if e.building == 0 && !paired() => {")
r("""                // Only until, or in case, the persistent entry is missing.
                let listed = s
                    .fires
                    .iter()""","""                // Only in case there is no persistent entry. One that burnt out
                // within the life of this event must not light up again.
                let listed = burning
                    .iter()""")
r("                let airborne = [e.source","                let airborne = e.building == 0\n                    && [e.source")
# tests
r("""        let hit = Event {
            p: land,
            target: PLAYER,""","""        let hit = Event {
            p: land,
            source: PLAYER,
            target: PLAYER,""")
r("""        assert!(glow(&crash) > 15);
""","""        assert!(glow(&crash) > 15);
        assert!(
            crash.sprites.iter().any(|x| x.glow && x.radius > 40.),
            "an aircraft burns bigger than a warhead"
        );
""")
r("""        assert!(draw(&show(7., 0)).sprites.is_empty());
""","""        assert!(!draw(&show(6., 0)).sprites.is_empty(), "limit is ours");
        assert!(draw(&show(7., 0)).sprites.is_empty());
""")
assert s.endswith("    }\n}\n")
s=s[:-2]+"""
    /// The history follows `generation`, not the clock. Within one match the
    /// smoke stays after the aircraft is gone, equal in every view.
    #[test]
    fn a_new_match_never_shows_the_smoke_of_the_last_one() {
        for (n, start) in [2., 2.1, 1., 60.].into_iter().enumerate() {
            let mut a = Snapshot {
                generation: 10 + 2 * n as u64,
                planes: vec![Plane::default()],
                ..Snapshot::default()
            };
            a.planes[0].pose.p = Vec3::new(0., 900., 400.);
            a.planes[0].pose.v = Vec3::new(0., 0., -15.);
            draw(&a);
            a.planes[0].status = Status::Falling;
            a.time = 1.;
            draw(&a);
            a.planes[0].status = Status::Gone;
            a.fires = vec![Fire {
                p: Vec3::new(0., 10., 400.),
                start: 1.,
                life: 0.8,
                size: 8.,
                building: 0,
            }];
            a.time = 1.5;
            draw(&a);
            a.fires.clear();
            a.time = 2.;
            let first = draw(&a);
            assert!(smoke(&first) > 3, "smoke outlives aircraft and fire");
            let again = draw(&a);
            assert_eq!(first.sprites.len(), again.sprites.len());
            for (x, y) in first.sprites.iter().zip(&again.sprites) {
                assert_eq!((x.p, x.radius, x.color), (y.p, y.radius, y.color));
            }

            let mut b = Snapshot {
                generation: a.generation + 1,
                time: start,
                planes: vec![Plane::default()],
                ..Snapshot::default()
            };
            b.planes[0].pose.p = Vec3::new(2000., 900., 0.);
            for _ in 0..3 {
                assert!(draw(&b).sprites.is_empty(), "old smoke at {start}");
                b.time += 0.1;
            }
        }
    }

    /// Unknown history is estimated, but never from before the match.
    #[test]
    fn first_sight_of_a_wreck_invents_no_smoke_before_the_start() {
        let mut s = Snapshot {
            generation: 1,
            planes: vec![Plane::default()],
            ..Snapshot::default()
        };
        let v = Vec3::new(0., 0., -200.);
        s.planes[0].status = Status::Falling;
        s.planes[0].pose.v = v;
        s.planes[0].pose.p = Vec3::new(0., 900., 0.);
        let start = draw(&s);
        assert!(glow(&start) > 5 && smoke(&start) == 0);

        // Reach of the smoke behind the aircraft, along the line of flight.
        let mut reach = |generation: u64, time: f32| {
            (s.generation, s.time) = (generation, time);
            draw(&s)
                .sprites
                .iter()
                .filter(|x| !x.glow)
                .map(|x| x.p.z)
                .fold(0., f32::max)
        };
        assert!(reach(2, 0.3) < 0.3 * 200. + 15.);
        let late = reach(3, 60.);
        assert!(late > 400. && late < 4. * 200. + 30.);
    }

    /// One strike flashes once. A neighbour hit at the same time keeps its own.
    #[test]
    fn a_neighbouring_explosion_does_not_hide_a_strike() {
        let p = site(false) + Vec3::Y * 30.;
        let hit = |building: u32, x: f32| Event {
            kind: EventKind::BuildingHit,
            p: p + Vec3::X * x,
            v: Vec3::X * -300.,
            source: 2,
            building,
            energy: 1.,
            time: 10.,
            ..Event::default()
        };
        let burst = |e: Event| Event {
            kind: EventKind::Explosion,
            ..e
        };
        let flashes = |events: Vec<Event>| {
            let s = Snapshot {
                time: 10.1,
                events,
                ..Snapshot::default()
            };
            draw(&s).sprites.iter().filter(|x| x.color.x == 4.).count()
        };
        let (a, b) = (hit(1, 0.), hit(2, 15.));
        assert_eq!(flashes(vec![b, burst(b)]), 1);
        assert_eq!(flashes(vec![a, b, burst(b)]), 2);
        assert_eq!(flashes(vec![a, burst(a), b, burst(b)]), 2);
    }

    /// The engine drops a fire at the end of its life. The column thins out,
    /// and the Fire event that is still listed does not light it again.
    #[test]
    fn a_removed_fire_leaves_smoke_and_stays_out() {
        let p = site(false) + Vec3::Y * 30.;
        let mut s = Snapshot::default();
        let fire = Fire {
            p,
            start: 1.,
            life: 3.,
            size: 0.95,
            building: 7,
        };
        s.events = vec![Event {
            kind: EventKind::Fire,
            p,
            building: 7,
            energy: 0.055,
            time: 1.,
            ..Event::default()
        }];
        let mut left = vec![];
        for k in 10..140 {
            s.time = k as f32 * 0.1;
            s.fires = vec![fire];
            s.fires.retain(|f| s.time - f.start < f.life);
            s.events.retain(|e| s.time - e.time <= 5.);
            let b = draw(&s);
            if k == 25 {
                assert!(glow(&b) > 5 && smoke(&b) > 3);
            }
            if s.fires.is_empty() {
                assert_eq!(glow(&b), 0, "alight again at {}", s.time);
                left.push(smoke(&b));
            }
        }
        assert!(left[0] > 5, "no smoke after the fire");
        assert!(left.windows(2).all(|w| w[1] <= w[0]), "{left:?}");
        assert_eq!(left.last(), Some(&0));
    }
}
"""
open(f,'w').write(s)
