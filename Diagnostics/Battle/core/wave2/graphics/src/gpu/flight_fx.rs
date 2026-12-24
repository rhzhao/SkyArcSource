//! Transient world-space effects for live projectiles and airborne detonations.
//! All ages come from the simulation. Recollecting a paused or rewound view
//! needs neither a particle history nor a second clock.
use super::battle_fx::{Batch, Sprite, Streak};
use glam::{Vec3, Vec4};
use sky_battle::{Event, EventKind, Kind, Projectile, Role, Snapshot};

pub fn collect(s: &Snapshot, eye: Vec3, out: &mut Batch) {
    // Arsenal owns expiry. Only a recorded impact can leave residual vapour.
    for shot in &s.shots {
        if !shot.p.is_finite() || !shot.v.is_finite() || !shot.age.is_finite() || shot.age < 0. {
            continue;
        }
        // Maintain a small visible angular footprint for subpixel hot cores.
        // Cap it so a distant round cannot cover the aircraft it passes.
        let core = (shot.p.distance(eye) * 0.00083).clamp(0.055, 2.8);
        match shot.kind {
            Kind::Gun => tracer(shot, core, out),
            Kind::Flare => flare(shot, s.wind, core, out),
            Kind::Radar | Kind::Infrared | Kind::Ground => missile(shot, s.wind, core, out),
            Kind::Bomb => bomb(shot, out),
        }
    }

    for e in &s.events {
        let age = s.time - e.time;
        if !(0.0..4.8).contains(&age) || !e.p.is_finite() {
            continue;
        }
        match e.kind {
            EventKind::Explosion if e.building == 0 => {
                // Complement fire_fx at the same surface, including lakes.
                let floor = sky_world::relief::floor(e.p.x.into(), e.p.z.into()) as f32;
                if e.p.y > floor + 6. {
                    airburst(e, age, s.wind, out);
                }
            }
            EventKind::Destroyed if s.plane(e.target).is_some_and(|p| p.role == Role::Awacs) => {
                // AWACS have no detachable fighter parts. A lethal gun hit
                // otherwise gets neither a breakup nor an explosion.
                if !covered(s, e) {
                    airburst(e, age, s.wind, out);
                }
            }
            EventKind::Hit if e.weapon == Kind::Gun && age < 0.25 && !covered(s, e) => {
                gun_sparks(e, age, s.wind, out);
            }
            // Only the missile's spent wake. Impact/fire debris from crashes
            // have source == target and belong exclusively to fire_fx.
            EventKind::Hit | EventKind::BuildingHit | EventKind::Impact
                if age < 1.
                    && e.source != e.target
                    && matches!(e.weapon, Kind::Radar | Kind::Infrared | Kind::Ground) =>
            {
                if let Some(dir) = e.v.try_normalize() {
                    let p = e.p + s.wind * age;
                    let tail = p - (e.v * 0.75).clamp_length_max(700.);
                    wake(out, p, dir, tail, s.wind, 0.22 * (1. - age));
                }
            }
            _ => {}
        }
    }
}

fn covered(s: &Snapshot, e: &Event) -> bool {
    // The engine copies the exact simulation timestamp from the hit.
    s.events.iter().any(|other| {
        other.time == e.time
            && other.target == e.target
            && (matches!(other.kind, EventKind::Explosion | EventKind::Breakup)
                || (e.kind == EventKind::Hit
                    && other.kind == EventKind::Destroyed
                    && s.plane(e.target).is_some_and(|p| p.role == Role::Awacs)))
    })
}

fn gun_sparks(e: &Event, age: f32, wind: Vec3, out: &mut Batch) {
    let fade = 1. - age / 0.25;
    let incoming = e.v.normalize_or(Vec3::NEG_Z);
    puff(out, e.p, 2.1, Vec4::new(4., 2.1, 0.5, fade.powi(4)), true);
    for i in 0..6 {
        let angle = e.time * 29. + i as f32 * 2.4;
        let (s, c) = angle.sin_cos();
        let dir = Vec3::new(c, i as f32 * 0.4 - 1., s) - incoming * 0.6;
        let v = wind + dir * (19. + i as f32 * 2.);
        let at = |t: f32| e.p + v * t - Vec3::Y * (4.9 * t * t);
        streak(
            out,
            at((age - 0.05).max(0.)),
            at(age),
            0.19,
            Vec4::new(3., 1.05, 0.12, fade),
            true,
        );
    }
}

fn puff(out: &mut Batch, p: Vec3, radius: f32, color: Vec4, glow: bool) {
    if color.w > 0. {
        out.sprites.push(Sprite {
            p,
            radius,
            color,
            glow,
        });
    }
}

fn streak(out: &mut Batch, a: Vec3, b: Vec3, width: f32, color: Vec4, glow: bool) {
    // A brand new round can have coincident endpoints. Its sprite still draws.
    if a.distance_squared(b) > 1e-6 && color.w > 0. {
        out.lines.push(Streak {
            a,
            b,
            width,
            color,
            glow,
        });
    }
}

fn tracer(shot: &Projectile, core: f32, out: &mut Batch) {
    let p = shot.p;
    let tail = p - (shot.v * shot.age.min(0.009)).clamp_length_max(10.);
    let hot = Vec4::new(3.2, 1.55, 0.42, 0.96);
    streak(
        out,
        tail,
        p,
        core * 2.1,
        Vec4::new(1.8, 0.28, 0.025, 0.5),
        true,
    );
    streak(out, tail.lerp(p, 0.25), p, core, hot, true);
    // The axial quad is edge-on when firing along the view direction.
    puff(out, p, core * 1.25, hot, true);
}

/// The finned casing follows the velocity vector, even in a vertical drop.
/// These are opaque-coloured strokes only. Neither the live round nor a
/// Bomb impact emits a motor, glow or wake.
fn bomb(shot: &Projectile, out: &mut Batch) {
    let dir = shot.v.normalize_or(Vec3::NEG_Y);
    let right = dir.cross(Vec3::Y).normalize_or(Vec3::X);
    let casing = Vec4::new(0.16, 0.19, 0.11, 1.);
    let aft = shot.p - dir * 1.18;
    streak(out, aft, shot.p + dir * 1.28, 0.48, casing, false);
    for axis in [right, dir.cross(right)] {
        streak(
            out,
            aft - axis * 0.47,
            aft + axis * 0.47,
            0.29,
            casing,
            false,
        );
    }
    streak(
        out,
        shot.p + dir * 0.73,
        shot.p + dir * 0.92,
        0.52,
        Vec4::new(0.78, 0.55, 0.12, 1.),
        false,
    );
}

fn missile(shot: &Projectile, wind: Vec3, core: f32, out: &mut Batch) {
    let dir = shot
        .v
        .try_normalize()
        .or_else(|| (shot.p - shot.trail_start).try_normalize())
        .unwrap_or(Vec3::NEG_Z);
    let half = match shot.kind {
        Kind::Infrared => 1.45,
        Kind::Ground => 2.1,
        _ => 1.85,
    };
    let nozzle = shot.p - dir * half;
    streak(
        out,
        nozzle,
        shot.p + dir * half,
        0.32,
        Vec4::new(0.73, 0.79, 0.84, 1.),
        false,
    );

    // Match sky_battle::weapons::motor, fading the nozzle at burnout.
    let boost = if shot.kind == Kind::Radar { 8. } else { 4. };
    let burn = ((boost - shot.age) / 0.3).clamp(0., 1.);
    let jet = nozzle - dir * (shot.age * 110.).min(4.5) * burn;
    let hot = Vec4::new(3.8, 1.95, 0.62, 0.96 * burn);
    streak(out, jet, nozzle, core.max(0.52), hot, true);
    puff(out, nozzle, core.max(0.56), hot, true);
    puff(
        out,
        nozzle,
        3.1 * core.max(0.62),
        Vec4::new(2., 0.42, 0.08, 0.37 * burn),
        true,
    );
    puff(
        out,
        shot.p,
        core.max(0.36),
        Vec4::new(1.15, 1.16, 1.22, 0.64 * (1. - burn)),
        true,
    );
    // At launch the trail endpoint may still lie inside the jet.
    if shot.age > 0. && (jet - shot.trail_start).dot(dir) > 0. {
        let opacity = 0.11 + 0.45 * (1. - (shot.age - boost).clamp(0., 1.));
        wake(out, jet, dir, shot.trail_start, wind, opacity);
    }
}

fn wake(out: &mut Batch, head: Vec3, dir: Vec3, end: Vec3, wind: Vec3, opacity: f32) {
    // The simulation tows the last point up to 700 m behind the missile.
    // Bend along the current tangent and pin both ends even in crosswind.
    let length = head.distance(end);
    let control = head - dir * (0.5 * length) + wind * (0.00045 * length);
    let mut prev = head;
    for i in 1..=12 {
        let t = i as f32 / 12.;
        let next = head.lerp(control, t).lerp(control.lerp(end, t), t);
        streak(
            out,
            next,
            prev,
            0.72 + 7.6 * t,
            Vec4::new(0.86, 0.9, 0.93, opacity * (1.05 - t)),
            false,
        );
        prev = next;
    }
}

fn flare(shot: &Projectile, wind: Vec3, core: f32, out: &mut Batch) {
    let phase = shot.id as f32 * 1.7 + shot.age * 24.;
    let r = core.max(0.48) * (1. + 0.09 * phase.sin());
    puff(
        out,
        shot.p,
        r * 4.8,
        Vec4::new(2.6, 0.37, 0.035, 0.42),
        true,
    );
    puff(out, shot.p, r * 1.65, Vec4::new(4.8, 3.4, 1.6, 1.), true);
    let mut prev = shot.p;
    for i in 1..=5 {
        let t = i as f32 * 0.2;
        let dt = shot.age.min(0.21) * t;
        // Integrate backwards through the game's flare drag and gravity.
        let back = (1.2 * dt).exp_m1() / 1.2;
        let next = shot.p - (shot.v - wind) * back - Vec3::Y * (8. / 1.2 * (back - dt));
        streak(
            out,
            next,
            prev,
            r * (0.65 + t),
            Vec4::new(0.92, 0.81, 0.68, 0.36 * (1.1 - t)),
            false,
        );
        if i <= 2 {
            streak(
                out,
                next,
                prev,
                r * (1.2 - t),
                Vec4::new(2.4, 0.63, 0.08, 1. - 2. * t),
                true,
            );
        }
        prev = next;
    }
}

fn airburst(e: &Event, age: f32, wind: Vec3, out: &mut Batch) {
    let size = if e.kind == EventKind::Destroyed {
        // The energy of the final gun round is not the aircraft's fireball.
        1.15
    } else if e.energy.is_finite() && e.energy > 0. {
        e.energy.cbrt().clamp(0.24, 1.8)
    } else {
        1.
    };
    let flash = (1. - age / 0.21).max(0.);
    let fire = (1. - age / 1.45).max(0.);
    let smoke = (age / 0.32).min(1.) * (1. - age / 4.8);
    // Explosion and Destroyed carry the aircraft's velocity, unlike Hit.
    let velocity = if e.v.is_finite() { e.v } else { Vec3::ZERO };
    let drift = |t: f32| e.p + wind * t + velocity * ((1. - (-4. * t).exp()) * 0.25);
    let center = drift(age) + Vec3::Y * (age * 4. * size);
    let spread = (1. - (-age * 3.4).exp()) * size;
    puff(
        out,
        e.p,
        size * (38. - 23. * flash),
        Vec4::new(4.5, 3.6, 2.2, flash * flash),
        true,
    );
    puff(
        out,
        center,
        6. * size + 11. * spread,
        Vec4::new(3.3, 0.95, 0.14, fire * fire),
        true,
    );

    // Keep lobes and sparks attached to the event as older queue entries
    // disappear. The camera and render frame count never enter this pattern.
    let phase = e.source as f32 * 2.3 + e.target as f32 * 1.7 + e.time * 0.9;
    for i in 0..14 {
        let k = i as f32;
        let y = (k + 0.5) / 7. - 1.;
        let horizontal = (1. - y * y).sqrt();
        let (s, c) = (phase + k * 2.39996).sin_cos();
        let dir = Vec3::new(horizontal * c, y, horizontal * s);
        let variation = 0.84 + 0.16 * (phase + k * 4.1).sin();
        if i % 2 == 0 {
            let lobe = center + dir * (12. * spread * variation);
            let radius = variation * (3. * size + 9. * spread);
            let ash = Vec4::new(0.115, 0.105, 0.096, 0.62 * smoke);
            puff(out, lobe, radius + size * age * 2.7, ash, false);
            puff(
                out,
                lobe,
                radius,
                Vec4::new(2.3, 0.28, 0.025, 0.93 * fire),
                true,
            );
        }
        let life = 0.95 * variation;
        if age < life {
            let v = dir * (62. * variation * size);
            let at = |t: f32| drift(t) + v * t - Vec3::Y * (4.9 * t * t);
            let color = Vec4::new(3., 0.86, 0.09, 1. - age / life);
            streak(
                out,
                at((age - 0.09).max(0.)),
                at(age),
                size * 0.52,
                color,
                true,
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn live_shots_append_visible_cores_and_trails() {
        let p = Vec3::new(1160., 500., 6200.);
        let mut snap = Snapshot::default();
        let mut batch = Batch::default();
        for kind in [
            Kind::Gun,
            Kind::Radar,
            Kind::Infrared,
            Kind::Ground,
            Kind::Flare,
        ] {
            snap.shots = vec![Projectile {
                p,
                kind,
                age: 0.4,
                ttl: 3.,
                v: Vec3::NEG_Z * 750.,
                trail_start: p + Vec3::Z * 300.,
                ..Projectile::default()
            }];
            let (n, m) = (batch.sprites.len(), batch.lines.len());
            collect(&snap, p + Vec3::Z * 450., &mut batch);
            assert!(batch.sprites[n..]
                .iter()
                .any(|s| s.glow && s.p.distance(p) <= 2.2));
            let lines = &batch.lines[m..];
            assert!(lines.iter().any(|l| l.glow && l.a.z > l.b.z));
            assert!(lines.iter().all(|l| l.a.z <= p.z + 300. && l.width > 0.));
            if kind == Kind::Gun {
                assert!(lines.iter().all(|l| l.a.distance(p) <= 10.));
            }
            if kind != Kind::Gun {
                assert!(lines.iter().any(|l| !l.glow && l.color.w < 1.));
            }
        }
        snap.shots.clear();
        let mut next = Batch::default();
        collect(&snap, p, &mut next);
        assert!(next.lines.is_empty() && next.sprites.is_empty());
    }

    #[test]
    fn wake_follows_the_turn_and_the_motor_cuts_out() {
        let end = Vec3::new(300., 0., 400.);
        for (kind, cutoff) in [(Kind::Radar, 8.), (Kind::Infrared, 4.), (Kind::Ground, 4.)] {
            let mut shot = Projectile {
                kind,
                v: Vec3::NEG_Z * 520.,
                trail_start: end,
                age: cutoff - 1.,
                ..Projectile::default()
            };
            let mut hot = Batch::default();
            missile(&shot, Vec3::ZERO, 0.3, &mut hot);
            assert!(hot.lines.iter().any(|l| l.glow));
            assert!(hot.lines.iter().any(|l| l.a.distance(end) < 0.01));
            // Mid-flight, the wake bends away from a straight chord.
            assert!(hot.lines.iter().any(|l| l.a.z > 190. && l.a.x < 100.));
            shot.age = cutoff + 1.;
            let mut cold = Batch::default();
            missile(&shot, Vec3::ZERO, 0.3, &mut cold);
            assert!(cold.lines.iter().all(|l| !l.glow));
            assert!(cold.sprites.iter().any(|s| s.glow && s.p == shot.p));
            assert!(cold.lines.iter().any(|l| l.color.w < 0.12 && l.a == end));
        }
    }

    fn draw(s: &Snapshot) -> Batch {
        let mut batch = Batch::default();
        collect(s, Vec3::ZERO, &mut batch);
        batch
    }

    #[test]
    fn gravity_bomb_has_a_body_but_no_motor_or_spent_wake() {
        let p = Vec3::new(1160., 500., 6200.);
        let mut s = Snapshot::default();
        s.shots.push(Projectile {
            kind: Kind::Bomb,
            p,
            v: Vec3::NEG_Y * 128.,
            age: 1.,
            trail_start: p + Vec3::Y * 100.,
            ..Projectile::default()
        });
        let body = draw(&s);
        assert!(body.sprites.is_empty() && !body.lines.is_empty());
        assert!(body
            .lines
            .iter()
            .all(|l| { !l.glow && l.a.distance(p) < 1.5 && l.b.distance(p) < 1.5 }));
        let shot = s.shots.pop().unwrap();
        s.events.push(Event {
            kind: EventKind::Impact,
            weapon: Kind::Bomb,
            source: 1,
            v: shot.v,
            ..Event::default()
        });
        let spent = draw(&s);
        assert!(spent.lines.is_empty() && spent.sprites.is_empty());
    }

    #[test]
    fn live_cannon_hit_leaves_only_a_brief_shower_of_sparks() {
        use sky_battle::{weapons::Arsenal, Command, Order, Plane, Pose, Rules, Team, DT};
        let mut gun = Arsenal::default();
        let plane = |id, team, z| Plane {
            id,
            team,
            pose: Pose {
                p: Vec3::new(0., 4500., z),
                v: Vec3::NEG_Z * 250.,
                ..Pose::default()
            },
            ..Plane::default()
        };
        let mut s = Snapshot {
            planes: vec![plane(1, Team::Blue, 0.), plane(5, Team::Red, -600.)],
            ..Snapshot::default()
        };
        s.planes[0].locked = Some(5);
        let rules = Rules::default();
        for tick in 0..120 {
            s.time += DT;
            for p in &mut s.planes {
                p.pose.p += p.pose.v * DT;
            }
            let cmd = Command {
                gun: tick == 0,
                ..Default::default()
            };
            gun.advance(
                &mut s,
                &[Order {
                    id: 1,
                    command: cmd,
                    ..Default::default()
                }],
                &rules,
                DT,
            );
            if tick == 0 {
                assert!(draw(&s).lines.iter().any(|l| l.glow));
            }
            if s.events.iter().any(|e| e.kind == EventKind::Hit) {
                break;
            }
        }
        let hit = s
            .events
            .iter()
            .find(|e| e.kind == EventKind::Hit)
            .expect("live hit");
        assert_eq!((hit.weapon, hit.target), (Kind::Gun, 5));
        assert!(s.shots.is_empty());
        s.time += 0.04;
        let sparks = draw(&s);
        assert!(sparks.lines.iter().any(|l| l.glow) && sparks.sprites.iter().all(|p| p.glow));
        s.time += 0.25;
        let end = draw(&s);
        assert!(end.sprites.is_empty() && end.lines.is_empty());
    }

    #[test]
    fn destroyed_awacs_gets_one_moving_burst_even_when_events_coincide() {
        let p = Vec3::new(100., 4500., 0.);
        let kill = Event {
            kind: EventKind::Destroyed,
            weapon: Kind::Gun,
            source: 1,
            target: 10,
            p,
            v: Vec3::X * 250.,
            energy: 0.055,
            time: 1.,
            ..Event::default()
        };
        let hit = Event {
            kind: EventKind::Hit,
            ..kill
        };
        let mut s = Snapshot {
            time: 1.2,
            planes: vec![sky_battle::Plane {
                id: 10,
                role: Role::Awacs,
                ..Default::default()
            }],
            events: vec![hit, kill],
            ..Snapshot::default()
        };
        let fallback = draw(&s);
        assert!(fallback.sprites.iter().any(|q| q.glow && q.p.x > p.x + 30.));
        s.events = vec![kill];
        let alone = draw(&s);
        assert_eq!(alone.lines.len(), fallback.lines.len());
        let blast = Event {
            kind: EventKind::Explosion,
            weapon: Kind::Radar,
            energy: 1.1,
            ..kill
        };
        s.events = vec![blast];
        let missile = draw(&s);
        assert!(missile.sprites.iter().any(|q| q.glow && q.p.x > p.x + 30.));
        s.events = vec![hit, kill, blast];
        let both = draw(&s);
        assert_eq!(both.sprites.len(), missile.sprites.len());
        assert_eq!(both.lines.len(), missile.lines.len());
        s.events[2].kind = EventKind::Breakup;
        let other = draw(&s);
        assert!(other.lines.is_empty() && other.sprites.is_empty());
        s.events.clear();
        assert!(draw(&s).sprites.is_empty());
    }

    #[test]
    fn only_airborne_explosions_flash_then_drift_and_expire() {
        let floor = sky_world::relief::floor(1160., 6200.) as f32;
        let p = Vec3::new(1160., floor + 6., 6200.);
        let air = Event {
            kind: EventKind::Explosion,
            time: 3.,
            p: p + Vec3::Y,
            ..Event::default()
        };
        let mut snap = Snapshot {
            events: vec![
                Event { p, ..air },
                Event {
                    building: 11,
                    ..air
                },
                Event {
                    kind: EventKind::Impact,
                    ..air
                },
                Event {
                    kind: EventKind::Hit,
                    ..air
                },
            ],
            time: 3.1,
            wind: Vec3::X * 14.,
            ..Snapshot::default()
        };
        let empty = draw(&snap);
        assert!(empty.sprites.is_empty() && empty.lines.is_empty());
        snap.events.push(air);
        let hot = draw(&snap);
        assert!(hot.sprites.iter().any(|s| s.glow && s.p == air.p));
        assert!(hot.lines.iter().any(|l| l.glow));
        snap.time = 5.;
        let ash = draw(&snap);
        assert!(!ash.sprites.is_empty() && ash.lines.is_empty());
        assert!(ash.sprites.iter().all(|s| !s.glow && s.p.x > air.p.x));
        for time in [2.9, 7.9] {
            snap.time = time;
            let out = draw(&snap);
            assert!(out.sprites.is_empty() && out.lines.is_empty());
        }
    }
}
