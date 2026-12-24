use glam::{Quat, Vec3};
use sky_battle::*;
fn bay() -> Pose {
    Pose {
        p: Vec3::new(1420., 2410., 2360.),
        q: Quat::IDENTITY,
        v: Vec3::NEG_Z * 235.,
    }
}
#[test]
fn cannon_to_debris_and_impact() {
    let mut p = bay();
    let mut b = Battle::new(p);
    b.ai_enabled = false;
    // A tail pursuit, competing pilots on hold. Real sensors, gun and physics.
    b.snap.planes[4].pose = Pose {
        p: p.p + Vec3::NEG_Z * 290.,
        ..p
    };
    b.input = Command {
        select: Some(5),
        gun: true,
        toggle_radar: true,
        ..Default::default()
    };
    let mut chain = vec![];
    let mut flying_piece = false;
    for i in 0..120 * 60 {
        if i < 250 {
            let lead = b.snap.plane(5).unwrap().pose;
            p.q = Quat::from_rotation_arc(Vec3::NEG_Z, (lead.p - p.p).normalize());
            p.v = p.forward() * 235.;
        }
        p.p += p.v * DT;
        b.step(p, Vec3::ZERO, DT);
        if i == 1 {
            assert!(!b.snap.player().radar && b.input.gun && !b.input.toggle_radar);
        }
        if i == 250 {
            b.input.gun = false;
        }
        if !b.snap.debris.is_empty() {
            flying_piece = true;
        }
        for e in b
            .snap
            .events
            .iter()
            .filter(|e| e.time == b.snap.time && e.target == 5)
        {
            if e.kind == EventKind::Hit {
                assert_eq!(e.weapon, Kind::Gun);
                assert!(e.energy < 1.);
            }
            if e.kind != EventKind::Launch {
                chain.push((e.kind, e.part));
            }
        }
        if b.snap.plane(5).unwrap().status == Status::Gone && b.snap.debris.is_empty() {
            break;
        }
    }
    let count = |k| chain.iter().filter(|(v, _)| *v == k).count();
    println!("{chain:?}");
    assert!(count(EventKind::Hit) > 1 && flying_piece);
    assert_eq!(count(EventKind::Breakup), 1);
    assert_eq!(count(EventKind::Destroyed), 1);
    assert_eq!(b.snap.plane(5).unwrap().status, Status::Gone);
    assert_eq!(
        chain
            .iter()
            .filter(|&&(k, p)| k == EventKind::Impact && p == Part::Body)
            .count(),
        1
    );
    assert_eq!(count(EventKind::Impact), 2);
    assert_eq!(count(EventKind::Explosion), 2);
}
#[test]
fn ground_missile_ignites_registered_factory() {
    let c = sky_world::battle::buildings()
        .iter()
        .find(|b| b.id == 29)
        .unwrap()
        .center;
    let mut p = Pose {
        p: c + Vec3::Y * 900.,
        q: Quat::from_rotation_arc(Vec3::NEG_Z, Vec3::NEG_Y),
        v: Vec3::NEG_Y * 200.,
    };
    let mut b = Battle::new(p);
    b.ai_enabled = false;
    b.input = Command {
        launch: Some(Kind::Ground),
        aim: Some(c),
        ..Default::default()
    };
    for _ in 0..480 {
        p.p += p.v * DT;
        b.step(p, Vec3::ZERO, DT);
        if !b.snap.fires.is_empty() {
            break;
        }
    }
    println!("{:?}", b.snap.events);
    assert!(b
        .snap
        .events
        .iter()
        .any(|e| e.kind == EventKind::BuildingHit && e.building == 29));
    assert!(b.snap.events.iter().any(|e| e.kind == EventKind::Explosion));
    assert!(b.snap.fires.iter().any(|f| f.building == 29 && f.size > 0.));
}
