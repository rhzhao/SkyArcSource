use super::*;

// Match the gun model in weapons.rs. The trigger window leaves a little
// room inside the weapon's 0.12 rad correction for gravity and track age.
const GUN_SPEED: f32 = 1000.;
const GUN_ALIGNMENT: f32 = 0.994;
const CLOSE_FIGHTER: f32 = 2_000.;
const DISENGAGE: f32 = 2_500.;
const STRIKE_TIMEOUT: f32 = 120.;

struct StrikeRun {
    target: Vec3,
    active: f32,
    defending: bool,
    ready: f32,
    leg: Leg,
}

enum Leg {
    Approach,
    Extend(Vec3),
    BreakAway { direction: Vec3, at: f32, stock: u8 },
}

/// Use the same live structures, terrain and water as the projectile. A
/// command may point inside a building, so touching *that building's* front
/// wall is valid. A different wall, even on the next lot, blocks the shot.
fn clear_to_target(from: Vec3, target: Vec3, wards: &[Ward]) -> bool {
    use sky_world::battle::hit_live;
    let tolerance = 0.25; // metres around a picked surface
    let end = if let Some(first) = hit_live(from, target, wards) {
        if first.point.distance(target) > tolerance {
            let delta = (target - from).normalize() * tolerance;
            let at_target = hit_live(target - delta, target + delta, wards);
            if !at_target.is_some_and(|h| h.id == first.id) {
                return false;
            }
        }
        first.point
    } else {
        target
    };
    weapons::terrain(from, end).map_or(true, |t| (1. - t) * end.distance(from) <= tolerance)
}

impl StrikeRun {
    fn fly(&mut self, me: &Plane, now: f32, dt: f32, wards: &[Ward]) -> Option<Order> {
        self.active += dt;
        let mut order = Order {
            id: me.id,
            speed: 255.,
            ..Order::default()
        };
        if let Leg::BreakAway {
            direction,
            at,
            stock,
        } = self.leg
        {
            let elapsed = self.active - at;
            if me.ag < stock {
                order.direction = direction;
                return (elapsed < 7.).then_some(order);
            }
            // The arsenal can still be cooling down from a previous task.
            // Hold course until the pulse is accounted for. Only a confirmed
            // rejection returns to approach, with a fresh line-of-fire check.
            if elapsed < 0.2 {
                order.direction = me.pose.v.normalize_or(me.pose.forward());
                return Some(order);
            }
            self.leg = Leg::Approach;
            self.ready = self.ready.max(now + 0.65);
        }
        if self.active >= STRIKE_TIMEOUT {
            return None;
        }

        let to = self.target - me.pose.p;
        let horizontal = Vec3::new(to.x, 0., to.z);
        let range = horizontal.length();
        let nose = me.pose.forward();
        // If already over the point, fly out before turning back. Keep the
        // outbound course fixed even as the target passes under the wing.
        if range < 1_400. && matches!(self.leg, Leg::Approach) {
            let heading = Vec3::new(nose.x, 0., nose.z)
                .try_normalize()
                .unwrap_or(Vec3::NEG_Z);
            self.leg = Leg::Extend(heading);
        } else if range >= 4_200. {
            self.leg = Leg::Approach;
        }

        // Aim the missile at the exact designation, but fly the aircraft
        // toward a point well above it. air::advance still owns terrain avoidance.
        let slope = ((to.y + 850.) / range.max(2_000.)).clamp(-0.30, 0.35);
        let heading = match self.leg {
            Leg::Extend(heading) => heading,
            _ => horizontal.normalize(),
        };
        order.direction = (heading + slope * Vec3::Y).normalize();
        if nose.dot(heading) < 0.7 {
            order.speed = 205.;
        }
        if matches!(self.leg, Leg::Approach)
            && now >= self.ready
            && to.y < -150.
            && to.length() <= 4_500.
            && nose.dot(to.normalize()) >= 0.93
            && clear_to_target(me.pose.p, self.target, wards)
        {
            order.command.launch = Some(Kind::Ground);
            order.command.aim = Some(self.target);
            self.leg = Leg::BreakAway {
                direction: (heading.cross(Vec3::Y) - 0.4 * heading + 0.25 * Vec3::Y).normalize(),
                at: self.active,
                stock: me.ag,
            };
        }
        Some(order)
    }
}

/// Each fighter has its own clock for discrete commands. No contact survives
/// a missing scan, even if the controller still reports the old lock.
#[derive(Default)]
pub struct Brain {
    next_missile: Option<f32>,
    pending_stock: Option<u16>,
    next_flare: f32,
    run: Option<StrikeRun>,
}

impl Brain {
    /// One precision missile per assignment. None releases the wingman to
    /// ordinary flight. Only the wingman's own reports can interrupt the run.
    pub fn strike(
        &mut self,
        me: &Plane,
        scope: &Scope,
        rules: &Rules,
        now: f32,
        dt: f32,
        target: Vec3,
        wards: &[Ward],
    ) -> Option<Order> {
        let previous = self.run.take();
        if me.id != 2
            || me.team != Team::Blue
            || me.role != Role::Fighter
            || me.status != Status::Flying
            || me.hp <= 0.
            || scope.owner != me.id
            || !me.pose.p.is_finite()
            || !me.pose.q.is_finite()
            || !me.pose.v.is_finite()
            || !now.is_finite()
            || !dt.is_finite()
            || dt <= 0.
            || !target.is_finite()
            || target.x.abs().max(target.z.abs()) > sky_world::HALF_EXTENT as f32
        {
            return None;
        }
        let mut run = previous
            .filter(|r| r.target == target)
            .unwrap_or(StrikeRun {
                target,
                active: 0.,
                defending: false,
                ready: now,
                leg: Leg::Approach,
            });
        if me.ag == 0 && !matches!(run.leg, Leg::BreakAway { .. }) {
            return None;
        }

        let reach = if run.defending {
            DISENGAGE
        } else {
            CLOSE_FIGHTER
        };
        let defense = self.air_order(me, scope, rules, now, Some(reach));
        run.defending = defense.direction != Vec3::ZERO;
        let order = if run.defending {
            if defense.command.launch.is_some() {
                // Air and ground missiles share a launch timer.
                run.ready = now + 0.65;
            }
            defense
        } else {
            run.fly(me, now, dt, wards)?
        };
        self.run = Some(run);
        Some(order)
    }

    pub fn decide(
        &mut self,
        me: &Plane,
        scope: &Scope,
        rules: &Rules,
        time: f32,
        _dt: f32,
    ) -> Order {
        self.run = None;
        self.air_order(me, scope, rules, time, None)
    }

    fn air_order(
        &mut self,
        me: &Plane,
        scope: &Scope,
        rules: &Rules,
        time: f32,
        defense_range: Option<f32>,
    ) -> Order {
        let mut order = Order {
            id: me.id,
            ..Order::default()
        };
        if me.id == PLAYER
            || me.role != Role::Fighter
            || me.status != Status::Flying
            || scope.owner != me.id
        {
            return order;
        }

        // A 10 Hz track can be just inside the envelope while the weapon
        // rejects the shot. Only keep the long delay if a round was spent.
        let stock = u16::from(me.fox) + u16::from(me.ir);
        if self.pending_stock.take() == Some(stock) {
            self.next_missile = Some(time + 0.10);
        }

        // Missile warnings can still be present when no aircraft is visible.
        if let Some(threat) = scope.threats.iter().find(|t| t.missile) {
            let side = if me.id % 2 == 0 { 1. } else { -1. };
            let across = Vec3::Y.cross(threat.bearing).normalize_or_zero();
            let across = if across == Vec3::ZERO {
                me.pose.q * Vec3::X
            } else {
                across
            };
            order.direction = (side * across + 0.2 * Vec3::Y).normalize_or_zero();
            order.speed = 260.;
            if me.flares > 0 && time >= self.next_flare {
                order.command.flare = true;
                self.next_flare = time + 1.;
            }
            return order;
        }

        // Prefer fighters, retain a visible lock within that class, then
        // choose the nearest contact. ID breaks ties across scan ordering.
        let target = scope
            .tracks
            .iter()
            .filter(|t| defense_range.map_or(true, |r| t.role == Role::Fighter && t.range <= r))
            .filter(|t| t.id != me.id && t.id != 0 && (t.own || t.relay) && t.p != me.pose.p)
            .filter(|t| t.range > 0. && t.range.is_finite() && t.p.is_finite() && t.v.is_finite())
            .min_by(|a, b| {
                let priority = |t: &Track| (t.role != Role::Fighter, me.locked != Some(t.id));
                priority(a)
                    .cmp(&priority(b))
                    .then_with(|| a.range.total_cmp(&b.range))
                    .then_with(|| a.id.cmp(&b.id))
            });
        let Some(target) = target else {
            return order;
        };
        let distance = target.range;
        let to = target.p - me.pose.p;
        let in_gun_range = me.gun > 0 && distance <= rules.gun_range;
        let aim = if in_gun_range {
            to + (target.v - me.pose.v) * (distance / GUN_SPEED)
        } else {
            to
        };
        order.direction = aim.normalize_or_zero();
        if order.direction == Vec3::ZERO {
            return order;
        }
        order.speed = if in_gun_range {
            (target.v.length() + 0.1 * (distance - 400.)).clamp(150., 300.)
        } else {
            280.
        };
        if me.locked != Some(target.id) {
            order.command.select = Some(target.id);
            return order;
        }

        // Stagger the opening volley across each four-plane flight.
        let ready = *self
            .next_missile
            .get_or_insert(time + 3. + 1.5 * (me.id % 4) as f32);
        let facing = me.pose.forward().dot(order.direction);
        if in_gun_range && facing >= GUN_ALIGNMENT {
            order.command.gun = true;
        } else if time >= ready && facing >= 0.90 {
            let radar = (rules.radar_min..=rules.radar_max).contains(&distance);
            let infrared = (rules.ir_min..=rules.ir_max).contains(&distance);
            if me.fox > 0 && radar {
                order.command.launch = Some(Kind::Radar);
            } else if me.ir > 0 && infrared {
                order.command.launch = Some(Kind::Infrared);
            }
            if order.command.launch.is_some() {
                self.pending_stock = Some(stock);
                self.next_missile = Some(time + 5.);
            }
        }
        order
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn contact(range: f32) -> Scope {
        Scope {
            owner: 2,
            tracks: vec![Track {
                id: 5,
                p: range * Vec3::NEG_Z,
                range,
                relay: true,
                ..Track::default()
            }],
            ..Scope::default()
        }
    }

    const RUNWAY: Vec3 = Vec3::new(1160., 24.07, 6200.);

    fn wingman() -> (Plane, Scope) {
        let me = Plane {
            id: 2,
            pose: Pose {
                p: RUNWAY + Vec3::new(0., 850., 3_200.),
                q: Quat::IDENTITY,
                v: Vec3::NEG_Z * 230.,
            },
            ..Plane::default()
        };
        (
            me,
            Scope {
                owner: 2,
                ..Scope::default()
            },
        )
    }

    fn building(id: BuildingId) -> Vec3 {
        sky_world::battle::buildings()
            .iter()
            .find(|b| b.id == id)
            .unwrap()
            .center
    }

    #[test]
    fn strike_flies_to_factory_launches_once_and_breaks_away() {
        let target = building(29);
        let rules = Rules::default();
        for (range, height) in [(6_000., 200.), (300., 900.)] {
            let (mut me, scope) = wingman();
            me.pose.p = target + Vec3::new(0., height, range);
            me.ag = 1;
            let mut s = Snapshot {
                planes: vec![me],
                ..Snapshot::default()
            };
            let mut arsenal = weapons::Arsenal::default();
            let mut brain = Brain::default();
            let mut launched = None;
            let mut exit = None;
            let mut order = Order::default();
            for tick in 0..120 * 70 {
                s.time = tick as f32 * DT;
                let me = &s.planes[0];
                if tick % 6 == 0 && exit.is_none() {
                    if let Some(next) =
                        brain.strike(me, &scope, &rules, s.time, 6. * DT, target, &s.wards)
                    {
                        order = next;
                        assert_eq!(order.id, 2);
                        assert!(order.direction.is_normalized() && order.speed > 0.);
                        if let Some(weapon) = order.command.launch {
                            assert!(launched.is_none());
                            assert_eq!(weapon, Kind::Ground);
                            assert_eq!(order.command.aim, Some(target));
                            let dir = (target - me.pose.p).normalize();
                            assert!(me.pose.forward().dot(dir) >= 0.93);
                            let sight = Pose {
                                q: Quat::from_rotation_arc(Vec3::NEG_Z, dir),
                                ..me.pose
                            };
                            assert_eq!(strike::designate(sight, &s.wards).unwrap().1, 29);
                            launched = Some((s.time, me.pose.p, order.direction));
                        } else {
                            assert!(order.command.aim.is_none());
                        }
                    } else {
                        exit = Some(me.pose);
                        order = Order::default();
                    }
                }
                air::advance(&mut s.planes, &[order], s.time, DT);
                arsenal.advance(&mut s, &[order], &rules, DT);
                order.command = Command::default();
                if exit.is_some() && s.shots.is_empty() {
                    break;
                }
            }
            let (time, origin, inbound) = launched.expect("no launch");
            let exit = exit.expect("wingman failed to hand back control");
            assert!(exit.v.normalize().dot(inbound) < 0.5 && exit.p.y > origin.y);
            let events = |kind| {
                s.events
                    .iter()
                    .filter(move |e| e.kind == kind && e.source == 2 && e.weapon == Kind::Ground)
            };
            assert_eq!(s.planes[0].ag, 0);
            assert_eq!(events(EventKind::Launch).count(), 1);
            let hits: Vec<_> = events(EventKind::BuildingHit).collect();
            assert_eq!(hits.len(), 1, "{:?}", s.events);
            assert_eq!(hits[0].building, 29);
            assert!(hits[0].energy >= 1.5);
            assert_eq!(events(EventKind::Explosion).count(), 1);
            println!("factory 29, start {range} m +{height} m, release {time:.2} s at {origin:?}, hit {:.2} s at {:?}, exit {:?}", hits[0].time, hits[0].p, exit.p);
        }
    }

    #[test]
    fn strike_checks_the_live_chimney_in_front_of_the_factory_and_a_ridge() {
        use sky_world::battle::{damage, hit_live};
        let (mut me, scope) = wingman();
        let mut brain = Brain::default();
        let rules = Rules::default();
        // Chimney 12 is less than 80 m in front of factory 29.
        let target = building(29);
        let chimney = building(12);
        let out = ((chimney - target) * Vec3::new(1., 0., 1.)).normalize();
        me.pose.p = target + out * 3200. + Vec3::Y * 800.;
        me.pose.q = Quat::from_rotation_arc(Vec3::NEG_Z, -out);
        me.pose.v = -out * 230.;
        let first = hit_live(me.pose.p, target, &[]).unwrap();
        assert_eq!(first.id, 12);
        assert!(first.point.distance(target) < 80.);
        let issue = |brain: &mut Brain, me: &Plane, time, at, wards: &[Ward]| {
            brain
                .strike(me, &scope, &rules, time, 0.05, at, wards)
                .unwrap()
                .command
                .launch
        };
        assert_eq!(issue(&mut brain, &me, 0., target, &[]), None);
        let mut wards = vec![];
        damage::strike(&mut wards, 12, first.point, 1.5);
        damage::advance(&mut wards, 7.);
        assert_eq!(wards[0].collapse, 1.);
        assert_eq!(hit_live(me.pose.p, target, &wards).unwrap().id, 29);
        assert_eq!(
            issue(&mut brain, &me, 7., target, &wards),
            Some(Kind::Ground)
        );

        me.pose.p = Vec3::new(-20928., 950., 160.);
        me.pose.q = Quat::from_rotation_y(std::f32::consts::PI);
        me.pose.v = Vec3::Z * 230.;
        let behind = Vec3::new(
            -20928.,
            sky_world::relief::floor(-20928., 4160.) as f32,
            4160.,
        );
        assert!(weapons::terrain(me.pose.p, behind).unwrap() < 0.9);
        assert_eq!(issue(&mut brain, &me, 8., behind, &[]), None);
    }

    #[test]
    fn strike_retries_a_cooling_rack_without_firing_a_second_round() {
        let (me, scope) = wingman();
        let mut s = Snapshot {
            planes: vec![me],
            ..Snapshot::default()
        };
        let mut brain = Brain::default();
        let mut arsenal = weapons::Arsenal::default();
        let rules = Rules::default();
        let mut attempts = 0;
        // The previous assignment just launched. Its two-second cooldown
        // survives a fresh Brain, as it does in Battle::assign_strike.
        let mut order = Order {
            id: 2,
            command: Command {
                launch: Some(Kind::Ground),
                ..Command::default()
            },
            ..Order::default()
        };
        arsenal.advance(&mut s, &[order], &rules, DT);
        assert_eq!(s.planes[0].ag, 3);
        s.events.clear();
        for tick in 1..120 * 12 {
            s.time = tick as f32 * DT;
            if tick % 6 == 0 {
                let Some(next) = brain.strike(
                    &s.planes[0],
                    &scope,
                    &rules,
                    s.time,
                    6. * DT,
                    RUNWAY,
                    &s.wards,
                ) else {
                    break;
                };
                order = next;
                if order.command.launch.is_some() {
                    attempts += 1;
                }
            } else {
                order.command = Command::default();
            }
            arsenal.advance(&mut s, &[order], &rules, DT);
        }
        let launches: Vec<_> = s
            .events
            .iter()
            .filter(|e| e.kind == EventKind::Launch)
            .collect();
        assert!(attempts > 1 && brain.run.is_none());
        assert_eq!((launches.len(), s.planes[0].ag), (1, 2));
        assert!(launches[0].time >= 2.);
        assert_eq!(launches[0].weapon, Kind::Ground);
        let again = brain
            .strike(
                &s.planes[0],
                &scope,
                &rules,
                s.time + 0.05,
                0.05,
                RUNWAY,
                &s.wards,
            )
            .unwrap();
        assert_eq!(again.command.launch, Some(Kind::Ground));
    }

    #[test]
    fn strike_defends_against_near_fighters_and_missiles_without_timing_out() {
        let (mut me, mut scope) = wingman();
        let mut brain = Brain::default();
        let rules = Rules::default();
        let mut near = contact(600.).tracks[0];
        near.p += me.pose.p;
        let mut far = contact(9_000.).tracks[0];
        far.p += me.pose.p;
        far.id = 6;
        me.locked = Some(far.id);
        scope.tracks = vec![far, near];
        scope.threats.push(Threat {
            from: 5,
            bearing: Vec3::X,
            missile: true,
        });
        let mut issue = |me: &Plane, scope: &Scope, now| {
            brain
                .strike(me, scope, &rules, now, 0.05, RUNWAY, &[])
                .unwrap()
                .command
        };
        let evade = issue(&me, &scope, 0.);
        assert!(evade.flare && evade.launch.is_none() && evade.select.is_none());
        scope.threats.clear();
        let select = issue(&me, &scope, 0.05);
        assert_eq!(select.select, Some(near.id));
        assert!(select.launch.is_none());
        me.locked = select.select;
        for i in 2..=2420 {
            let defend = issue(&me, &scope, i as f32 * 0.05);
            assert!(defend.gun && defend.launch.is_none());
        }
        me.locked = None;
        scope.tracks[1].range = 2_300.;
        scope.tracks[1].p = me.pose.p + Vec3::NEG_Z * 2_300.;
        assert_eq!(issue(&me, &scope, 121.05).select, Some(near.id));
        scope.tracks[1].range = 2_550.;
        scope.tracks[1].p = me.pose.p + Vec3::NEG_Z * 2_550.;
        let release = issue(&me, &scope, 121.10);
        assert_eq!(release.launch, Some(Kind::Ground));
        assert_eq!(release.aim, Some(RUNWAY));
        assert!(!release.gun && release.select.is_none());
    }

    #[test]
    fn strike_refuses_invalid_assignments_and_resets_after_timeout() {
        let (me, mut scope) = wingman();
        let mut brain = Brain::default();
        let rules = Rules::default();
        let mut issue = |me: &Plane, scope: &Scope, now, target| {
            brain.strike(me, scope, &rules, now, 0.05, target, &[])
        };
        for invalid in [
            Plane { id: 3, ..me },
            Plane {
                team: Team::Red,
                ..me
            },
            Plane {
                role: Role::Awacs,
                ..me
            },
            Plane {
                status: Status::Falling,
                ..me
            },
            Plane { ag: 0, ..me },
        ] {
            scope.owner = invalid.id;
            assert!(issue(&invalid, &scope, 0., RUNWAY).is_none());
        }
        scope.owner = 3;
        assert!(issue(&me, &scope, 0., RUNWAY).is_none());
        scope.owner = 2;
        assert!(issue(&me, &scope, 0., Vec3::NAN).is_none());
        let far = Vec3::NEG_Z * 10_000.;
        let stopped = (0..=2420)
            .find(|i| issue(&me, &scope, *i as f32 * 0.05, far).is_none())
            .unwrap();
        assert!((2399..=2401).contains(&stopped));
        scope.tracks = contact(600.).tracks;
        scope.tracks[0].relay = false;
        assert_eq!(
            issue(&me, &scope, 122., RUNWAY).unwrap().command.launch,
            Some(Kind::Ground)
        );
    }

    #[test]
    fn relay_requires_lock_and_losing_contact_ends_pursuit() {
        let mut brain = Brain::default();
        let rules = Rules::default();
        let mut me = Plane {
            id: 2,
            radar: false,
            ..Plane::default()
        };
        let mut scope = contact(9_000.);
        let first = brain.decide(&me, &scope, &rules, 0., 0.05);
        assert_eq!(first.command.select, Some(5));
        assert_eq!(first.command.launch, None);
        assert!((first.direction - Vec3::NEG_Z).length() < 1e-5);

        me.locked = Some(5);
        let wait = brain.decide(&me, &scope, &rules, 0.05, 0.05);
        assert_eq!(wait.command.launch, None);
        let fire = brain.decide(&me, &scope, &rules, 6.1, 0.05);
        assert_eq!(fire.command.launch, Some(Kind::Radar));
        me.fox -= 1;
        assert_eq!(
            brain.decide(&me, &scope, &rules, 6.15, 0.05).command.launch,
            None
        );
        scope.tracks.clear();
        let lost = brain.decide(&me, &scope, &rules, 12., 0.05);
        assert_eq!(lost.direction, Vec3::ZERO);
        assert!(lost.command.launch.is_none() && !lost.command.gun);
    }

    #[test]
    fn ammunition_range_and_nose_direction_gate_firing() {
        let mut brain = Brain::default();
        let rules = Rules {
            gun_range: 600.,
            ..Rules::default()
        };
        let mut me = Plane {
            id: 2,
            locked: Some(5),
            ..Plane::default()
        };
        me.pose.q = Quat::from_rotation_x(0.07);
        brain.decide(&me, &contact(700.), &rules, 0., 0.05);
        let mut decide =
            |me: &Plane, range| brain.decide(me, &contact(range), &rules, 8., 0.05).command;
        assert!(!decide(&me, 700.).gun);
        assert!(decide(&me, 500.).gun);
        me.gun = 0;
        assert!(!decide(&me, 500.).gun);
        me.pose.q = Quat::from_rotation_y(std::f32::consts::PI);
        assert_eq!(decide(&me, 6_000.).launch, None);
        me.pose.q = Quat::IDENTITY;
        me.fox = 0;
        assert_eq!(decide(&me, 6_000.).launch, Some(Kind::Infrared));
    }

    #[test]
    fn gun_pursuit_leads_a_crossing_track() {
        let me = Plane {
            id: 2,
            locked: Some(5),
            ..Plane::default()
        };
        let mut scope = contact(600.);
        scope.tracks[0].v = Vec3::X * 250.;
        let mut brain = Brain::default();
        let order = brain.decide(&me, &scope, &Rules::default(), 0., 0.05);
        assert!(order.direction.is_normalized() && order.direction.x > 0.20);
        assert!(order.speed > scope.tracks[0].v.length());
        assert!(!order.command.gun);
    }

    #[test]
    fn rejected_launch_retries_after_a_new_scan() {
        let me = Plane {
            id: 2,
            locked: Some(5),
            ..Plane::default()
        };
        let mut brain = Brain::default();
        let rules = Rules::default();
        let scope = contact(rules.radar_max);
        let mut launch = |time| brain.decide(&me, &scope, &rules, time, 0.05).command.launch;
        assert_eq!(launch(0.), None);
        assert_eq!(launch(6.), Some(Kind::Radar));
        assert_eq!(launch(6.05), None);
        assert_eq!(launch(6.20), Some(Kind::Radar));
    }

    #[test]
    fn missile_warning_works_without_a_target_and_respects_ownership() {
        let mut brain = Brain::default();
        let rules = Rules::default();
        let mut me = Plane {
            id: 2,
            ..Plane::default()
        };
        let scope = Scope {
            owner: me.id,
            threats: vec![Threat {
                from: 5,
                bearing: Vec3::NEG_Z,
                missile: true,
            }],
            ..Scope::default()
        };
        let evade = brain.decide(&me, &scope, &rules, 0., 0.05);
        assert!(evade.command.flare && evade.direction.is_normalized());
        assert!(evade.command.select.is_none() && evade.command.launch.is_none());
        assert!(!brain.decide(&me, &scope, &rules, 0.05, 0.05).command.flare);
        assert!(brain.decide(&me, &scope, &rules, 1., 0.05).command.flare);
        me.id = 3;
        assert_eq!(
            brain.decide(&me, &scope, &rules, 3., 0.05).direction,
            Vec3::ZERO
        );
        me.id = 2;
        me.status = Status::Falling;
        assert!(!brain.decide(&me, &scope, &rules, 3., 0.05).command.flare);
    }
}
