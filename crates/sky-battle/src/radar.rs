use super::*;
use sky_world::relief;

fn flying(p: &Plane) -> bool {
    p.status == Status::Flying && p.hp > 0. && p.pose.p.is_finite()
}

// The mountain mesh is piecewise planar. A ray can only reach its smallest
// clearance on a triangle edge (x, z or x + z on the grid) or at an endpoint.
// Use the live world survey, including edited ridges, regardless of camera LOD.
fn clear(a: Vec3, b: Vec3) -> bool {
    let (a, b) = (a.as_dvec3(), b.as_dvec3());
    let above = |p: glam::DVec3| p.y > f64::from(relief::coarse(p.x, p.z)).max(0.);
    if !above(a) || !above(b) {
        return false;
    }
    let step = relief::STEP as f64;
    for (u, v) in [(a.x, b.x), (a.z, b.z), (a.x + a.z, b.x + b.z)] {
        let lo = (u.min(v) / step).floor() as i32;
        let hi = (u.max(v) / step).ceil() as i32;
        for edge in lo.saturating_add(1)..hi {
            let t = (f64::from(edge) * step - u) / (v - u);
            if !above(a.lerp(b, t)) {
                return false;
            }
        }
    }
    true
}

fn detects(sensor: &Plane, target: &Plane, rules: &Rules) -> bool {
    let reach = match sensor.role {
        Role::Fighter => rules.fighter_radar,
        Role::Awacs => rules.awacs_radar,
    };
    sensor.radar
        && sensor.pose.p.distance(target.pose.p) <= reach
        && clear(sensor.pose.p, target.pose.p)
}

/// Rebuild each observer's picture from this snapshot. Own and relay are
/// independent observations of one hostile track. Alerts never create tracks.
pub fn scan(observer: &Plane, planes: &[Plane], shots: &[Projectile], rules: &Rules) -> Scope {
    let mut scope = Scope {
        owner: observer.id,
        ..Scope::default()
    };
    if !flying(observer) {
        return scope;
    }
    let origin = observer.pose.p;
    // Missile warnings have priority and do not require our radar to be on.
    for shot in shots {
        if shot.team != observer.team
            && matches!(shot.kind, Kind::Radar | Kind::Infrared)
            && shot.target == Some(observer.id)
            && shot.ttl > 0.
            && shot.p.is_finite()
            && clear(origin, shot.p)
        {
            scope.threats.push(Threat {
                from: shot.owner,
                bearing: (shot.p - origin).normalize_or_zero(),
                missile: true,
            });
        }
    }
    for enemy in planes {
        if enemy.team == observer.team || !flying(enemy) {
            continue;
        }
        let own = detects(observer, enemy, rules);
        let relay = planes.iter().any(|ally| {
            ally.team == observer.team
                && ally.role == Role::Awacs
                && ally.id != observer.id
                && flying(ally)
                && detects(ally, enemy, rules)
        });
        if own || relay {
            scope.tracks.push(Track {
                id: enemy.id,
                role: enemy.role,
                p: enemy.pose.p,
                v: enemy.pose.v,
                own,
                relay,
                range: origin.distance(enemy.pose.p),
            });
        }
        // A lock made solely from relayed data does not illuminate the target.
        if enemy.locked == Some(observer.id) && detects(enemy, observer, rules) {
            scope.threats.push(Threat {
                from: enemy.id,
                bearing: (enemy.pose.p - origin).normalize_or_zero(),
                missile: false,
            });
        }
    }
    scope
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plane(id: Id, team: Team, p: Vec3) -> Plane {
        Plane {
            id,
            team,
            pose: Pose {
                p,
                ..Pose::default()
            },
            ..Plane::default()
        }
    }

    #[test]
    fn western_ridge_masks_then_reveals_a_fighter() {
        let me = plane(PLAYER, Team::Blue, Vec3::new(-20928., 600., 4160.));
        let mut enemy = plane(5, Team::Red, Vec3::new(-20928., 1800., 160.));
        enemy.locked = Some(me.id);
        // Both aircraft remain clear of the ground even at the low point.
        assert!(relief::floor(-20928., 4160.) < 600.);
        assert!(relief::floor(-20928., 160.) < 600.);
        assert!(relief::floor(-20928., 1024.) > 1000.);
        for (altitude, detected) in [(1800., true), (600., false), (1800., true)] {
            enemy.pose.p.y = altitude;
            let scope = scan(&me, &[me, enemy], &[], &Rules::default());
            assert_eq!(scope.tracks.len(), usize::from(detected));
            assert_eq!(scope.threats.len(), usize::from(detected));
        }
    }

    #[test]
    fn radar_off_keeps_only_live_friendly_awacs_contacts() {
        let mut me = plane(PLAYER, Team::Blue, Vec3::new(0., 5000., 0.));
        let enemy = plane(5, Team::Red, Vec3::new(0., 5000., -9000.));
        let mut relay = plane(9, Team::Blue, Vec3::new(0., 6000., 3000.));
        relay.role = Role::Awacs;
        let rules = Rules::default();
        let both = scan(&me, &[me, relay, enemy], &[], &rules);
        assert_eq!(both.tracks.len(), 1);
        assert!(both.tracks[0].own && both.tracks[0].relay);
        me.radar = false;
        let scope = scan(&me, &[me, relay, enemy], &[], &rules);
        assert_eq!(scope.tracks.len(), 1);
        let t = scope.tracks[0];
        assert_eq!((t.id, t.own, t.relay, t.range), (5, false, true, 9000.));
        relay.status = Status::Falling;
        assert!(scan(&me, &[me, relay, enemy], &[], &rules)
            .tracks
            .is_empty());

        // Only the relay is behind the western ridge. Our own line stays clear.
        relay.status = Status::Flying;
        relay.pose.p = Vec3::new(-20928., 600., 4160.);
        let mut enemy = plane(5, Team::Red, Vec3::new(-20928., 600., 160.));
        me.pose.p = Vec3::new(-20928., 1800., 160.);
        me.radar = true;
        let direct = scan(&me, &[me, relay, enemy], &[], &rules);
        assert_eq!(direct.tracks.len(), 1);
        assert!(direct.tracks[0].own && !direct.tracks[0].relay);

        // Opposite corners, with altitude making the slant range just under
        // 70 km. Move our fighter one metre beyond its own 35 km limit.
        relay.pose.p = Vec3::new(24500., 6500., 24500.);
        enemy.pose.p = Vec3::new(-24500., 16300., -24500.);
        me.pose.p = enemy.pose.p + Vec3::X * rules.fighter_radar;
        let edge = scan(&me, &[me, relay, enemy], &[], &rules);
        assert!(edge.tracks[0].own && edge.tracks[0].relay);
        me.pose.p.x += 1.;
        let far = scan(&me, &[me, relay, enemy], &[], &rules);
        assert_eq!(far.tracks.len(), 1);
        assert!(!far.tracks[0].own && far.tracks[0].relay);

        // A further climb takes the target outside AWACS coverage too.
        assert!(relay.pose.p.distance(enemy.pose.p) < rules.awacs_radar);
        enemy.pose.p.y += 200.;
        assert!(relay.pose.p.distance(enemy.pose.p) > rules.awacs_radar);
        assert!(scan(&me, &[me, relay, enemy], &[], &rules)
            .tracks
            .is_empty());
    }

    #[test]
    fn passive_warnings_give_direction_without_revealing_tracks() {
        let mut me = plane(PLAYER, Team::Blue, Vec3::new(0., 5000., 0.));
        me.radar = false;
        let mut enemy = plane(5, Team::Red, Vec3::new(0., 5000., -9000.));
        enemy.locked = Some(me.id);
        let incoming = Projectile {
            owner: enemy.id,
            team: enemy.team,
            p: me.pose.p + Vec3::X * 1200.,
            target: Some(me.id),
            kind: Kind::Infrared,
            ttl: 10.,
            ..Projectile::default()
        };
        let diverted = Projectile {
            target: None,
            ..incoming
        };
        let scope = scan(&me, &[me, enemy], &[incoming, diverted], &Rules::default());
        assert!(scope.tracks.is_empty());
        assert_eq!(scope.threats.len(), 2);
        let missile = scope.threats[0];
        let lock = scope.threats[1];
        assert!(missile.missile && missile.bearing.abs_diff_eq(Vec3::X, 1e-6));
        assert!(!lock.missile && lock.bearing.abs_diff_eq(Vec3::NEG_Z, 1e-6));
    }
}
