//! Cross-module handoff. No damage, impact or fire events are fabricated.
use glam::{Quat, Vec3};
use sky_battle::{Battle, Command, EventKind, Kind, Pose, Status, Team, DT};

fn stage() -> Pose {
    Pose {
        p: Vec3::new(1029., 849., -1293.),
        v: Vec3::NEG_Z * 220.,
        q: Quat::IDENTITY,
    }
}

#[test]
fn save_survives_a_return_mid_fall_and_refuses_corrupt_or_changed_data() {
    let root = std::env::temp_dir().join(format!(
        "sky-landscape-{}-{:?}",
        std::process::id(),
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    std::fs::create_dir(&root).unwrap();
    let path = root.join("Saves/arc07.sav");
    let mut p = stage();
    let partial;
    {
        let mut b = Battle::new(p);
        b.ai_enabled = false;
        b.attach(&root).unwrap();
        b.input.launch = Some(Kind::Bomb);
        for _ in 0..14 * 120 {
            b.step(p, Vec3::ZERO, DT);
            p.p += p.v * DT;
        }
        let w = b.snap.wards.iter().find(|w| w.id == 29).unwrap();
        assert!(w.collapse > 0. && w.collapse < 1.);
        partial = w.collapse;
    }
    {
        let mut b = Battle::new(stage());
        b.ai_enabled = false;
        b.attach(&root).unwrap();
        assert_eq!(b.snap.wards[0].collapse, partial);
        assert!(b.snap.fires.is_empty());
        let mut crash = stage();
        crash.p = Vec3::new(1596., 14.45, 236.);
        b.player_crash(crash, false);
        for _ in 0..12 * 120 {
            b.step(crash, Vec3::X * 6., DT)
        }
        assert_eq!(b.snap.wards[0].collapse, 1.);
        assert!(b.snap.burn.iter().any(|c| c.charred > 0.));
    }
    {
        let mut b = Battle::new(stage());
        b.attach(&root).unwrap();
        assert_eq!(b.snap.wards[0].collapse, 1.);
        assert!(b.snap.burn.iter().any(|c| c.charred > 0.));
        assert!(b.snap.burn.iter().all(|c| c.flame == 0.));
        assert!(b.snap.fires.is_empty());
        // A second pilot or a newer build replaced the save while we flew.
        std::fs::write(&path, b"different edition").unwrap();
        b.player_crash(
            Pose {
                p: Vec3::new(1324., 14., 260.),
                ..stage()
            },
            false,
        );
        b.checkpoint();
        assert!(b.save_failed);
    }
    let mut another = Battle::new(stage());
    assert!(another.attach(&root).is_err() && another.save_failed);
    drop(another);
    assert_eq!(std::fs::read(&path).unwrap(), b"different edition");
    std::fs::remove_file(&path).unwrap();
    std::fs::remove_dir(root.join("Saves")).unwrap();
    std::fs::remove_dir(&root).unwrap();
}

#[test]
fn blue_two_has_one_mission_uses_real_arsenal_and_can_be_recalled() {
    let mut p = stage();
    p.p += Vec3::X * 4000.;
    let mut b = Battle::new(p);
    let target = sky_world::battle::buildings()
        .iter()
        .find(|x| x.id == 29)
        .unwrap()
        .center;
    for other in &mut b.snap.planes {
        if other.team == Team::Red {
            other.status = Status::Gone
        }
        if other.id == 2 {
            other.pose = Pose {
                p: target + Vec3::new(0., 200., 6000.),
                ..stage()
            };
        }
    }
    b.assign_strike(Some(target));
    b.assign_strike(None);
    for _ in 0..10 {
        b.step(p, Vec3::ZERO, DT);
    }
    assert_eq!(b.strike_target(), None);
    assert!(b.snap.shots.is_empty());
    b.assign_strike(Some(target));
    let mut launches = 0;
    let mut hit = false;
    for _ in 0..50 * 120 {
        b.input = Command::default();
        b.step(p, Vec3::ZERO, DT);
        for e in &b.snap.events {
            if e.time != b.snap.time || e.source != 2 || e.weapon != Kind::Ground {
                continue;
            }
            if e.kind == EventKind::Launch {
                launches += 1
            }
            if e.kind == EventKind::BuildingHit && e.building == 29 {
                hit = true
            }
        }
        if b.strike_target().is_none() && hit {
            break;
        }
    }
    assert_eq!(launches, 1);
    assert!(hit && b.snap.wards.iter().any(|w| w.id == 29 && w.damage > 0.));
    assert_eq!(b.strike_target(), None);
}
