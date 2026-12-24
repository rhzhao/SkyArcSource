p='crates/sky-battle/src/air.rs';s=open(p).read()
def r(a,b,n=1):
    global s
    assert s.count(a)>=1,a
    s=s.replace(a,b)
r('''/// Aircraft turn back before the edge of the map (half extent 24576 m).
const EDGE: f32 = 22800.;''','''/// Nobody flies beyond this. The map itself ends at 24576 m.
const EDGE: f32 = 23500.;''')
r("p.x.abs().max(p.z.abs()) < EDGE - 1500.)","p.x.abs().max(p.z.abs()) < EDGE - 3000.)")
r("over_terrain(&plane.pose, inside_map(plane.pose.p, want))","over_terrain(&plane.pose, inside_map(plane, want))")
a=s.index("/// Bend a course back before");b=s.index("/// Raise (or, facing a wall")
s=s[:a]+'''/// Bend a course along the edge of the map early enough for the turn to fit.
fn inside_map(me: &Plane, want: Vec3) -> Vec3 {
    let speed = me.pose.v.length();
    // Distance used by a 90 degree turn, including the time to roll into it.
    let room = match me.role {
        Role::Fighter => 1.3 * speed * speed / 55. + 2. * speed,
        Role::Awacs => 6000.,
    };
    let reach = Vec2::new(want.x, want.z).length();
    let p = me.pose.p;
    // Largest outward share of the course still allowed at this distance.
    let limit = |p: f32| ((EDGE - p.abs()) / room).clamp(-1., 1.) * reach;
    // Work in outward coordinates. What one axis loses goes to the other,
    // otherwise normalizing would restore the outward course.
    let out = Vec2::new(p.x.signum(), p.z.signum());
    let (max, mut w) = (
        Vec2::new(limit(p.x), limit(p.z)),
        Vec2::new(want.x, want.z) * out,
    );
    let rest = |v: f32| (reach * reach - v * v).max(0.).sqrt();
    if w.x > max.x {
        w = Vec2::new(max.x, if w.y > 0. { 1. } else { -1. } * rest(max.x));
    }
    if w.y > max.y {
        w = Vec2::new(rest(max.y), max.y);
        if w.x > max.x {
            w.x = -w.x;
        }
    }
    let w = w * out;
    Vec3::new(w.x, want.y, w.y)
}
'''+s[b:]
r('''        .filter(|q| q.id != me.id && q.status != Status::Gone)
    {''','''        .filter(|q| q.id != me.id && q.team == me.team && q.status != Status::Gone)
    {''')
r("/// Push away from any aircraft that","/// Push away from any friendly aircraft that")
r("would pass too close within three seconds.","would pass too close within three\n/// seconds. Enemies are left out, their position may not be on any scope.")
r('''    // Wanted acceleration, split into the vertical plane and sideways. Near
    // level the climb angle comes first and the turn uses the lift that is
    // left, so a hard turn low over the sea does not sink. Steep manoeuvres
    // take the shortest arc.''','''    // Wanted acceleration, split into the vertical plane and sideways. Near
    // level the climb angle comes first, with up to 60% of the lift, so a hard
    // turn low over the sea does not sink. The turn always keeps the rest.
    // Steep manoeuvres take the shortest arc.''')
r("(v * k.turn_gain * climb).clamp(-limit, limit);","(v * k.turn_gain * climb).clamp(-0.6 * limit, 0.6 * limit);")
r('plane.pose.p.x.abs().max(plane.pose.p.z.abs()) < EDGE)','plane.pose.p.x.abs().max(plane.pose.p.z.abs()) < EDGE)')
k="    #[test]\n    fn arbitrary_orders"
r(k,'''    #[test]
    fn first_draft_ridge_collision_stays_fixed() {
        // Aircraft 3 met this ridge at tick 1171 of the arbitrary orders test
        // before terrain was sampled along the curve of the turn.
        let mut one = [Plane {
            id: 3,
            pose: Pose {
                p: Vec3::new(-6711.708, 2956.402, -3173.0889),
                q: Quat::from_xyzw(0.063120835, 0.463341, -0.031525366, 0.88336694),
                v: Vec3::new(-157.63843, 38.48095, -108.8433),
            },
            ..Plane::default()
        }];
        let order = |tick| Order {
            id: 3,
            direction: if tick < 840 {
                Vec3::new(-0.77194893, -0.029765308, 0.5456575)
            } else {
                Vec3::new(0.3832829, 0.16405623, -0.71063066)
            },
            speed: if tick < 840 { 195.21747 } else { 277.74503 },
            ..Order::default()
        };
        for tick in 812..1260 {
            advance(&mut one, &[order(tick)], 0., DT);
            assert!(above_ground(one[0].pose.p) > 20., "{tick} {:?}", one[0]);
        }
    }

    #[test]
    fn fast_aircraft_turn_back_before_every_edge_and_corner() {
        let mut deepest = 0f32;
        for (p, d) in [
            (Vec3::new(19000., 4500., 3000.), Vec3::X),
            (Vec3::new(3000., 4500., -19000.), Vec3::NEG_Z),
            (Vec3::new(-19000., 4500., 0.), Vec3::new(-1., 0., 0.01)),
            (Vec3::new(18000., 4500., 18000.), Vec3::new(1., 0., 1.)),
        ] {
            let d = d.normalize();
            let mut one = [Plane {
                id: 5,
                team: Team::Red,
                pose: cruising(p, d, 360.),
                ..Plane::default()
            }];
            let order = [Order {
                id: 5,
                direction: d,
                speed: 360.,
                ..Order::default()
            }];
            for _ in 0..120 * 60 {
                advance(&mut one, &order, 0., DT);
                let p = one[0].pose.p;
                deepest = deepest.max(p.x.abs().max(p.z.abs()));
            }
        }
        println!("furthest from the centre {deepest:.0} m");
        assert!(deepest < 24000., "{deepest}");
    }

    #[test]
    fn unseen_enemies_do_not_change_a_course() {
        let me = Plane {
            id: 2,
            pose: cruising(Vec3::new(0., 3000., 6000.), Vec3::NEG_Z, 240.),
            ..Plane::default()
        };
        let mut other = Plane {
            id: 5,
            team: Team::Red,
            pose: cruising(Vec3::new(5., 3000., 5700.), Vec3::Z, 240.),
            ..Plane::default()
        };
        assert_eq!(separation(&me, &[me, other]), Vec3::ZERO);
        other.team = Team::Blue;
        assert!(separation(&me, &[me, other]).length() > 0.1);
    }

'''+k)
open(p,'w').write(s)
