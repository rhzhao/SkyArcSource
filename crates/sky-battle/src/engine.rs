//! One fixed-step clock for the player, traffic, sensors, ordnance and wrecks.
//! Renderers are consumers. A redraw or an extra reflection view never advances play.
use super::*;
use sky_sim::broken::{self, Body, Falling};
use sky_world::battle::{damage, parts, save, wildfire::Wildfire};
use std::{
    io,
    path::{Path, PathBuf},
    time::SystemTime,
};

/// An interactive battle may opt into a shared record of the landscape only.
/// No combatants, projectiles or live flames are restored on a new flight.
struct Record {
    path: PathBuf,
    root: PathBuf,
    stamp: Option<(SystemTime, u64)>,
    dirty: bool,
    next: f32,
}
fn stamp(path: &Path) -> io::Result<Option<(SystemTime, u64)>> {
    match path.symlink_metadata() {
        Ok(m) if m.is_file() => Ok(Some((m.modified()?, m.len()))),
        Ok(_) => Err(io::ErrorKind::InvalidData.into()),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(e),
    }
}
impl Drop for Battle {
    fn drop(&mut self) {
        self.checkpoint()
    }
}

struct Pilot {
    id: Id,
    scope: Scope,
    order: Order,
    brain: ai::Brain,
}
struct Wreck {
    owner: Id,
    part: Part, // Body is the falling fuselage, other parts have their own transform
    body: Body,
    state: Falling,
}
impl Wreck {
    fn pose(&self) -> Pose {
        Pose {
            p: self.state.p,
            q: self.state.q,
            v: self.state.v,
        }
    }
}

pub struct Battle {
    pub snap: Snapshot,
    pub scope: Scope,
    pub rules: Rules,
    pub input: Command,
    pub ai_enabled: bool,
    assigned: Option<Vec3>,
    wild: Wildfire,
    record: Option<Record>,
    pub save_failed: bool,
    arsenal: weapons::Arsenal,
    pilots: Vec<Pilot>,
    wrecks: Vec<Wreck>,
    tick: u64,
    elapsed: f64,
}

impl Battle {
    pub fn new(player: Pose) -> Self {
        static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
        let snap = Snapshot {
            generation: NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed),
            planes: air::formation(player),
            ..Snapshot::default()
        };
        let pilots = snap
            .planes
            .iter()
            .map(|p| Pilot {
                id: p.id,
                brain: Default::default(),
                scope: Scope::default(),
                order: Order {
                    id: p.id,
                    ..Order::default()
                },
            })
            .collect();
        let mut battle = Self {
            snap,
            scope: Scope::default(),
            rules: Rules::default(),
            input: Command::default(),
            ai_enabled: true,
            assigned: None,
            wild: Default::default(),
            record: None,
            save_failed: false,
            arsenal: Default::default(),
            pilots,
            wrecks: vec![],
            tick: 0,
            elapsed: 0.,
        };
        for p in &mut battle.snap.planes {
            if p.role == Role::Awacs {
                p.ag = 0;
                p.bombs = 0;
            }
        }
        battle.sense();
        battle
    }

    pub fn assign_strike(&mut self, target: Option<Vec3>) {
        self.assigned = target.filter(|v| {
            v.is_finite()
                && v.x.abs().max(v.z.abs()) <= sky_world::HALF_EXTENT as f32
                && self
                    .snap
                    .planes
                    .iter()
                    .any(|p| p.id == 2 && p.status == Status::Flying)
        });
        if let Some(p) = self.pilots.iter_mut().find(|p| p.id == 2) {
            p.brain = Default::default();
            p.order = Order {
                id: 2,
                ..Default::default()
            };
        }
    }
    pub fn strike_target(&self) -> Option<Vec3> {
        self.assigned
    }

    /// Root must already exist. A missing volume or invalid record disables
    /// saving for this battle instead of replacing previously recorded damage.
    pub fn attach(&mut self, root: &Path) -> io::Result<()> {
        if self.record.is_some()
            || self.tick != 0
            || !self.snap.wards.is_empty()
            || !self.snap.burn.is_empty()
        {
            return Err(io::ErrorKind::AlreadyExists.into());
        }
        self.save_failed = true;
        if !root.is_dir() {
            return Err(io::ErrorKind::NotFound.into());
        }
        let path = root.join("Saves/arc07.sav");
        let before = stamp(&path)?;
        if before.is_some() {
            let (wards, burn) = save::load(&path, self.snap.time)?;
            if before != stamp(&path)? {
                return Err(io::ErrorKind::WouldBlock.into());
            }
            self.snap.wards = wards;
            self.snap.burn = burn;
        }
        self.record = Some(Record {
            path,
            root: root.to_path_buf(),
            stamp: before,
            dirty: false,
            next: 5.,
        });
        self.save_failed = false;
        Ok(())
    }
    pub fn checkpoint(&mut self) {
        let Some(r) = self.record.as_mut().filter(|r| r.dirty) else {
            return;
        };
        let result = (|| -> io::Result<()> {
            if !r.root.is_dir() || stamp(&r.path)? != r.stamp {
                return Err(io::ErrorKind::WouldBlock.into());
            }
            save::store(&r.path, &self.snap.wards, &self.snap.burn, self.snap.time)?;
            r.stamp = stamp(&r.path)?;
            r.dirty = false;
            r.next = self.snap.time + 5.;
            Ok(())
        })();
        if let Err(e) = result {
            eprintln!("Battle save stopped at {} ({e})", r.path.display());
            self.record = None;
            self.save_failed = true;
        }
    }

    fn sense(&mut self) {
        for (pilot, me) in self.pilots.iter_mut().zip(&self.snap.planes) {
            debug_assert_eq!(pilot.id, me.id);
            pilot.scope = if me.status == Status::Flying && me.role == Role::Fighter {
                radar::scan(me, &self.snap.planes, &self.snap.shots, &self.rules)
            } else {
                Scope {
                    owner: me.id,
                    ..Scope::default()
                }
            };
            if me.id == PLAYER {
                self.scope = pilot.scope.clone()
            }
        }
    }

    fn orders(&mut self, dt: f32) -> Vec<Order> {
        let command = self.input;
        // Buttons are one-shot even when several simulation ticks fit in one frame.
        self.input = Command {
            gun: command.gun,
            ..Command::default()
        };
        let mut orders = Vec::with_capacity(self.pilots.len());
        for (me, pilot) in self.snap.planes.iter_mut().zip(&mut self.pilots) {
            if me.status != Status::Flying || me.role != Role::Fighter {
                if me.id == 2 {
                    self.assigned = None;
                }
                continue;
            }
            let scope = &pilot.scope;
            me.locked = me
                .locked
                .filter(|&id| scope.tracks.iter().any(|t| t.id == id));
            let order = if me.id == PLAYER {
                Order {
                    id: me.id,
                    command,
                    ..Default::default()
                }
            } else if self.ai_enabled {
                if self.tick % 6 == 0 {
                    let strike = if me.id == 2 {
                        let order = self.assigned.and_then(|at| {
                            pilot.brain.strike(
                                me,
                                scope,
                                &self.rules,
                                self.snap.time,
                                dt * 6.,
                                at,
                                &self.snap.wards,
                            )
                        });
                        if order.is_none() {
                            self.assigned = None
                        }
                        order
                    } else {
                        None
                    };
                    pilot.order = strike.unwrap_or_else(|| {
                        pilot
                            .brain
                            .decide(me, scope, &self.rules, self.snap.time, dt * 6.)
                    });
                    pilot.order.id = me.id;
                }
                let order = pilot.order;
                pilot.order.command = Command {
                    gun: order.command.gun,
                    ..Command::default()
                };
                order
            } else {
                pilot.order = Order {
                    id: me.id,
                    ..Default::default()
                };
                pilot.order
            };
            if let Some(id) = order.command.select {
                me.locked = scope.tracks.iter().find(|t| t.id == id).map(|t| t.id);
            } else if order.command.next_target && !scope.tracks.is_empty() {
                let mut ids: Vec<_> = scope.tracks.iter().map(|t| t.id).collect();
                // Stable cycling even if near neighbours exchange range order.
                ids.sort_unstable();
                let i = ids
                    .iter()
                    .position(|id| Some(*id) == me.locked)
                    .map_or(0, |i| (i + 1) % ids.len());
                me.locked = Some(ids[i]);
            }
            orders.push(order);
        }
        orders
    }

    /// Called by Session once per flight tick. Gameplay is never advanced by render callbacks.
    pub fn step(&mut self, player: Pose, wind: Vec3, dt: f32) {
        if !dt.is_finite() || dt <= 0. {
            return;
        }
        self.elapsed += dt as f64;
        let now = self.elapsed as f32;
        self.snap.time = now;
        self.snap.wind = wind;
        self.snap.events.retain(|e| now - e.time <= 5.);
        self.snap.fires.retain(|f| now - f.start < f.life);
        let first = self.snap.events.len();
        let mut changed = false;
        if let Some(me) = self
            .snap
            .planes
            .iter_mut()
            .find(|p| p.id == PLAYER && p.status == Status::Flying)
        {
            me.pose = player;
            if self.input.toggle_radar {
                me.radar = !me.radar;
                changed = true;
            }
        }
        if self.tick % 12 == 0 || changed {
            self.sense()
        } else {
            // Between sweeps, coast only the last measured contacts.
            for (pilot, me) in self.pilots.iter_mut().zip(&self.snap.planes) {
                for t in &mut pilot.scope.tracks {
                    t.p += t.v * dt;
                    t.range = t.p.distance(me.pose.p);
                }
                if me.id == PLAYER {
                    self.scope = pilot.scope.clone();
                }
            }
        }
        let orders = self.orders(dt);
        air::advance(&mut self.snap.planes, &orders, now, dt);
        self.arsenal
            .advance(&mut self.snap, &orders, &self.rules, dt);
        self.resolve(first);
        self.fall(dt);
        // A breach can remain at 30% indefinitely. A settled partial hit
        // must not trigger writes forever. Catch the last flame going out too.
        let before = if self.record.is_some() {
            self.snap
                .wards
                .iter()
                .map(|w| w.collapse)
                .collect::<Vec<_>>()
        } else {
            vec![]
        };
        let burning = self.record.is_some() && self.snap.burn.iter().any(|c| c.flame > 0.);
        damage::advance(&mut self.snap.wards, dt);
        self.wild.advance(&mut self.snap.burn, now, wind);
        for f in &mut self.snap.fires {
            if f.building != 0
                && self
                    .snap
                    .wards
                    .iter()
                    .any(|w| w.id == f.building && w.collapse >= 0.52)
            {
                let y = sky_world::relief::surface(f.p.x as f64, f.p.z as f64) as f32;
                if f.p.y > y + 2.5 {
                    // No new flame at a former roof height on a late first draw.
                    self.snap.events.retain(|e| {
                        !(e.kind == EventKind::Fire
                            && e.building == f.building
                            && e.time == f.start
                            && e.p == f.p)
                    });
                    f.p.y = y + 2.5;
                }
            }
        }
        if let Some(r) = &mut self.record {
            r.dirty |= burning
                || self
                    .snap
                    .wards
                    .iter()
                    .zip(before)
                    .any(|(w, old)| w.collapse != old);
            if r.dirty && now >= r.next {
                self.checkpoint();
            }
        }
        self.tick += 1;
    }
    fn strike(&mut self, e: Event) {
        damage::strike(&mut self.snap.wards, e.building, e.p, e.energy);
        if let Some(r) = &mut self.record {
            r.dirty = true
        }
    }
    fn ignite(&mut self, p: Vec3) {
        self.wild.ignite(&mut self.snap.burn, p, self.snap.time);
        if let Some(r) = &mut self.record {
            r.dirty = true
        }
    }
    fn fire(&mut self, event: Event, life: f32, size: f32) {
        // A burst of successive rounds can share a fire at the same point.
        if let Some(f) = self
            .snap
            .fires
            .iter_mut()
            .find(|f| f.building == event.building && f.p.distance_squared(event.p) < 16.)
        {
            f.life = (self.snap.time + life - f.start).max(f.life);
            f.size = f.size.max(size);
            return;
        }
        self.snap.fires.push(Fire {
            p: event.p,
            start: self.snap.time,
            life,
            size,
            building: event.building,
        });
        self.snap.events.push(Event {
            kind: EventKind::Fire,
            ..event
        });
    }

    /// Apply only events emitted by this tick. The five-second history is for display.
    fn resolve(&mut self, first: usize) {
        let end = self.snap.events.len();
        for i in first..end {
            let event = self.snap.events[i];
            match event.kind {
                EventKind::Hit => self.hit(event),
                EventKind::Impact
                    if event.weapon != Kind::Gun
                        && event.weapon != Kind::Flare
                        && event.building == 0 =>
                {
                    let (x, z) = (event.p.x as f64, event.p.z as f64);
                    let y = sky_world::relief::surface(x, z);
                    if y >= sky_world::water(x, z) - 0.001 && event.p.y as f64 <= y + 3. {
                        self.ignite(event.p);
                        self.fire(event, 38., 5.);
                    }
                }
                EventKind::BuildingHit if event.building != 0 => {
                    self.strike(event);
                    if event.weapon != Kind::Gun {
                        self.fire(event, 160., 8.);
                    } else {
                        self.fire(event, 3., 0.95);
                    }
                }
                _ => {}
            }
        }
    }

    fn hit(&mut self, e: Event) {
        let Some(target) = self
            .snap
            .planes
            .iter_mut()
            .find(|p| p.id == e.target && p.status == Status::Flying)
        else {
            return;
        };
        if !e.energy.is_finite() || e.energy <= 0. {
            return;
        }
        target.hp = (target.hp - e.energy).max(0.);
        let pose = target.pose;
        let local = pose.q.conjugate() * (e.p - pose.p);
        let cut = if target.role == Role::Fighter {
            parts::split(local, if target.hp == 0. { 1. } else { e.energy })
        } else {
            None
        };
        if target.hp > 0. && cut.is_none() {
            return;
        }
        target.hp = 0.;
        target.locked = None;
        target.radar = false;
        target.status = Status::Falling;
        target.lost = cut.unwrap_or(Part::Body);
        let (body, roll) = match target.lost {
            Part::Port => (Body::LeftMissing, 1.),
            Part::Starboard => (Body::RightMissing, -1.),
            Part::Tail => (Body::TailMissing, 0.),
            Part::Body => (Body::Burning, 0.),
        };
        self.wrecks.push(Wreck {
            owner: e.target,
            part: Part::Body,
            body,
            state: Falling {
                p: pose.p,
                v: pose.v,
                q: pose.q,
                spin: Vec3::new(-0.03, 0., 0.25 * roll),
                age: 0.,
            },
        });
        if let Some(part) = cut.filter(|p| *p != Part::Body) {
            let p = pose.p + pose.q * parts::pivot(part);
            let v = pose.v + pose.q * Vec3::new(-8. * roll, 2., 6.);
            self.wrecks.push(Wreck {
                owner: e.target,
                part,
                body: Body::Fragment,
                state: Falling {
                    p,
                    v,
                    q: pose.q,
                    spin: Vec3::new(2.1, 1., -2.7 * roll),
                    age: 0.,
                },
            });
            self.snap.events.push(Event {
                kind: EventKind::Breakup,
                p,
                v,
                part,
                ..e
            });
        }
        self.snap.events.push(Event {
            kind: EventKind::Destroyed,
            p: pose.p,
            v: pose.v,
            part: target.lost,
            ..e
        });
    }
    fn fall(&mut self, dt: f32) {
        let mut active = Vec::new();
        self.snap.debris.clear();
        for mut w in std::mem::take(&mut self.wrecks) {
            let contact =
                broken::step_live(&mut w.state, w.body, self.snap.wind, dt, &self.snap.wards);
            if !w.state.p.is_finite() || !w.state.q.is_finite() || !w.state.v.is_finite() {
                if w.part == Part::Body {
                    if let Some(p) = self.snap.planes.iter_mut().find(|p| p.id == w.owner) {
                        p.status = Status::Gone;
                    }
                }
                continue;
            }
            let pose = w.pose();
            let building = match contact {
                broken::Contact::Building(id) => id,
                _ => 0,
            };
            let outside = pose.p.x.abs().max(pose.p.z.abs()) > sky_world::HALF_EXTENT as f32;
            let done = contact != broken::Contact::Air || outside;
            let main = w.part == Part::Body;
            if main {
                if let Some(p) = self.snap.planes.iter_mut().find(|p| p.id == w.owner) {
                    p.pose = pose;
                    if done {
                        p.status = Status::Gone;
                        p.pose.v = Vec3::ZERO;
                    }
                }
            } else if !done {
                self.snap.debris.push(Fragment {
                    owner: w.owner,
                    part: w.part,
                    pose,
                    age: w.state.age,
                });
            }
            if !done {
                active.push(w);
                continue;
            }
            if outside {
                continue;
            }
            self.impact(
                w.owner,
                w.part,
                pose,
                building,
                contact == broken::Contact::Water,
            );
        }
        self.wrecks = active;
    }
    /// Flight can register a hard landing before the weapons simulation
    /// has seen any hits. Never allow both integrators to own the same wreck.
    pub fn player_crash(&mut self, pose: Pose, water: bool) {
        let Some(me) = self
            .snap
            .planes
            .iter_mut()
            .find(|p| p.id == PLAYER && p.status == Status::Flying)
        else {
            return;
        };
        me.pose = Pose {
            v: Vec3::ZERO,
            ..pose
        };
        me.hp = 0.;
        me.status = Status::Gone;
        me.radar = false;
        me.locked = None;
        self.input = Command::default();
        self.snap.events.push(Event {
            kind: EventKind::Destroyed,
            p: pose.p,
            v: pose.v,
            source: PLAYER,
            target: PLAYER,
            weapon: Kind::Ground,
            time: self.snap.time,
            energy: 1.,
            ..Default::default()
        });
        self.impact(PLAYER, Part::Body, pose, 0, water);
        self.sense();
    }
    fn impact(&mut self, owner: Id, part: Part, pose: Pose, building: BuildingId, water: bool) {
        let main = part == Part::Body;
        let event = Event {
            kind: EventKind::Impact,
            p: pose.p,
            v: pose.v,
            source: owner,
            target: owner,
            building,
            weapon: Kind::Ground,
            time: self.snap.time,
            part,
            energy: if main { 1. } else { 0.28 },
        };
        if building != 0 {
            self.strike(event);
            self.snap.events.push(Event {
                kind: EventKind::BuildingHit,
                ..event
            });
        }
        self.snap.events.push(event);
        self.snap.events.push(Event {
            kind: EventKind::Explosion,
            ..event
        });
        let (x, z) = (pose.p.x as f64, pose.p.z as f64);
        if !water
            && (building != 0 || sky_world::relief::surface(x, z) >= sky_world::water(x, z) - 0.01)
        {
            if building == 0 {
                self.ignite(pose.p)
            }
            self.fire(
                event,
                if main { 130. } else { 25. },
                if main { 9. } else { 3. },
            );
        }
    }
}
