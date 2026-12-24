P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/'
s=open(P+'ui.rs').read()
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:90])
    s=s.replace(a,b)
sub('use super::{Action, Hit, Ui};\n','use super::{Action, Hit, Ui};\nuse glam::Vec2;\n')
sub('''/// Throttle panel around its track: value above, caption below.
const LEVER_CHROME: f32 = 57.0;
''','''/// Throttle panel around its track: value above, caption below.
const LEVER_CHROME: f32 = 57.0;
/// The same without the caption, where height is short: track over label.
const LEVER_TIGHT: f32 = 40.0;
/// Panel top to the track.
const LEVER_HEAD: f32 = 29.0;
/// The handle hangs over both ends of the track; so does its touch surface.
/// At idle its lower half would otherwise miss.
const LEVER_SLACK: f32 = 8.0;
/// The shortest track worth keeping before the ring gives way.
const LEVER_MIN: f32 = 80.0;
''')
sub('''    /// Throttle track length.
    throttle: f32,
''','''    /// Throttle track length, and whether its caption made room for it.
    throttle: f32,
    tight: bool,
''')
sub('''    // screen or a 64 pt throttle above the yaw bar needs the space.
''','''    // screen or a usable throttle above the yaw bar needs the space.
''')
sub('''        .min(2. * (floor - column - LEVER_RISE - LEVER_CHROME - 64.))
''','''        .min(2. * (floor - column - LEVER_RISE - LEVER_TIGHT - LEVER_MIN))
''')
sub('''    // Rest 40 pt above the edge like 158. Sink only as far as the throttle
    // needs, never into the button row or the edge.
''','''    // Rest 40 pt above the edge like 158. Sink only as far as the throttle
    // needs, never into the button row or the edge. Drop the throttle's
    // caption when even the lowest rest leaves the track short.
''')
sub('''        let y = (column + travel + LEVER_CHROME + LEVER_RISE)
            .max(zone_top + d * 0.5)
            .clamp(high, low);
        (y, (y - LEVER_RISE - LEVER_CHROME - column).min(travel).max(40.))
''','''        let tight = low - LEVER_RISE - LEVER_CHROME - column + 0.01 < travel;
        let above = LEVER_RISE + if tight { LEVER_TIGHT } else { LEVER_CHROME };
        let y = (column + travel + above)
            .max(zone_top + d * 0.5)
            .clamp(high, low);
        (y, (y - above - column).min(travel).max(40.), tight)
''')
sub('''        let (y, track) = rest(stick);
        let start = third.min(y - LEVER_RISE - LEVER_CHROME - track);
''','''        let (y, track, _) = rest(stick);
        let start = third.min(y - LEVER_RISE - LEVER_CHROME - track);
''')
sub('    let (rest_y, throttle) = rest(stick);\n','    let (rest_y, throttle, tight) = rest(stick);\n')
sub('''        stick,
        throttle,
        yaw,
''','''        stick,
        throttle,
        tight,
        yaw,
''')
sub('''pub(super) fn yaw_response(''','''/// Deflection and knob offset for a floating grip at `start`. Away from the
/// edges this is `stick_response`. A grip closer to the outer or bottom edge
/// than the travel gets that direction compressed into the room there is, so
/// full deflection stays reachable and the knob stays on the glass. The
/// other directions keep the fine travel, and the grip itself is neutral.
pub(super) fn stick_input(start: Vec2, p: Vec2, d: f32, zone: [f32; 4], size: Vec2) -> (Vec2, Vec2) {
    let range = (d * 0.355).max(1.0);
    let left = zone[0] + zone[2] * 0.5 < size.x * 0.5;
    // Side margins are at least 18 pt outside the surface.
    let side = 14.0 + if left { start.x - zone[0] } else { zone[0] + zone[2] - start.x };
    let down = size.y - 2.0 - start.y;
    let delta = p - start;
    let fit = |room: f32| room.max(8.0).min(range);
    let reach = Vec2::new(
        if (delta.x < 0.0) == left { fit(side) } else { range },
        if delta.y > 0.0 { fit(down) } else { range },
    );
    let out = if reach == Vec2::splat(range) {
        Vec2::from(stick_response(delta.x, delta.y, d))
    } else {
        let (r, unit) = (delta.length(), delta / reach);
        let m = unit.length().max(1e-6);
        // Travel along this direction; the dead zone stays physical.
        let full = r / m;
        let dead = (full * 0.082).max(3.0);
        if r <= dead {
            Vec2::ZERO
        } else {
            let u = ((r - dead) / (full - dead).max(1.0)).min(1.0);
            unit * (u * (0.72 + 0.28 * u * u) / m)
        }
    };
    (out, out * reach * (0.31 / 0.355))
}

pub(super) fn yaw_response(''')
sub('''/// Lever position in 0–1.2 with a detent at dry thrust.
''','''/// Lever position in 0–1.2 with detents at dry thrust and at idle. Idle takes
/// the last 6 pt of the track whatever its length: `sky-sim` holds a stopped
/// aircraft only up to 2 %, about 1 pt on a short track, and a finger rolls
/// further than that as it lifts.
''')
sub('''    if (value - 1.0).abs() < 0.058f32.min(6.0 / height.max(1.0)) {
        1.0
''','''    if value < 0.1f32.min(7.2 / height.max(1.0)) {
        0.0
    } else if (value - 1.0).abs() < 0.058f32.min(6.0 / height.max(1.0)) {
        1.0
''')
sub('''// ---- vector glyphs (stand-ins''','''/// `power_response` for a touch on the lever's surface, slack included.
pub(super) fn lever_response(y: f32, height: f32) -> f32 {
    power_response(y - LEVER_SLACK, height - 2.0 * LEVER_SLACK)
}

// ---- vector glyphs (stand-ins''')
# monitor returns the open panel
sub('fn monitor(c: &mut Canvas, s: &Ui, lay: &Layout) {','/// Returns the panel while it is open.\nfn monitor(c: &mut Canvas, s: &Ui, lay: &Layout) -> Option<R> {')
sub('''            c.text(t, Wt::Mono, 10.0, r.x + 8.0, ly, Al::L, *col);
        }
    }
}
''','''            c.text(t, Wt::Mono, 10.0, r.x + 8.0, ly, Al::L, *col);
        }
    }
    s.debug.then_some(r)
}

/// 「重新开始」: centred, or on the left and higher beside a fold. Clear of
/// the throttle there, and below the debug panel wherever they would meet.
fn reset_frame(s: &Ui, lay: &Layout, w: f32, h: f32, rw: f32, panel: Option<R>) -> R {
    let mut x = w * 0.5 - rw * 0.5;
    let mut y = h * 0.5 - TOOL * 0.5;
    if lay.vertical.is_some() || lay.horizontal.is_some() {
        y = lay.top + TOOL + 52.0;
    }
    if lay.vertical.is_some() {
        x = lay.leading + 6.0;
        if !s.drone && !s.left {
            x = x.max(hand_frames(lay, w, h, false).power.right() + 10.0);
        }
    }
    if let Some(p) = panel {
        let across = x < p.right() + 6.0 && p.x < x + rw + 6.0;
        if across && y < p.bottom() + 6.0 && p.y < y + TOOL + 6.0 {
            y = p.bottom() + 6.0;
        }
    }
    R::new(x, y, rw, TOOL)
}
''')
sub('''    let ph = lay.throttle + LEVER_CHROME;
''','''    let ph = lay.throttle + if lay.tight { LEVER_TIGHT } else { LEVER_CHROME };
''')
sub('fn power(c: &mut Canvas, s: &Ui, r: R, th: f32) {','fn power(c: &mut Canvas, s: &Ui, r: R, lay: &Layout) {\n    let th = lay.throttle;')
sub('power(c, s, f.power, lay.throttle);','power(c, s, f.power, lay);')
sub('R::new(r.cx() - 29.0, r.y + 7.0 + 18.0 + 4.0, 58.0, th);','R::new(r.cx() - 29.0, r.y + LEVER_HEAD, 58.0, th);')
sub('''    c.text(
        if hot { "加力" } else { "THR" },
        Wt::Bold,
        10.0,
        r.cx(),
        bb + 8.0 + 6.5,
        Al::C,
        MARK,
    );
    c.zone(bar, Action::Lever);
''','''    if !lay.tight {
        c.text(
            if hot { "加力" } else { "THR" },
            Wt::Bold,
            10.0,
            r.cx(),
            bb + 8.0 + 6.5,
            Al::C,
            MARK,
        );
    }
    let grab = R::new(bar.x, bar.y - LEVER_SLACK, bar.w, th + 2.0 * LEVER_SLACK);
    c.zone(grab, Action::Lever);
''')
sub('        monitor(c, s, &lay);\n','        let panel = monitor(c, s, &lay);\n')
i=s.index('            let mut x=if lay.vertical.is_some() {lay.leading+6.} else {w*0.5-rw*0.5};')
j=s.index('            instrument(c, r, 22.0);\n            glyph(c, Glyph::Replay',i)
s=s[:i]+'            let r = reset_frame(s, &lay, w, h, rw, panel);\n'+s[j:]

# ---- tests
sub('''        (false, false, true, false, false),
        (true, false, false, true, false),
''','''        (false, false, true, false, false),
        (false, true, true, true, true),
        (false, false, true, true, true),
        (true, false, false, true, false),
''')
sub('for (w, h) in [(667, 375), (678, 466), (720, 420), (812, 375), (1280, 800)] {\n        for state','for (w, h) in [(667, 375), (678, 466), (720, 375), (720, 420), (812, 375), (1280, 800)] {\n        for state')
sub('''    assert_eq!(power_response(100.0, 100.0), 0.0);
''','''    assert_eq!(power_response(100.0, 100.0), 0.0);
    // Idle takes the last 6 pt of any track, then the lever is continuous.
    for track in [85.0f32, 105.0, 138.0, 166.0] {
        assert_eq!(power_response(track - 5.5, track), 0.0);
        let first = power_response(track - 6.5, track);
        assert!((first - 6.5 / track * 1.2).abs() < 1e-5 && first > 0.02);
        // The surface overhangs the track; both ends are flat there.
        let full = track + 2.0 * LEVER_SLACK;
        assert_eq!(lever_response(0.0, full), 1.2);
        assert_eq!(lever_response(LEVER_SLACK + track / 6.0, full), 1.0);
        assert_eq!(lever_response(full, full), 0.0);
    }
''')
sub('''        (678., 466., None),
        (720., 420., None),
        (812., 375., None),
        (951.''','''        (678., 466., None),
        (720., 375., None),
        (720., 420., None),
        (812., 375., None),
        (951.''')
sub('assert!(lay.throttle >= 64., "{at}: throttle {}", lay.throttle);','assert!(lay.throttle >= LEVER_MIN, "{at}: throttle {}", lay.throttle);\n            if !large && lay.horizontal.is_none() {\n                // Standard size loses nothing against the 158 track.\n                assert!((lay.throttle - (lay.pads * 0.93).max(94.)).abs() < 0.01 && !lay.tight, "{at}");\n            }')
i=s.index('fn both_thumbs_reach_their_controls() {'); j=s.index('/// Version and build are complete at every size',i)
b=s[i:j]
def bs(a,c):
    global b
    assert b.count(a)==1,(b.count(a),a)
    b=b.replace(a,c)
bs('''        for left in [false, true] {
            let s = Ui { mode: 2, left, debug''','''        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui { mode: 2, left, large, debug''')
bs('''            let bar = f.power.y + 29.;
            for (u, want) in [(0.001, 1.2), (1. / 6., 1.), (0.999, 0.)] {
                let y = bar + u * lay.throttle;
''','''            let bar = f.power.y + LEVER_HEAD;
            let end = bar + lay.throttle;
            let dry = bar + lay.throttle / 6.;
            // Both halves of the handle at either end, and a finger that
            // lifts 5 pt short of idle still closes the throttle.
            for (y, want) in [(bar - 7., 1.2), (bar + 0.1, 1.2), (dry, 1.), (end - 5., 0.), (end, 0.), (end + 7., 0.)] {
''')
bs('"{w}x{h} left {left} at {u}"','"{w}x{h} left {left} large {large} at {y}"')
bs('assert!((power_response(y - t.y, t.h) - want).abs() < 0.01);','assert!((lever_response(y - t.y, t.h) - want).abs() < 0.01);')
bs('"{w}x{h} left {left}: {a:?} over {b:?}"','"{w}x{h} left {left} large {large}: {a:?} over {b:?}"')
s=s[:i]+b+s[j:]
sub('''/// Version and build are complete at every size, clear''','''/// A grip next to the edge still reaches full deflection on the glass; the
/// resting grip and inward travel keep the plain 1.3 response.
#[cfg(test)]
#[test]
fn edge_grips_keep_full_travel() {
    for (w, h, regions) in duo_regions() {
        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui { mode: 2, left, large, regions: regions.clone(), ..Ui::default() };
            let lay = layout(&s, w, h);
            let at = format!("{w}x{h} left {left} large {large}");
            let z = stick_zone(&lay, w, h, left);
            let (zone, size, d) = ([z.x, z.y, z.w, z.h], Vec2::new(w, h), lay.stick);
            let input = |a: Vec2, p: Vec2| stick_input(a, p, d, zone, size);
            let range = d * 0.355;
            let rest = Vec2::new(lay.rest[usize::from(!left)], lay.rest_y);
            for i in 0..16 {
                let (sn, cs) = (i as f32 * std::f32::consts::PI / 8.).sin_cos();
                for r in [2., range * 0.4, range, range * 2.] {
                    let v = Vec2::new(cs, sn) * r;
                    assert_eq!(input(rest, rest + v).0, Vec2::from(stick_response(v.x, v.y, d)), "{at}");
                }
            }
            // Outer bottom corner of the surface, the worst grip there is.
            let out = if left { -1. } else { 1. };
            let grip = Vec2::new(if left { z.x + 1. } else { z.right() - 1. }, z.bottom() - 1.);
            let edge = Vec2::new(if left { 1. } else { w - 1. }, h - 1.);
            assert_eq!(input(grip, grip), (Vec2::ZERO, Vec2::ZERO));
            assert_eq!(input(grip, grip + Vec2::new(out * 2., 2.)).0, Vec2::ZERO);
            let (side, tip) = input(grip, Vec2::new(edge.x, grip.y));
            assert!((side.x - out).abs() < 1e-3 && side.y == 0., "{at}: {side}");
            assert!((0. ..=w).contains(&(grip.x + tip.x)), "{at}: knob off the glass");
            let (down, tip) = input(grip, Vec2::new(grip.x, edge.y));
            assert!((down.y - 1.).abs() < 1e-3 && down.x == 0., "{at}: {down}");
            assert!(grip.y + tip.y <= h, "{at}: knob off the glass");
            assert!((input(grip, edge).0.length() - 1.).abs() < 1e-3, "{at}");
            // Inward and up from the same grip is the ordinary stick.
            let v = Vec2::new(-out * 20., -14.);
            assert_eq!(input(grip, grip + v).0, Vec2::from(stick_response(v.x, v.y, d)));
            // Never past full, never backwards while the finger moves out.
            let mut last = 0.;
            for i in 0..=40 {
                let v = input(grip, grip + Vec2::new(out * i as f32, 0.)).0.x * out;
                assert!(v >= last && v <= 1.0001, "{at} at {i}: {v} after {last}");
                last = v;
            }
        }
    }
}

/// The restart button clears the debug panel and every flight control, also
/// in the windows around 720×375 where the panel moves beside the throttle.
#[cfg(test)]
#[test]
fn restart_clears_the_debug_panel() {
    let mut sizes = duo_regions();
    for w in (700..=780).step_by(5) {
        sizes.extend((355..=395).step_by(5).map(|h| (w as f32, h as f32, None)));
    }
    for (w, h, regions) in sizes {
        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui { mode: 2, left, large, debug: true, finished: true, regions: regions.clone(), ..Ui::default() };
            let lay = layout(&s, w, h);
            let at = format!("{w}x{h} left {left} large {large}");
            for (pw, lines) in [(MONITOR, 5), (153., 4)] {
                let (_, panel) = monitor_frame(&s, &lay, w, h, (pw, monitor_height(lines)));
                let r = reset_frame(&s, &lay, w, h, 110., Some(panel));
                assert!(apart(r, panel), "{at}: restart over the panel");
                let f = hand_frames(&lay, w, h, left);
                let d = lay.stick;
                let ring = R::new(lay.rest[usize::from(!left)] - d * 0.5, lay.rest_y - d * 0.5, d, d);
                for q in [ring, f.yaw, f.power, f.brake, f.gear] {
                    assert!(apart(r, q), "{at}: restart over a control");
                }
            }
        }
    }
}

/// Version and build are complete at every size, clear''')
open(P+'ui.rs','w').write(s)

m=open(P+'mod.rs').read()
def ms(a,b):
    global m
    assert m.count(a)==1,(m.count(a),a)
    m=m.replace(a,b)
ms('''                let (x, y) = ui::stick_response(p.x - start.x, p.y - start.y, d);
                self.ui.stick = Some([start.x, start.y, x * d * 0.31, y * d * 0.31]);
                // A tap inside the dead zone stays a tap (cockpit screens).
                if (x, y) != (0., 0.) {
''','''                let (out, tip) = ui::stick_input(start, p, d, t.rect, self.size);
                self.ui.stick = Some([start.x, start.y, tip.x, tip.y]);
                // A tap inside the dead zone stays a tap (cockpit screens).
                if out != Vec2::ZERO {
''')
ms('let v = ui::power_response(p.y - ry, rh);','let v = ui::lever_response(p.y - ry, rh);')
ms('''                    let (x, y) =
                        ui::stick_response(t.p.x - t.start.x, t.p.y - t.start.y, f32::from(d));
                    i.axes[0] = y.into();
                    i.axes[1] = x.into()
''','''                    let (out, _) = ui::stick_input(t.start, t.p, f32::from(d), t.rect, self.size);
                    i.axes[0] = out.y.into();
                    i.axes[1] = out.x.into()
''')
ms('''#[cfg(any(target_os = "ios", test))]
fn enters_detent(previous: Option<f32>, next: f32) -> bool {
    previous.is_some_and(|p| p != 1.0 && next == 1.0)
}
''','''/// Dry thrust and closed throttle click; the latter lets a stopped aircraft
/// be parked without looking at the lever.
#[cfg(any(target_os = "ios", test))]
fn enters_detent(previous: Option<f32>, next: f32) -> bool {
    previous.is_some_and(|p| p != next && (next == 1.0 || next == 0.0))
}
''')
ms('''    assert!(enters_detent(Some(1.2), detent));
''','''    assert!(enters_detent(Some(1.2), detent));
    let idle = ui::power_response(116., 120.);
    assert_eq!(idle, 0.);
    assert!(enters_detent(Some(0.1), idle));
    assert!(!enters_detent(Some(idle), idle) && !enters_detent(None, idle));
    assert!(!enters_detent(Some(idle), 0.1));
''')
open(P+'mod.rs','w').write(m)
