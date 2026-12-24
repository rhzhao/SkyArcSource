use super::*;

// Match the gun model in weapons.rs. The trigger window leaves a little
// room inside the weapon's 0.12 rad correction for gravity and track age.
const GUN_SPEED: f32 = 1000.;
const GUN_ALIGNMENT: f32 = 0.994;

/// Each fighter has its own clock for discrete commands. No contact survives
/// a missing scan, even if the controller still reports the old lock.
#[derive(Default)]
pub struct Brain {
    next_missile: Option<f32>,
    pending_stock: Option<u16>,
    next_flare: f32,
}

impl Brain {
    pub fn decide(
        &mut self,
        me: &Plane,
        scope: &Scope,
        rules: &Rules,
        time: f32,
        _dt: f32,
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
