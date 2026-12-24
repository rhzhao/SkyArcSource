//! Ten aircraft low over the bay. Renders the same frame with and without the
//! other nine, then looks for each one, its reflection and its shadow.
//!
//! SKYARC_BATTLE_OUT=<dir> cargo test --release -p sky-arc \
//!   --no-default-features --features dev battle_fleet -- --ignored --nocapture
use super::*;
use crate::capture::Capture;
use sky_battle::{Battle, Event, EventKind, Fragment, Part, Pose, Role, Status, PLAYER};

const SIZE: [u32; 2] = [1600, 900];

struct View {
    vp: Mat4,
    origin: Vec3,
}
impl View {
    /// Pixel position and pixels per metre there.
    fn pixel(&self, world: Vec3) -> Option<(glam::Vec2, f32)> {
        let h = self.vp * (world - self.origin).extend(1.);
        if h.w <= 1. {
            return None;
        }
        let size = glam::Vec2::new(SIZE[0] as f32, SIZE[1] as f32);
        let at = (glam::Vec2::new(h.x, -h.y) / h.w * 0.5 + 0.5) * size;
        let up = glam::Vec3::new(self.vp.x_axis.y, self.vp.y_axis.y, self.vp.z_axis.y).length();
        let inside = at.cmpge(glam::Vec2::ZERO).all() && at.cmplt(size).all();
        inside.then_some((at, 0.5 * size.y * up / h.w))
    }
}
/// Pixels that changed by more than `limit` in a square, and the mean change
/// of brightness there.
fn compare(a: &[u8], b: &[u8], at: glam::Vec2, half: f32, limit: u32) -> (usize, f32) {
    let (mut changed, mut sum, mut count) = (0, 0., 0.);
    let span = |c: f32, side: u32| (c - half).max(0.) as u32..((c + half).max(0.) as u32 + 1).min(side);
    for y in span(at.y, SIZE[1]) {
        for x in span(at.x, SIZE[0]) {
            let i = ((y * SIZE[0] + x) * 4) as usize;
            let d: i32 = (0..3).map(|k| i32::from(b[i + k]) - i32::from(a[i + k])).sum();
            let size: u32 = (0..3).map(|k| u32::from(b[i + k].abs_diff(a[i + k]))).sum();
            changed += usize::from(size > limit);
            sum += d as f32 / 3.;
            count += 1.;
        }
    }
    (changed, sum / f32::max(count, 1.))
}

#[test]
#[ignore = "Requires a desktop GPU. Set SKYARC_BATTLE_OUT to the output directory."]
fn battle_fleet_is_drawn_reflected_and_shaded() {
    let dir = std::path::PathBuf::from(std::env::var_os("SKYARC_BATTLE_OUT").unwrap());
    std::fs::create_dir_all(&dir).unwrap();
    let mut session = Session::new(0, false);
    session.seek(200);
    let s = session.sample();
    let mut battle = Battle::new(Pose { p: s.p, q: s.q, v: s.v });
    let ahead = Vec3::new(s.v.x, 0., s.v.z).normalize();
    let right = ahead.cross(Vec3::Y);
    let heading = glam::Quat::from_rotation_arc(Vec3::NEG_Z, ahead);
    for (i, p) in battle.snap.planes.iter_mut().filter(|p| p.id != PLAYER).enumerate() {
        let column = (i % 3) as f32 - 1.;
        let row = (i / 3) as f32;
        let mut spot = s.p + ahead * (120. + 75. * row) + right * column * (42. + 26. * row);
        spot.y = 27. + 13. * row;
        p.pose = Pose { p: spot, q: heading * glam::Quat::from_rotation_z(0.25 * column), v: s.v };
        p.status = Status::Flying;
        p.lost = Part::Body;
    }
    assert_eq!(battle.snap.planes.len(), 10);
    let cap = Capture::new(SIZE, 1);
    let day = Settings { time_of_day: TimeOfDay::Day, ..Default::default() };
    let dark = Settings { time_of_day: TimeOfDay::Night, ..day };
    let (_, vp) = Renderer::camera_frame(&s, day, SIZE[0] as f32 / SIZE[1] as f32);
    let view = View { vp, origin: s.p };
    let sun = day.time_of_day.sun();

    for (rays, opt, name) in [
        (true, day, "01-rays.png"),
        (false, day, "02-raster.png"),
        (true, dark, "05-night-rays.png"),
        (false, dark, "06-night-raster.png"),
    ] {
        session.rays = rays;
        // Reflections are faint at night. Nothing but the aircraft differs, so
        // any change at all in the sea comes from them.
        let night = opt.time_of_day == TimeOfDay::Night;
        let limit = if night { 0 } else { 18 };
        let mut alone = Battle::new(Pose { p: s.p, q: s.q, v: s.v });
        for p in alone.snap.planes.iter_mut().filter(|p| p.id != PLAYER) {
            p.status = Status::Gone;
        }
        session.battle = Some(alone);
        let empty = cap.render(&session, opt);
        let mut full = Battle::new(Pose { p: s.p, q: s.q, v: s.v });
        full.snap = battle.snap.clone();
        session.battle = Some(full);
        let image = cap.render(&session, opt);
        cap.shot(&session, opt, &dir.join(name));

        let (mut reflected, mut shaded) = (0, 0);
        let mirrors: Vec<_> = battle.snap.planes.iter()
            .filter_map(|p| view.pixel(p.pose.p * Vec3::new(1., -1., 1.)).map(|(at, m)| (at, 12. * m)))
            .collect();
        for p in battle.snap.planes.iter().filter(|p| p.id != PLAYER) {
            let size = if p.role == Role::Awacs { 18. } else { 8. };
            let (at, metre) = view.pixel(p.pose.p).unwrap_or_else(|| panic!("plane {} is off screen", p.id));
            let (seen, _) = compare(&empty, &image, at, size * metre, limit);
            let mirror = view.pixel(p.pose.p * Vec3::new(1., -1., 1.))
                .map_or(0, |(at, m)| compare(&empty, &image, at, 1.5 * size * m, limit).0);
            // Only shadows clear of every reflection can prove themselves.
            let shadow = view.pixel(p.pose.p - sun * (p.pose.p.y / sun.y))
                .filter(|(at, m)| mirrors.iter().all(|(q, r)| at.distance(*q) > r + 5. * m))
                .map(|(at, m)| compare(&empty, &image, at, 4. * m, limit));
            eprintln!("{name} plane {}: seen {seen} px, reflection {mirror} px, shadow {shadow:?}", p.id);
            assert!(seen > 40, "plane {} is missing", p.id);
            reflected += usize::from(mirror > 15);
            shaded += usize::from(shadow.is_some_and(|(n, change)| n > 8 && change < -1.));
        }
        assert!(reflected >= 5, "{name}: {reflected} reflections");
        assert!(night || shaded >= 1, "{name}: no aircraft shadow on the water");
    }

    // A wing comes off and burns. Effects come from flight_fx and fire_fx.
    let snap = &mut session.battle.as_mut().unwrap().snap;
    snap.time = 3.;
    let i = snap.planes.iter().position(|p| p.id == 5).unwrap();
    let plane = &mut snap.planes[i];
    plane.status = Status::Falling;
    plane.lost = Part::Port;
    plane.hp = 0.;
    let pose = plane.pose;
    let wing = Pose { p: pose.p + Vec3::new(-14., 5., 6.), q: pose.q * glam::Quat::from_rotation_z(0.9), v: pose.v };
    snap.debris.push(Fragment { owner: 5, part: Part::Port, pose: wing, age: 0.4 });
    for kind in [EventKind::Breakup, EventKind::Explosion] {
        snap.events.push(Event { kind, p: pose.p, v: pose.v, target: 5, energy: 1., time: 2.6, ..Default::default() });
    }
    session.rays = true;
    cap.shot(&session, day, &dir.join("03-breakup.png"));

    // Six seconds later the flash is over and the open wing root is visible.
    let snap = &mut session.battle.as_mut().unwrap().snap;
    snap.events.clear();
    snap.time = 9.;
    cap.shot(&session, day, &dir.join("04-wing-lost.png"));

    // From the cockpit. Once the player's wreck is gone nothing of it may stay,
    // whether or not a wing had come off. A restart brings the cockpit back.
    let inside = Settings { camera: 7, ..day };
    let mut cockpit = |status: Status, lost: Part| {
        let mut fresh = Battle::new(Pose { p: s.p, q: s.q, v: s.v });
        fresh.snap.planes.retain(|p| p.id == PLAYER);
        fresh.snap.planes[0].status = status;
        fresh.snap.planes[0].lost = lost;
        session.battle = Some(fresh);
        cap.render(&session, inside)
    };
    let changed = |a: &[u8], b: &[u8]| {
        let half = SIZE[0] as f32;
        compare(a, b, glam::Vec2::new(0.5 * half, 0.5 * SIZE[1] as f32), half, 18).0
    };
    let alive = cockpit(Status::Flying, Part::Body);
    let whole = cockpit(Status::Gone, Part::Body);
    let broken = cockpit(Status::Gone, Part::Port);
    let restarted = cockpit(Status::Flying, Part::Body);
    let pixels = (SIZE[0] * SIZE[1]) as usize;
    eprintln!("cockpit: gone {} px, broken {} px, restarted {} px of {pixels}",
        changed(&alive, &whole), changed(&whole, &broken), changed(&alive, &restarted));
    assert!(changed(&alive, &whole) > pixels / 10, "the cockpit is still drawn");
    assert!(changed(&whole, &broken) < pixels / 500, "the broken airframe is still drawn");
    assert!(changed(&alive, &restarted) < pixels / 500, "the cockpit did not come back");
}
