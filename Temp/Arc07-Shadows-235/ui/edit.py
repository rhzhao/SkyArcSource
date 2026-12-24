P='/Volumes/SkyArcStorage/Diagnostics/TreeShadows/Arc07-235/work/graphics/src/apple/'
s=open(P+'ui.rs').read()
def sub(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:80])
    s=s.replace(a,b)
def cut(a,b,new):
    """Replace from marker a up to (not including) marker b."""
    global s
    assert s.count(a)==1,(s.count(a),a)
    i=s.index(a); j=s.index(b,i)
    s=s[:i]+new+s[j:]

sub('''const ORANGE: Rgba = [1.0, 0.62, 0.04, 1.0];
''','')
sub('''/// Same logical obstructions as TouchLayout in the 158 client.
struct Layout {''','''/// Left and right flight controls: white on one translucent dark, no hue.
/// State shows as brightness, so it survives bright sky and water.
const CONTROL: Rgba = with_alpha(DARK, 0.58);
const RIM: Rgba = [1.0, 1.0, 1.0, 0.49];
const RIM_ON: Rgba = [1.0, 1.0, 1.0, 0.90];
const MARK: Rgba = [1.0, 1.0, 1.0, 0.92];
const TRACK: Rgba = [1.0, 1.0, 1.0, 0.24];
/// Pressed or lit fill; still translucent.
const LIT: Rgba = [1.0, 1.0, 1.0, 0.72];

const fn with_alpha(c: Rgba, a: f32) -> Rgba {
    [c[0], c[1], c[2], a]
}

fn control(c: &Canvas, r: R, rad: f32, held: bool) {
    let rim = if held { (RIM_ON, 1.6) } else { (RIM, 1.0) };
    c.round(r, rad, Some(CONTROL), Some(rim));
}

/// Stick ring and travel against the 158 pad size.
const STICK_SCALE: f32 = 1.3;
/// Throttle panel around its track: value above, caption below.
const LEVER_CHROME: f32 = 57.0;
/// Between the throttle panel, the yaw bar and the button row.
const GAP: f32 = 8.0;
/// Yaw centre to the bottom edge: half the bar, a gap and the button row.
const YAW_DROP: f32 = TOOL * 1.5 + GAP;
/// Resting centre to the bottom of the throttle track's panel.
const LEVER_RISE: f32 = TOOL * 0.5 + GAP;

/// Same logical obstructions as TouchLayout in the 158 client.
struct Layout {''')
sub('''    gear_beside: bool,
    stack_power: bool,
    pads: f32,
    throttle: f32,
''','''    /// 158 pad size: drone sticks, and the knob of the flight stick.
    pads: f32,
    /// Flight stick ring; the finger's travel scales with it.
    stick: f32,
    /// Throttle track length.
    throttle: f32,
    /// Width of the yaw bar.
    yaw: f32,
    /// Resting centres left and right, mirrored about the screen centre
    /// wherever both sides have room, and their common height.
    rest: [f32; 2],
    rest_y: f32,
''')
cut('    // Rudder lives under the throttle. Reserve its row','    Layout {\n        leading,','''    let desired = (if large { 178.0f32 } else { 148.0 })
        .min(w * if large { 0.215 } else { 0.164 })
        .min((usable_h * if large { 0.39 } else { 0.329 }).max(100.0));
    let pads = (half - 2.0).min(desired).min(room).max(82.0);
    let floor = h - bottom;
    let zone_top = (top + 56.).max(third).max(horizontal.map_or(0., |(_, end)| end + 7.));
    // The throttle column starts under the toolbar. Beside a vertical fold
    // the telemetry strip sits on the left, so start under that instead.
    let column = if vertical.is_some() { top_of_pads.max(top + 93.) } else { top_of_pads };
    // 30 % more ring and travel, unless the stick surface, the half of the
    // screen or a 64 pt throttle above the yaw bar needs the space.
    let mut stick = (pads * STICK_SCALE)
        .min(half - 2.)
        .min(floor - zone_top)
        .min(2. * (floor - column - LEVER_RISE - LEVER_CHROME - 64.))
        .max(82.);
    let travel = (pads * 0.93).max(94.0);
    // Rest 40 pt above the edge like 158. Sink only as far as the throttle
    // needs, never into the button row or the edge.
    let rest = |d: f32| {
        let low = floor - (d * 0.5).max(YAW_DROP);
        let high = low.min(floor - 40. - d * 0.5);
        let y = (column + travel + LEVER_CHROME + LEVER_RISE)
            .max(zone_top + d * 0.5)
            .clamp(high, low);
        (y, (y - LEVER_RISE - LEVER_CHROME - column).min(travel).max(40.))
    };
    if let Some(z)=s.regions.as_ref() {
        let (y, track) = rest(stick);
        let start = third.min(y - LEVER_RISE - LEVER_CHROME - track);
        for &[x,y,dx,dy] in &z.occlusions {
            if y+dy+7.<=start || y>=h || x+dx<=0. || x>=w {continue;}
            if x<w*0.21 {pad_left=pad_left.max(x+dx+6.);}
            if x+dx>w*0.79 {pad_right=pad_right.max(w-x+6.);}
        }
    }
    // Both thumbs rest at the same distance from the screen centre. A lone
    // camera inset moves both; a fold may leave no room for that.
    let left_end = vertical.map_or(w * 0.5, |(x, _)| (w * 0.5).min(x - 6.));
    let right_start = vertical.map_or(w * 0.5, |(_, x)| (w * 0.5).max(x + 6.));
    let lane = (left_end - pad_left).min(w - pad_right - right_start);
    stick = stick.min(lane).max(82.);
    let yaw = stick.max(130f32.min(lane));
    let margin = pad_left.max(pad_right);
    let rest_x = [
        margin.min(left_end - yaw).max(pad_left) + yaw * 0.5,
        w - margin.min(w - right_start - yaw).max(pad_right) - yaw * 0.5,
    ];
    let (rest_y, throttle) = rest(stick);
''')
sub('''        gear_beside,
        stack_power,
        pads,
        throttle,
''','''        pads,
        stick,
        throttle,
        yaw,
        rest: rest_x,
        rest_y,
''')

# stick drawing
cut('/// `FlightScreen.stick`: outer disc','    c.circle(\n        x,\n        y,\n        d * 0.5,','''/// `FlightScreen.stick`: outer disc, dashed ring, four ticks and the knob.
/// `d` is the ring, `grip` the pad size the knob is drawn for.
fn draw_stick(c: &Canvas, x: f32, y: f32, d: f32, grip: f32, tip: (f32, f32), alpha: f32) {
    let a = |col: Rgba| with_a(col, col[3] * alpha);
    let live = tip != (0.0, 0.0);
''')
sub('''        Some((a([1.0, 1.0, 1.0, 0.49]), 1.0)),
    );
    let ring''','''        Some((a(if live { RIM_ON } else { RIM }), 1.0)),
    );
    let ring''')
sub('''    let knob = (d * 0.38).max(44.0) * 0.5;
    let live = tip != (0.0, 0.0);
''','''    let knob = (grip * 0.38).max(44.0) * 0.5;
''')
sub('''        Some(a(with_a(SEA, if live { 0.44 } else { 0.23 }))),
        Some((a(SEA), 1.3)),
    );
    c.circle(kx, ky, 3.5, Some(a(SEA)), None);
''','''        Some(a(with_a(WHITE, if live { 0.44 } else { 0.20 }))),
        Some((a(MARK), 1.3)),
    );
    c.circle(kx, ky, 3.5, Some(a(MARK)), None);
''')

# monitor
cut('fn monitor(c: &mut Canvas','fn pedals(','''/// Where the Bug button (slim windows) and the debug panel go. With the
/// stick on the left the throttle column can reach up under the toolbar;
/// both then move inward, and the panel drops below the telemetry strip.
/// Whether the panel is open does not matter, so the button never jumps.
fn monitor_frame(s: &Ui, lay: &Layout, w: f32, h: f32, size: (f32, f32)) -> (Option<R>, R) {
    let (pw, ph) = size;
    let y = lay.top + TOOL + 5.0;
    let mut right = w - lay.trailing;
    let mut py = y;
    if s.left && !s.drone {
        let lever = hand_frames(lay, w, h, true).power;
        let bottom = y + if lay.slim { ph.max(TOOL) } else { ph };
        if lever.y < bottom + 6.0 && lever.x - GAP < right {
            right = lever.x - GAP;
            if !lay.compact {
                py = lay.top + 93.0;
            }
        }
    }
    let bug = lay.slim.then(|| R::new(right - TOOL, y, TOOL, TOOL));
    if let Some(b) = bug {
        right = b.x - 5.0;
    }
    if let Some((a, b)) = lay.vertical {
        // Never across the fold.
        if right > a && right - pw < b + 6.0 {
            right = a - 6.0;
        }
    }
    (bug, R::new(right - pw, py, pw, ph))
}

const MONITOR: f32 = 133.0;
const MONITOR_LINE: f32 = 14.0;

fn monitor_height(lines: usize) -> f32 {
    12.0 + MONITOR_LINE * lines as f32 + 2.0 * (lines - 1) as f32
}

/// Version and build in one line, or split at the dot where that would
/// leave the safe area or cross the fold. Never truncated.
fn version_lines(s: &Ui, lay: &Layout, w: f32, h: f32, label: &str, width: f32) -> Vec<String> {
    let (_, r) = monitor_frame(s, lay, w, h, (width.max(MONITOR), monitor_height(4)));
    let crossed = lay.vertical.is_some_and(|(_, b)| r.x < b);
    if r.x < lay.leading || crossed {
        label.split(" · ").map(str::to_string).collect()
    } else {
        vec![label.to_string()]
    }
}

fn monitor(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let label = crate::build_label();
    let width = c.measure(label, Wt::Mono, 10.0) + 16.0;
    let mut lines: Vec<_> = version_lines(s, lay, c.w, c.h, label, width)
        .into_iter()
        .map(|t| (t, SEA))
        .collect();
    lines.extend([
        (
            if s.fps > 0 {
                format!("{} FPS", s.fps)
            } else {
                "— FPS".to_string()
            },
            WHITE,
        ),
        (
            format!("画质 {}", QUALITY[(s.quality as usize).min(2)]),
            SECONDARY,
        ),
        (
            format!("RT  {}", if s.rt { "SCENE" } else { "OFF" }),
            if s.rt { SEA } else { SECONDARY },
        ),
    ]);
    let pw = lines
        .iter()
        .map(|(t, _)| c.measure(t, Wt::Mono, 10.0) + 16.0)
        .fold(MONITOR, f32::max);
    let (bug, r) = monitor_frame(s, lay, c.w, c.h, (pw, monitor_height(lines.len())));
    if let Some(b) = bug {
        instrument(c, b, TOOL * 0.5);
        let col = if s.debug { SEA } else { WHITE };
        icon(c, b.x, b.y, Glyph::Bug, col, Action::Debug);
    }
    if s.debug {
        instrument(c, r, 10.0);
        for (i, (t, col)) in lines.iter().enumerate() {
            let ly = r.y + 6.0 + MONITOR_LINE * 0.5 + (MONITOR_LINE + 2.0) * i as f32;
            c.text(t, Wt::Mono, 10.0, r.x + 8.0, ly, Al::L, *col);
        }
    }
}

''')

cut('fn pedals(','fn quad_sticks(','''/// Opposite the stick: yaw bar at the mirrored resting centre, throttle
/// above it, brake and gear along the bottom from the outer safe edge.
struct Hands {
    yaw: R,
    power: R,
    brake: R,
    gear: R,
}

fn hand_frames(lay: &Layout, w: f32, h: f32, mirror: bool) -> Hands {
    let cx = lay.rest[usize::from(mirror)];
    let yaw = R::new(cx - lay.yaw * 0.5, lay.rest_y - TOOL * 0.5, lay.yaw, TOOL);
    let ph = lay.throttle + LEVER_CHROME;
    let power = R::new(cx - 29.0, yaw.y - GAP - ph, 58.0, ph);
    let row = h - lay.bottom - TOOL;
    let (bw, gw) = (64.0, 58.0);
    let (bx, gx) = if mirror {
        let edge = w - lay.pad_right;
        (edge - bw, edge - bw - GAP - gw)
    } else {
        (lay.pad_left, lay.pad_left + bw + GAP)
    };
    Hands {
        yaw,
        power,
        brake: R::new(bx, row, bw, TOOL),
        gear: R::new(gx, row, gw, TOOL),
    }
}

fn pedals(c: &mut Canvas, s: &Ui, r: R) {
    control(c, r, r.h * 0.5, s.rudder);
    glyph(c, Glyph::Left, r.x + 16.0, r.cy(), 11.0, MARK);
    glyph(c, Glyph::Right, r.right() - 16.0, r.cy(), 11.0, MARK);
    let tw = r.w * 0.56;
    c.round(
        R::new(r.cx() - tw * 0.5, r.cy() - 1.5, tw, 3.0),
        1.5,
        Some(TRACK),
        None,
    );
    // Neutral notch, then the deflection from it.
    c.rect(R::new(r.cx() - 0.75, r.cy() - 7.0, 1.5, 14.0), RIM);
    let kx = r.cx() + s.yaw * r.w * 0.28;
    if s.yaw != 0.0 {
        let x = kx.min(r.cx());
        c.rect(R::new(x, r.cy() - 1.5, (kx - r.cx()).abs(), 3.0), LIT);
    }
    let kh = if s.rudder { 14.0 } else { 8.0 };
    c.round(R::new(kx - 10.5, r.cy() - kh * 0.5, 21.0, kh), kh * 0.5, Some(MARK), None);
    c.zone(r, Action::Rudder);
}

fn power(c: &mut Canvas, s: &Ui, r: R, th: f32) {
    let held = s.lever.is_some();
    control(c, r, 18.0, held);
    let value = s.lever.unwrap_or(s.throttle as f32 / 100.0);
    let level = (value / 1.2).clamp(0.0, 1.0);
    // Afterburner without a hue: caption, wider and brighter column.
    let hot = value > 1.001;
    let pct = format!("{}%", (value * 100.0).round() as i32);
    c.text(&pct, Wt::Mono, 14.0, r.cx(), r.y + 7.0 + 9.0, Al::C, MARK);
    let bar = R::new(r.cx() - 29.0, r.y + 7.0 + 18.0 + 4.0, 58.0, th);
    let bb = bar.bottom();
    c.round(R::new(bar.cx() - 2.0, bar.y, 4.0, th), 2.0, Some(TRACK), None);
    if level > 0.0 {
        let half = if hot { 4.0 } else { 2.0 };
        c.round(
            R::new(bar.cx() - half, bb - th * level, half * 2.0, th * level),
            half,
            Some(if hot { MARK } else { LIT }),
            None,
        );
    }
    // Afterburner line at 100 %.
    c.rect(R::new(bar.cx() - 13.5, bb - th * 5.0 / 6.0 - 2.0, 27.0, 2.0), LIT);
    let (gw, gh) = if held { (37.0, 12.0) } else { (31.0, 8.0) };
    c.round(
        R::new(bar.cx() - gw * 0.5, bb - th * level - gh * 0.5, gw, gh),
        gh * 0.5,
        Some(MARK),
        None,
    );
    c.text(
        if hot { "加力" } else { "THR" },
        Wt::Bold,
        10.0,
        r.cx(),
        bb + 8.0 + 6.5,
        Al::C,
        MARK,
    );
    c.zone(bar, Action::Lever);
}

fn brake(c: &mut Canvas, s: &Ui, r: R) {
    control(c, r, r.h * 0.5, s.braking);
    if s.braking {
        c.round(r, r.h * 0.5, Some(LIT), None);
    }
    let col = if s.braking { DARK } else { MARK };
    c.text("BRAKE", Wt::Bold, 11.0, r.cx(), r.cy(), Al::C, col);
    c.hit(r, Action::Brake);
}

fn gear(c: &mut Canvas, s: &Ui, r: R) {
    // Selected down: brighter rim and a light wash. Position in letters.
    control(c, r, 16.0, s.gear);
    if s.gear {
        c.round(r, 16.0, Some(with_a(WHITE, 0.10)), None);
    }
    c.text("GEAR", Wt::Medium, 10.0, r.cx(), r.cy() - 8.0, Al::C, MARK);
    let state = if s.gear_pos > 0.99 {
        "DN"
    } else if s.gear_pos < 0.01 {
        "UP"
    } else {
        "···"
    };
    c.text(state, Wt::Mono, 14.0, r.cx(), r.cy() + 8.0, Al::C, MARK);
    c.hit(r, Action::Gear);
}

fn hand_controls(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let f = hand_frames(lay, c.w, c.h, s.left);
    pedals(c, s, f.yaw);
    power(c, s, f.power, lay.throttle);
    brake(c, s, f.brake);
    gear(c, s, f.gear);
}

''')
sub('draw_stick(c, r.cx(), r.cy(), d, tip, 1.0);','draw_stick(c, r.cx(), r.cy(), d, d, tip, 1.0);')
cut('    let zone = stick_zone(lay, c.w, c.h, s.left);','fn loading(','''    let zone = stick_zone(lay, c.w, c.h, s.left);
    let d = lay.stick;
    c.zone(zone, Action::Stick(d.round() as u16));
    let (x, y, tip, alpha) = match s.stick {
        Some([ax, ay, tx, ty]) => (ax, ay, (tx, ty), 1.0),
        None => (lay.rest[usize::from(!s.left)], lay.rest_y, (0.0, 0.0), 0.78),
    };
    draw_stick(c, x, y, d, lay.pads, tip, alpha);
}

''')
sub('''            let x=if lay.vertical.is_some() {lay.leading+6.} else {w*0.5-rw*0.5};
''','''            let mut x=if lay.vertical.is_some() {lay.leading+6.} else {w*0.5-rw*0.5};
            if lay.vertical.is_some() && !s.drone && !s.left {
                // Beside the throttle, not on it.
                x=x.max(hand_frames(&lay, w, h, false).power.right()+10.);
            }
''')

# adjusted tests
sub('''    assert_eq!((l.top, l.bottom, l.stack_power),(9.,43.,false));
''','''    assert_eq!((l.top, l.bottom),(9.,43.));
''')
sub('''    assert!(lay.gear_beside && !lay.stack_power);
''','')
sub('big.stack_power && !big.gear_beside && !big.compact','!big.compact')

s=s.rstrip('\n')+'''

#[cfg(test)]
fn apart(a: R, b: R) -> bool {
    a.right() <= b.x + 0.01 || b.right() <= a.x + 0.01 || a.bottom() <= b.y + 0.01 || b.bottom() <= a.y + 0.01
}

#[cfg(test)]
fn duo_regions() -> Vec<(f32, f32, Option<super::FlightRegions>)> {
    let zone = |left: f32, right: f32, occlusions: Vec<[f32; 4]>, divider| {
        Some(super::FlightRegions { left, right, bottom: 34., occlusions, divider, ..Default::default() })
    };
    let fold = |x: f32| Some([x, 0., 8., 466.]);
    let camera = vec![[0., 0., 85., 48.]];
    vec![
        (667., 375., None),
        (678., 466., None),
        (720., 420., None),
        (812., 375., None),
        (951., 669., None),
        (1280., 800., None),
        // Cover: camera inset on either side.
        (678., 466., zone(0., 84., vec![], None)),
        (678., 466., zone(0., 84., vec![[0., 0., 84., 82.]], None)),
        (678., 466., zone(84., 0., vec![[594., 384., 84., 82.]], None)),
        // Inner: flat, book fold and tabletop, one with a low obstruction.
        (678., 466., zone(84., 0., camera.clone(), fold(335.))),
        (678., 466., zone(84., 0., camera.clone(), fold(300.))),
        (678., 466., zone(84., 0., camera, fold(375.))),
        (951., 669., zone(0., 0., vec![], Some([0., 330., 951., 9.]))),
        (951., 669., zone(0., 0., vec![[900., 530., 51., 110.]], Some([0., 330., 951., 9.]))),
    ]
}

/// Ring and travel are 1.3 times the 158 pad at every ordinary size; yaw
/// rests at the stick's mirror image with the throttle above it.
#[cfg(test)]
#[test]
fn stick_scale_and_mirrored_yaw() {
    for (w, h, regions) in duo_regions() {
        for (left, large) in [(false, false), (false, true), (true, false), (true, true)] {
            let s = Ui { mode: 2, left, large, regions: regions.clone(), ..Ui::default() };
            let lay = layout(&s, w, h);
            let at = format!("{w}x{h} left {left} large {large} {:?}", regions.as_ref().map(|r| r.divider));
            assert!((lay.stick - lay.pads * 1.3).abs() < 0.01, "{at}: {} vs {}", lay.stick, lay.pads);
            let off_centre = regions.as_ref().and_then(|r| r.divider).is_some_and(|d| d[0] == 300. || d[0] == 375.);
            if !off_centre {
                assert!((lay.rest[0] + lay.rest[1] - w).abs() < 0.01, "{at}: {:?}", lay.rest);
            }
            let f = hand_frames(&lay, w, h, left);
            let stick = lay.rest[usize::from(!left)];
            assert!((f.yaw.cx() - lay.rest[usize::from(left)]).abs() < 0.01);
            assert_eq!(f.yaw.cy(), lay.rest_y);
            assert!(f.yaw.w > f.yaw.h * 2.);
            assert!((f.power.cx() - f.yaw.cx()).abs() < 0.01);
            assert!(f.power.bottom() <= f.yaw.y - GAP + 0.01);
            assert!(lay.throttle >= 64., "{at}: throttle {}", lay.throttle);
            // Buttons start at the outer safe edge.
            if left {
                assert!((f.brake.right() - (w - lay.pad_right)).abs() < 0.01);
            } else {
                assert_eq!(f.brake.x, lay.pad_left);
            }
            assert!((f.brake.bottom() - (h - lay.bottom)).abs() < 0.01);
            // Everything stays inside the safe area, off the fold, apart.
            let d = lay.stick;
            let ring = R::new(stick - d * 0.5, lay.rest_y - d * 0.5, d, d);
            let all = [ring, f.yaw, f.power, f.brake, f.gear];
            for (i, r) in all.iter().enumerate() {
                assert!(r.x >= lay.pad_left - 0.01 && r.right() <= w - lay.pad_right + 0.01, "{at}: {i}");
                assert!(r.y >= lay.top + TOOL && r.bottom() <= h - lay.bottom + 0.01, "{at}: {i}");
                if let Some([x, y, dx, dy]) = regions.as_ref().and_then(|r| r.divider) {
                    assert!(apart(*r, R::new(x, y, dx, dy)), "{at}: {i} on the fold");
                }
                for (j, q) in all[..i].iter().enumerate() {
                    assert!(apart(*r, *q), "{at}: {i} over {j}");
                }
            }
            // The resting ring lies inside its own touch surface.
            let zone = stick_zone(&lay, w, h, left);
            assert!(ring.x >= zone.x - 0.01 && ring.right() <= zone.right() + 0.01, "{at}");
            assert!(ring.y >= zone.y - 0.01 && ring.bottom() <= zone.bottom() + 0.01, "{at}");
        }
    }
    // Same finger movement, 1/1.3 of the relative travel.
    for pads in [109.4f32, 148., 178.] {
        for (x, y) in [(20., 0.), (0., -31.), (18., 22.), (60., 5.)] {
            let old = stick_response(x, y, pads);
            let new = stick_response(x * 1.3, y * 1.3, pads * 1.3);
            assert!((old.0 - new.0).abs() < 1e-4 && (old.1 - new.1).abs() < 1e-4);
        }
        assert!(stick_response(20., 0., pads * 1.3).0 < stick_response(20., 0., pads).0);
    }
}

/// Windows below the ordinary sizes give up ring before they overlap.
#[cfg(test)]
#[test]
fn small_windows_converge() {
    for (w, h) in [(568., 320.), (500., 375.), (375., 812.), (480., 300.)] {
        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui { mode: 2, left, large, ..Ui::default() };
            let lay = layout(&s, w, h);
            assert!(lay.stick >= 82. && lay.stick <= lay.pads * 1.3 + 0.01);
            let f = hand_frames(&lay, w, h, left);
            let stick = lay.rest[usize::from(!left)];
            let d = lay.stick;
            let ring = R::new(stick - d * 0.5, lay.rest_y - d * 0.5, d, d);
            let all = [ring, f.yaw, f.power, f.brake, f.gear];
            for (i, r) in all.iter().enumerate() {
                assert!(r.x >= -0.01 && r.right() <= w + 0.01, "{w}x{h} {i}");
                assert!(r.y >= lay.top + TOOL && r.bottom() <= h - lay.bottom + 0.01, "{w}x{h} {i}");
                for q in &all[..i] {
                    assert!(apart(*r, *q), "{w}x{h} left {left} large {large}: {i}");
                }
            }
        }
    }
}

/// Real hit regions: each thumb reaches its own control at the same time.
#[cfg(test)]
#[test]
fn both_thumbs_reach_their_controls() {
    for (w, h, regions) in duo_regions() {
        for left in [false, true] {
            let s = Ui { mode: 2, left, debug: true, finished: true, regions: regions.clone(), ..Ui::default() };
            let lay = layout(&s, w, h);
            let (_, hits) = paint(&s, w as usize, h as usize, 1.);
            // Same lookup as Client::pointer: the last region drawn wins.
            let touch = |x: f32, y: f32| {
                hits.iter()
                    .rev()
                    .find(|r| x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h)
                    .expect("a control")
            };
            let (stick, hand) = (lay.rest[usize::from(!left)], lay.rest[usize::from(left)]);
            assert_eq!(touch(stick, lay.rest_y).action, Action::Stick(lay.stick.round() as u16));
            let f = hand_frames(&lay, w, h, left);
            // Full yaw both ways without leaving the bar, neutral between.
            for (side, want) in [(-1f32, -1f32), (0., 0.), (1., 1.)] {
                let x = hand + side * f.yaw.w * 0.36;
                let t = touch(x, lay.rest_y);
                assert_eq!(t.action, Action::Rudder);
                assert!((yaw_response(x - t.x, t.w) - want).abs() < 1e-4);
            }
            // The whole throttle track, idle to afterburner.
            let bar = f.power.y + 29.;
            for (u, want) in [(0.001, 1.2), (1. / 6., 1.), (0.999, 0.)] {
                let y = bar + u * lay.throttle;
                let t = touch(hand, y);
                assert_eq!(t.action, Action::Lever, "{w}x{h} left {left} at {u}");
                assert!((power_response(y - t.y, t.h) - want).abs() < 0.01);
            }
            assert_eq!(touch(f.brake.cx(), f.brake.cy()).action, Action::Brake);
            assert_eq!(touch(f.gear.cx(), f.gear.cy()).action, Action::Gear);
            // No button covers another control, the restart button included.
            let buttons: Vec<_> = hits
                .iter()
                .filter(|q| !matches!(q.action, Action::Stick(_)))
                .map(|q| (q.action, R::new(q.x, q.y, q.w, q.h)))
                .collect();
            for (i, (a, r)) in buttons.iter().enumerate() {
                for (b, q) in &buttons[..i] {
                    assert!(apart(*r, *q), "{w}x{h} left {left}: {a:?} over {b:?}");
                }
            }
        }
    }
}

/// Version and build are complete at every size, clear of the throttle, the
/// fold and the screen edge; the Bug button stays put when toggled.
#[cfg(test)]
#[test]
fn debug_panel_shows_the_build() {
    let label = crate::build_label();
    assert!(!label.is_empty());
    let mut sizes = duo_regions();
    sizes.extend([(568., 320., None), (500., 375., None), (375., 812., None)]);
    for (w, h, regions) in sizes {
        for (drone, left, large) in [(false, false, false), (false, true, false), (false, true, true), (true, false, false)] {
            let s = Ui { mode: 2, drone, left, large, debug: true, regions: regions.clone(), ..Ui::default() };
            let lay = layout(&s, w, h);
            // 10 pt mono is about 6 pt a character.
            for text in [label, "A1 0.10.40 · Build 236"] {
                let wide = |t: &str| t.chars().count() as f32 * 6.2 + 16.;
                let lines = version_lines(&s, &lay, w, h, text, wide(text));
                assert_eq!(lines.join(" · "), text);
                let pw = lines.iter().map(|t| wide(t)).fold(MONITOR, f32::max);
                let (bug, r) = monitor_frame(&s, &lay, w, h, (pw, monitor_height(lines.len() + 3)));
                assert_eq!(bug.is_some(), lay.slim);
                let at = format!("{w}x{h} drone {drone} left {left} large {large}");
                assert!(r.x >= 0. && r.right() <= w && r.y >= lay.top + TOOL && r.bottom() <= h, "{at}");
                if let Some((a, b)) = lay.vertical {
                    assert!(r.right() <= a || r.x >= b, "{at}: on the fold");
                }
                if !drone {
                    let lever = hand_frames(&lay, w, h, left).power;
                    assert!(apart(r, lever), "{at}: panel on the throttle");
                    assert!(bug.is_none_or(|b| apart(b, lever)), "{at}: button on the throttle");
                }
            }
            let bug = |debug| {
                let (_, hits) = paint(&Ui { debug, ..s.clone() }, w as usize, h as usize, 1.);
                hits.iter().find(|q| q.action == Action::Debug).map(|q| (q.x, q.y))
            };
            assert_eq!(bug(true), bug(false));
            assert!(bug(true).is_some());
        }
    }
}

/// Flight controls are grey-scale whatever their state.
#[cfg(test)]
#[test]
fn flight_controls_have_one_hue() {
    for active in [false, true] {
        for left in [false, true] {
            let (w, h) = (812usize, 375usize);
            let s = Ui {
                mode: 2,
                left,
                throttle: 120,
                gear: active,
                gear_pos: 1.,
                braking: active,
                rudder: active,
                yaw: if active { 0.7 } else { 0. },
                lever: active.then_some(1.2),
                ..Ui::default()
            };
            let lay = layout(&s, w as f32, h as f32);
            let f = hand_frames(&lay, w as f32, h as f32, left);
            let d = lay.stick;
            let ring = R::new(lay.rest[usize::from(!left)] - d * 0.5, lay.rest_y - d * 0.5, d, d);
            let (px, _) = paint(&s, w, h, 1.);
            for r in [ring, f.yaw, f.power, f.brake, f.gear] {
                for y in r.y.ceil() as usize..r.bottom() as usize {
                    for x in r.x.ceil() as usize..r.right() as usize {
                        let p = &px[4 * (y * w + x)..][..4];
                        // Premultiplied BGRA: the navy base is the only tint.
                        assert!(p[0] as i32 - p[2] as i32 <= 26 && p[2] <= p[0].saturating_add(3), "{p:?} at {x},{y}");
                    }
                }
                let centre = &px[4 * (r.cy() as usize * w + r.x as usize + 6)..][..4];
                assert!(centre[3] < 255, "opaque control: {centre:?}");
            }
        }
    }
}
'''
open(P+'ui.rs','w').write(s)

m=open(P+'mod.rs').read()
def ms(a,b):
    global m
    assert m.count(a)==1,(m.count(a),a)
    m=m.replace(a,b)
ms('''    yaw: f32,
    braking: bool,
''','''    yaw: f32,
    /// A finger is on the yaw bar, also inside its dead zone.
    rudder: bool,
    braking: bool,
''')
ms('''                self.ui.yaw = ui::yaw_response(p.x - rx, rw);
''','''                self.ui.rudder = true;
                self.ui.yaw = ui::yaw_response(p.x - rx, rw);
''')
ms('''        self.ui.yaw = 0.;
        self.ui.braking = false;
''','''        self.ui.yaw = 0.;
        self.ui.rudder = false;
        self.ui.braking = false;
''')
ms('''            || self.ui.yaw != 0.
''','''            || self.ui.rudder
''')
open(P+'mod.rs','w').write(m)
