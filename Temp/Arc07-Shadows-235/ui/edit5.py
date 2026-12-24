P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/mod.rs'
m=open(P).read()
def sub(a,b):
    global m
    assert m.count(a)==1,(m.count(a),a)
    m=m.replace(a,b)
sub('''                if let Some(s) = self.session.as_mut() {
                    if !s.is_quad() {
                        let t = s.throttle_target.unwrap_or(s.cur().extra[0]);
                        s.throttle_target =
                            Some((t + if a == ThrottleUp { 0.1 } else { -0.1 }).clamp(0., 1.2));
                    }
                }
''','''                if let Some(s) = self.session.as_mut() {
                    let t = s.throttle_target.unwrap_or(s.cur().extra[0]);
                    set_throttle(s, t + if a == ThrottleUp { 0.1 } else { -0.1 });
                }
''')
sub('''                let v = ui::lever_response(p.y - ry, rh);
                #[cfg(target_os = "ios")]
                if enters_detent(self.ui.lever, v) {
                    host::throttle_click();
                }
                self.ui.lever = Some(v);
                self.take_control();
                if let Some(s) = self.session.as_mut().filter(|s| !s.is_quad()) {
                    // Released lever holds its setting.
                    s.throttle_target = Some(f64::from(v));
                }
''','''                let v = ui::lever_response(p.y - ry, rh);
                self.take_control();
                // Released lever holds its setting. A crashed flight takes
                // none, so the handle neither moves nor clicks.
                let held = self.session.as_mut().is_some_and(|s| set_throttle(s, v.into()));
                #[cfg(target_os = "ios")]
                if held && enters_detent(self.ui.lever, v) {
                    host::throttle_click();
                }
                self.ui.lever = held.then_some(v);
''')
sub('''            Some(Action::Brake) => {
                self.ui.braking = true;
''','''            Some(Action::Brake) => {
                // `action` marked the HUD dirty on touch-down, so the lit
                // button is painted on the next frame.
                self.ui.braking = true;
''')
sub('''        if self.size != Vec2::new(w, h) || scale != self.scale {
''','''        if self.size != Vec2::new(w, h) {
            // Held rectangles and grips belong to the old layout. Let go, as
            // for a fold or hand change: a finger still down has to press
            // again. The throttle keeps its last setting.
            self.release_controls();
            self.hits.clear();
        }
        if self.size != Vec2::new(w, h) || scale != self.scale {
''')
sub('''/// Replay → hand flying in ARCADE+ (`Session::control(Event::None)`).
''','''/// Replay → hand flying in ARCADE+ (`Session::control(Event::None)`).
/// False when nothing changed hands, also for a crashed recording.
''')
sub('''    s.control(sky_sim::Event::None);
    true
}
''','''    s.control(sky_sim::Event::None);
    s.live
}

/// Lever setting for a jet the player is flying. A recording and a crashed
/// flight refuse it, so nothing is left behind for a later takeover.
fn set_throttle(s: &mut Session, value: f64) -> bool {
    if s.is_quad() || !s.live || s.crashed() {
        return false;
    }
    s.throttle_target = Some(value.clamp(0., 1.2));
    true
}
''')
sub('''        Some(4) if !s.finished() => s.toggle_gear(),
''','''        // Like the GEAR button: a recording at rest or at its last frame can
        // be taken over, a crashed one cannot.
        Some(4) if !s.crashed() => s.toggle_gear(),
''')
sub('''/// H11/H12 CPU check: menu weather''','''/// Every Apple path into the flight at the three ways a recording can end.
#[cfg(test)]
#[test]
fn ended_recordings_resume_but_a_crash_refuses_every_control() {
    use sky_sim::{End, Profile};
    let aspect = 667. / 375.;
    let orbit = Vec2::new(0., -0.37);
    let knob = camera::cockpit_uv(orbit, Vec3::new(0., -0.409, -0.521), aspect);
    let ended = |demo: usize, tick: u32, end: End| {
        let mut s = scene_session(demo, false, true);
        s.seek(tick);
        s.paused = true;
        assert!(s.finished() && !s.live && s.cur().end == end);
        s
    };
    // A recording that still plays never stores a lever setting.
    let mut s = scene_session(2, false, true);
    assert!(!set_throttle(&mut s, 0.5) && s.throttle_target.is_none());
    // Crashed: takeover, lever and gear knob all leave it untouched.
    let mut s = ended(6, 1157, End::Water);
    let before = s.cur().channels();
    assert!(!take_over(&mut s));
    assert!(!set_throttle(&mut s, 1.2));
    assert!(!cockpit_tap(&mut s, orbit, knob, aspect));
    assert!(!s.live && s.crashed() && s.events.is_empty() && s.throttle_target.is_none());
    assert_eq!(s.profile(), Profile::Legacy);
    assert_eq!(s.cur().channels(), before);
    // The loop starts a clean recording, which can be taken over again.
    s.paused = false;
    s.update(Duration::from_nanos(8_333_334), PilotInput::default());
    assert!(!s.live && s.cur().tick == 1 && s.throttle_target.is_none());
    assert!(take_over(&mut s) && s.live);
    assert!(set_throttle(&mut s, 2.) && s.throttle_target == Some(1.2));
    // On the runway and at the last recorded frame, both paths resume.
    for (demo, tick, end) in [(2, 3500, End::Landed), (0, 3600, End::Flying)] {
        let mut s = ended(demo, tick, end);
        assert!(cockpit_tap(&mut s, orbit, knob, aspect), "{end:?}");
        assert!(s.live && !s.finished() && s.events.len() == 1, "{end:?}");
        let mut s = ended(demo, tick, end);
        assert!(take_over(&mut s) && !take_over(&mut s), "{end:?}");
        assert!(set_throttle(&mut s, 0.) && !s.finished(), "{end:?}");
    }
    // A drone has no lever.
    assert!(!set_throttle(&mut scene_session(0, true, true), 0.5));
}

/// Stop, wait, roll and stop again on the lever alone, from a recording that
/// has landed. Brakes hold the aircraft at closed throttle.
#[cfg(test)]
#[test]
fn a_landed_recording_parks_and_rolls_on_the_lever() {
    let mut s = scene_session(2, false, true);
    s.seek(3500);
    assert!(take_over(&mut s));
    let run = |s: &mut Session, ticks: u32, brake: bool, done: fn(&Session) -> bool| {
        for _ in 0..ticks {
            s.tick(PilotInput { wheel_brake: brake, air_brake: brake, ..Default::default() });
            assert!(!s.finished(), "{:?}", s.cur().end);
            if done(s) {
                return true;
            }
        }
        false
    };
    for _ in 0..2 {
        assert!(set_throttle(&mut s, 0.));
        assert!(run(&mut s, 120 * 30, true, |s| s.parked()), "never stopped");
        let at = (s.cur().state[0], s.cur().state[2]);
        assert!(!run(&mut s, 120 * 10, false, |s| !s.parked()), "let go by itself");
        assert_eq!((s.cur().state[0], s.cur().state[2]), at);
        assert!(set_throttle(&mut s, 0.6));
        assert!(run(&mut s, 120 * 20, false, |s| s.cur().extra[6] > 12.), "did not roll");
        assert!(!s.parked());
    }
}

/// H11/H12 CPU check: menu weather''')
open(P,'w').write(m)
