//! One fixed-step clock for the player, traffic, sensors, ordnance and wrecks.
//! Renderers are consumers. A redraw or an extra reflection view never advances play.
use super::*;
use sky_sim::broken::{self, Body, Falling};
use sky_world::battle::parts;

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
            arsenal: Default::default(),
            pilots,
            wrecks: vec![],
            tick: 0,
            elapsed: 0.,
        };
        battle.sense();
        battle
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
                    pilot.order =
                        pilot
                            .brain
                            .decide(me, scope, &self.rules, self.snap.time, dt * 6.);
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
        self.tick += 1;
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
                EventKind::BuildingHit if event.building != 0 => {
                    if event.weapon != Kind::Gun {
                        self.fire(event, 35., 7.);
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
            let before = w.state.p;
            let contact = broken::step(&mut w.state, w.body, self.snap.wind, dt);
            if !w.state.p.is_finite() || !w.state.q.is_finite() || !w.state.v.is_finite() {
                if w.part == Part::Body {
                    if let Some(p) = self.snap.planes.iter_mut().find(|p| p.id == w.owner) {
                        p.status = Status::Gone;
                    }
                }
                continue;
            }
            let mut pose = w.pose();
            let mut building = 0;
            if let Some(b) = sky_world::battle::hit(before, pose.p) {
                building = b.id;
                pose.p = b.point;
            }
            let outside = pose.p.x.abs().max(pose.p.z.abs()) > sky_world::HALF_EXTENT as f32;
            let done = contact || building != 0 || outside;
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
            self.impact(w.owner, w.part, pose, building, false);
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
            self.fire(
                event,
                if main { 90. } else { 25. },
                if main { 9. } else { 3. },
            );
        }
    }
}
