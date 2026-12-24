// ---------------------------------------------------------------- flight ----
//
// Restored from the Build 158 flight screen. Build 159 kept 158's screen and
// flight behaviour (Architecture/ChangeLog.md). Reference sources are the
// hash-checked archive Diagnostics/0.10.15/solar/legacy/source:
// platform/Apple/FlightLab/SkyArc.swift (FlightScreen) and TouchControls.swift
// (TouchLayout, TouchResponse). Sizes are points, unscaled like SwiftUI.

const SEA: Rgba = [0.39, 0.99, 0.84, 1.0];
const DARK: Rgba = [0.012, 0.057, 0.095, 1.0];
const ORANGE: Rgba = [1.0, 0.62, 0.04, 1.0];
const WHITE: Rgba = [1.0, 1.0, 1.0, 1.0];
const SECONDARY: Rgba = [0.92, 0.92, 0.96, 0.6];
const RULE: Rgba = [1.0, 1.0, 1.0, 0.2];
/// Toolbar control size (FlightScreen.size).
const TOOL: f32 = 46.0;
const HANDLES: [&str; 3] = ["ARCADE+", "SIM", "WEB"];

fn instrument(c: &Canvas, r: R, rad: f32) {
    c.round(
        r,
        rad,
        Some(with_a(DARK, 0.78)),
        Some(([1.0, 1.0, 1.0, 0.21], 0.8)),
    );
}

/// `TouchLayout` without SwiftUI occlusion or fold regions.
struct Layout {
    leading: f32,
    trailing: f32,
    top: f32,
    bottom: f32,
    compact: bool,
    slim: bool,
    gear_beside: bool,
    stack_power: bool,
    pads: f32,
    throttle: f32,
    pad_left: f32,
    pad_right: f32,
}

fn layout(s: &Ui, w: f32, h: f32) -> Layout {
    let (l, t, r, b) = insets(w, h);
    let side = if w >= 850.0 { 26.0 } else { 18.0 };
    let (leading, trailing) = (l.max(side), r.max(side));
    let top = t.max(9.0);
    let bottom = b.max(if h > 500.0 { 17.0 } else { 9.0 });
    let available = w - leading - trailing;
    let half = available * 0.5;
    let room = h - bottom - (top + 52.0);
    let large = s.large;
    // Rudder lives under the throttle. Reserve its row before stacking buttons.
    let desired = (if large { 178.0f32 } else { 148.0 })
        .min(w * if large { 0.215 } else { 0.164 })
        .min((h * if large { 0.39 } else { 0.329 }).max(100.0));
    let pads = (half - 2.0).min(desired).min(room).max(82.0);
    let gear_beside = room < 273.0 || h < 382.0;
    let stack_power = room >= 382.0;
    let overhead = 54.0
        + if gear_beside {
            56.0
        } else if stack_power {
            160.0
        } else {
            108.0
        };
    let throttle = (pads * 0.93).max(94.0).min(room - overhead).max(64.0);
    Layout {
        leading,
        trailing,
        top,
        bottom,
        compact: available < 606.0 || half < 282.0,
        slim: available < 463.0 || half < 208.0,
        gear_beside,
        stack_power,
        pads,
        throttle,
        pad_left: leading,
        pad_right: trailing,
    }
}

/// Fixed touch surface; the visual stick follows the thumb.
fn stick_zone(lay: &Layout, w: f32, h: f32, left: bool) -> R {
    let half = w * 0.5;
    let y = (lay.top + 56.0).max(h / 3.0);
    let (x, end) = if left {
        (lay.pad_left, half)
    } else {
        (half, w - lay.pad_right)
    };
    R::new(x, y, (end - x).max(1.0), (h - lay.bottom - y).max(1.0))
}

/// Continuous radial dead zone. Positive y pulls back.
pub(super) fn stick_response(x: f32, y: f32, diameter: f32) -> (f32, f32) {
    let r = x.hypot(y);
    let range = (diameter * 0.355).max(1.0);
    let dead = (range * 0.082).max(3.0);
    if r <= dead {
        return (0.0, 0.0);
    }
    let u = ((r - dead) / (range - dead).max(1.0)).min(1.0);
    let gain = u * (0.72 + 0.28 * u * u) / r;
    (x * gain, y * gain)
}

pub(super) fn yaw_response(x: f32, width: f32) -> f32 {
    let v = (x - width / 2.0) / (width * 0.36).max(1.0);
    let m = ((v.abs() - 0.08) / 0.92).clamp(0.0, 1.0);
    if v < 0.0 {
        -m
    } else {
        m
    }
}

/// Lever position in 0–1.2 with a detent at dry thrust.
pub(super) fn power_response(y: f32, height: f32) -> f32 {
    let value = ((1.0 - y / height.max(1.0)) * 1.2).clamp(0.0, 1.2);
    if (value - 1.0).abs() < 0.058f32.min(6.0 / height.max(1.0)) {
        1.0
    } else {
        value
    }
}

// ---- vector glyphs (stand-ins for the SF Symbols of the original) ----

#[derive(Clone, Copy)]
enum Glyph {
    Plane,
    Quad,
    Down,
    Left,
    Right,
    Close,
    Viewfinder,
    Rotate,
    Scope,
    Bug,
    More,
    Eye(bool),
    Display,
    Rays,
    Hand,
    Map,
    Replay,
    House,
    Magnify,
    Check,
    Power,
}

fn arc(c: &Canvas, x: f32, y: f32, r: f32, a0: f32, a1: f32, col: Rgba, lw: f32) {
    c.stroke_color(col, lw);
    unsafe {
        CGContextSetLineCap(c.c, 1);
        CGContextBeginPath(c.c);
        CGContextAddArc(c.c, x as f64, y as f64, r as f64, a0 as f64, a1 as f64, 0);
        CGContextStrokePath(c.c);
    }
}

fn glyph(c: &Canvas, g: Glyph, x: f32, y: f32, s: f32, col: Rgba) {
    let p = |u: f32, v: f32| (x + u * s, y + v * s);
    let lw = (s * 0.1).max(1.6);
    match g {
        Glyph::Plane => {
            // SF "airplane" points east; the toolbar tilts it 32° up.
            let (sn, cs) = (-32f32).to_radians().sin_cos();
            let half = [
                (0.5, 0.0),
                (0.4, 0.06),
                (0.12, 0.06),
                (-0.08, 0.46),
                (-0.18, 0.46),
                (-0.06, 0.06),
                (-0.3, 0.06),
                (-0.4, 0.2),
                (-0.47, 0.2),
                (-0.42, 0.0),
            ];
            let pts: Vec<_> = half
                .iter()
                .copied()
                .chain(half.iter().rev().skip(1).map(|&(u, v)| (u, -v)))
                .map(|(u, v)| p(u * cs - v * sn, u * sn + v * cs))
                .collect();
            c.poly(&pts, col);
        }
        Glyph::Quad => {
            for (u, v) in [(-0.3, -0.3), (0.3, -0.3), (-0.3, 0.3), (0.3, 0.3)] {
                let (cx, cy) = p(u, v);
                c.circle(cx, cy, s * 0.15, None, Some((col, lw * 0.8)));
            }
            c.line(&[p(-0.2, -0.2), p(0.2, 0.2)], col, lw);
            c.line(&[p(-0.2, 0.2), p(0.2, -0.2)], col, lw);
        }
        Glyph::Down => c.line(&[p(-0.3, -0.15), p(0.0, 0.15), p(0.3, -0.15)], col, lw),
        Glyph::Left => c.line(&[p(0.15, -0.3), p(-0.15, 0.0), p(0.15, 0.3)], col, lw),
        Glyph::Right => c.line(&[p(-0.15, -0.3), p(0.15, 0.0), p(-0.15, 0.3)], col, lw),
        Glyph::Close => {
            c.line(&[p(-0.28, -0.28), p(0.28, 0.28)], col, lw);
            c.line(&[p(-0.28, 0.28), p(0.28, -0.28)], col, lw);
        }
        Glyph::Viewfinder => {
            for (u, v) in [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)] {
                c.line(
                    &[
                        p(0.42 * u, 0.18 * v),
                        p(0.42 * u, 0.4 * v),
                        p(0.2 * u, 0.4 * v),
                    ],
                    col,
                    lw,
                );
            }
        }
        Glyph::Rotate | Glyph::Replay => {
            let r = s * 0.34;
            arc(c, x, y, r, 0.9, 0.9 + 5.0, col, lw);
            let a = 0.9f32;
            let (ex, ey) = (x + r * a.cos(), y + r * a.sin());
            c.poly(
                &[
                    (ex - s * 0.16, ey - s * 0.02),
                    (ex + s * 0.14, ey - s * 0.05),
                    (ex + s * 0.01, ey + s * 0.2),
                ],
                col,
            );
            if let Glyph::Rotate = g {
                c.circle(x, y, s * 0.09, Some(col), None);
            }
        }
        Glyph::Scope => {
            c.circle(x, y, s * 0.3, None, Some((col, lw)));
            for (u, v) in [(0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)] {
                c.line(&[p(0.16 * u, 0.16 * v), p(0.46 * u, 0.46 * v)], col, lw);
            }
        }
        Glyph::Bug => {
            let (hx, hy) = p(0.0, -0.3);
            c.circle(hx, hy, s * 0.12, Some(col), None);
            c.circle(x, y + s * 0.08, s * 0.28, Some(col), None);
            for v in [-0.05, 0.12, 0.28] {
                c.line(&[p(-0.44, v), p(0.44, v)], col, lw * 0.7);
            }
        }
        Glyph::More => {
            for u in [-0.3, 0.0, 0.3] {
                let (cx, cy) = p(u, 0.0);
                c.circle(cx, cy, s * 0.075, Some(col), None);
            }
        }
        Glyph::Eye(open) => {
            let pts: Vec<_> = (0..=32)
                .map(|i| {
                    let t = i as f32 / 32.0 * std::f32::consts::TAU;
                    p(0.46 * t.cos(), 0.24 * t.sin())
                })
                .collect();
            c.line(&pts, col, lw);
            c.circle(x, y, s * 0.11, Some(col), None);
            if !open {
                c.line(&[p(-0.4, -0.4), p(0.4, 0.4)], col, lw);
            }
        }
        Glyph::Display => {
            c.round(
                R::new(x - s * 0.42, y - s * 0.32, s * 0.84, s * 0.52),
                s * 0.06,
                None,
                Some((col, lw)),
            );
            c.line(&[p(-0.18, 0.36), p(0.18, 0.36)], col, lw);
        }
        Glyph::Rays => {
            c.circle(x, y, s * 0.14, Some(col), None);
            for i in 0..8 {
                let a = i as f32 * std::f32::consts::FRAC_PI_4;
                c.line(
                    &[
                        p(0.26 * a.cos(), 0.26 * a.sin()),
                        p(0.44 * a.cos(), 0.44 * a.sin()),
                    ],
                    col,
                    lw,
                );
            }
        }
        Glyph::Hand => {
            let pts: Vec<_> = (0..=16)
                .map(|i| {
                    let u = i as f32 / 16.0 - 0.5;
                    p(u * 0.9, 0.16 * (u * 12.0).sin())
                })
                .collect();
            c.line(&pts, col, lw);
        }
        Glyph::Map => {
            let outline = [
                p(-0.44, -0.3),
                p(-0.15, -0.4),
                p(0.15, -0.3),
                p(0.44, -0.4),
                p(0.44, 0.3),
                p(0.15, 0.4),
                p(-0.15, 0.3),
                p(-0.44, 0.4),
                p(-0.44, -0.3),
            ];
            c.line(&outline, col, lw);
            c.line(&[p(-0.15, -0.4), p(-0.15, 0.3)], col, lw * 0.8);
            c.line(&[p(0.15, -0.3), p(0.15, 0.4)], col, lw * 0.8);
        }
        Glyph::House => c.line(
            &[
                p(-0.36, -0.02),
                p(0.0, -0.4),
                p(0.36, -0.02),
                p(0.3, 0.0),
                p(0.3, 0.38),
                p(-0.3, 0.38),
                p(-0.3, 0.0),
                p(-0.36, -0.02),
            ],
            col,
            lw,
        ),
        Glyph::Magnify => {
            let (cx, cy) = p(-0.08, -0.08);
            c.circle(cx, cy, s * 0.28, None, Some((col, lw)));
            c.line(&[p(0.13, 0.13), p(0.42, 0.42)], col, lw * 1.2);
            c.line(&[p(-0.2, -0.08), p(0.04, -0.08)], col, lw);
            c.line(&[p(-0.08, -0.2), p(-0.08, 0.04)], col, lw);
        }
        Glyph::Check => c.line(&[p(-0.3, 0.0), p(-0.08, 0.24), p(0.32, -0.26)], col, lw),
        Glyph::Power => {
            arc(c, x, y + s * 0.04, s * 0.32, -1.0, 4.14, col, lw);
            c.line(&[p(0.0, -0.44), p(0.0, -0.02)], col, lw);
        }
    }
}

/// `FlightScreen.stick`: outer disc, dashed ring, four ticks and the knob.
fn draw_stick(c: &Canvas, x: f32, y: f32, d: f32, tip: (f32, f32), alpha: f32) {
    let a = |col: Rgba| with_a(col, col[3] * alpha);
    c.circle(
        x,
        y,
        d * 0.5,
        Some(a(with_a(DARK, 0.42))),
        Some((a([1.0, 1.0, 1.0, 0.49]), 1.0)),
    );
    let ring = d * 0.5 - 10.0;
    let dashes = ((std::f32::consts::TAU * ring) / 7.0).floor().max(4.0);
    let step = std::f32::consts::TAU / dashes;
    for i in 0..dashes as usize {
        let t = i as f32 * step;
        arc(
            c,
            x,
            y,
            ring,
            t,
            t + step * 2.0 / 7.0,
            a([1.0, 1.0, 1.0, 0.32]),
            1.0,
        );
    }
    for i in 0..4 {
        let (sn, cs) = (i as f32 * std::f32::consts::FRAC_PI_2).sin_cos();
        let (r0, r1) = (d * 0.5 - 14.0, d * 0.5 - 4.0);
        c.line(
            &[(x + sn * r0, y - cs * r0), (x + sn * r1, y - cs * r1)],
            a([1.0, 1.0, 1.0, 0.68]),
            2.0,
        );
    }
    c.circle(x, y, 5.0, None, Some((a([1.0, 1.0, 1.0, 0.36]), 1.0)));
    let knob = (d * 0.38).max(44.0) * 0.5;
    let live = tip != (0.0, 0.0);
    let (kx, ky) = (x + tip.0, y + tip.1);
    c.circle(
        kx,
        ky,
        knob,
        Some(a(with_a(SEA, if live { 0.44 } else { 0.23 }))),
        Some((a(SEA), 1.3)),
    );
    c.circle(kx, ky, 3.5, Some(a(SEA)), None);
}

fn icon(c: &mut Canvas, x: f32, y: f32, g: Glyph, col: Rgba, action: Action) -> R {
    let r = R::new(x, y, TOOL, TOOL);
    match g {
        Glyph::More | Glyph::Eye(_) => glyph(c, g, r.cx(), r.cy(), TOOL * 0.45, col),
        _ => glyph(c, g, r.cx(), r.cy(), TOOL * 0.39, col),
    }
    c.hit(r, action);
    r
}

fn divider(c: &Canvas, x: f32, cy: f32) {
    c.rect(R::new(x, cy - 9.0, 1.0, 18.0), RULE);
}

fn scene_name(s: &Ui) -> &'static str {
    if s.drone {
        "无人机"
    } else if s.cold {
        "冷启动"
    } else {
        "掠海"
    }
}

fn viewpoint(s: &Ui) -> &'static str {
    match (s.drone, s.view) {
        (true, 0) => "云台",
        (true, _) | (false, 1) => "跟踪",
        (false, 0) => "初始",
        (false, 7) => "座舱",
        _ => "机外",
    }
}

fn toolbar(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let w = c.w;
    let y = lay.top;
    let cy = y + TOOL * 0.5;
    let eye_x = w - lay.trailing - TOOL;
    if !s.clean {
        // Left: scene menu, handling, pause.
        let font = TOOL * 0.34;
        let name = scene_name(s);
        let name_w = if lay.compact {
            0.0
        } else {
            6.0 + c.measure(name, Wt::Bold, font)
        };
        let scene_w = 14.0 + 18.0 + name_w + 6.0 + 9.0 + 14.0;
        let status = if s.agl < 0.9 {
            "着地"
        } else if s.mps < 0.12 && s.climb.abs() < 0.1 {
            "悬停"
        } else {
            "飞行"
        };
        let handle = if lay.slim {
            "手动"
        } else {
            HANDLES[(s.handle as usize).min(2)]
        };
        let handle_w = if s.drone {
            if lay.compact {
                0.0
            } else {
                24.0 + c.measure(status, Wt::Bold, 14.0)
            }
        } else {
            26.0 + c.measure(handle, Wt::Mono, TOOL * 0.295)
        };
        let left = R::new(lay.leading, y, scene_w + 1.0 + handle_w + TOOL, TOOL);
        instrument(c, left, TOOL * 0.5);
        let mut x = left.x + 14.0;
        if s.drone {
            glyph(c, Glyph::Quad, x + 9.0, cy, 18.0, SEA);
        } else {
            glyph(c, Glyph::Plane, x + 9.0, cy, 19.0, SEA);
        }
        x += 18.0;
        if !lay.compact {
            c.text(name, Wt::Bold, font, x + 6.0, cy, Al::L, WHITE);
            x += name_w;
        }
        glyph(c, Glyph::Down, x + 6.0 + 4.5, cy + 1.0, 9.0, WHITE);
        c.hit(R::new(left.x, y, scene_w, TOOL), Action::Flyout(1));
        x = left.x + scene_w;
        divider(c, x, cy);
        x += 1.0;
        if s.drone {
            if !lay.compact {
                c.text(status, Wt::Bold, 14.0, x + 12.0, cy, Al::L, SEA);
            }
        } else {
            c.text(handle, Wt::Mono, TOOL * 0.295, x + 13.0, cy, Al::L, SEA);
            c.hit(R::new(x, y, handle_w, TOOL), Action::Handle);
        }
        x += handle_w;
        let pr = R::new(x, y, TOOL, TOOL);
        if s.paused {
            icon_play(c, pr.cx() + 1.0, pr.cy(), 15.0, SEA)
        } else {
            icon_pause(c, pr.cx(), pr.cy(), 16.0, WHITE)
        }
        c.hit(pr, Action::Pause);

        // Right: camera, track/initial, recentre, monitor, settings.
        let seated = !s.drone && s.view == 7;
        let cam_glyph = if s.drone {
            Glyph::Quad
        } else if seated {
            Glyph::Viewfinder
        } else {
            Glyph::Plane
        };
        let label = viewpoint(s);
        let item_font = TOOL * 0.32;
        let cam_w = if lay.compact && !s.drone {
            TOOL
        } else {
            14.0 + 16.0 + 6.0 + c.measure(label, Wt::Bold, item_font) + 14.0
        };
        let rotate = !lay.slim && !s.drone && !seated;
        let icons = rotate as u8 + !lay.compact as u8 + !lay.slim as u8 + 1;
        let right_w = cam_w + 1.0 + icons as f32 * TOOL;
        let right = R::new(eye_x - 10.0 - right_w, y, right_w, TOOL);
        instrument(c, right, TOOL * 0.5);
        let cr = R::new(right.x, y, cam_w, TOOL);
        if cam_w == TOOL {
            glyph(c, cam_glyph, cr.cx(), cy, 18.0, WHITE);
        } else {
            glyph(c, cam_glyph, cr.x + 14.0 + 8.0, cy, 16.0, WHITE);
            c.text(label, Wt::Bold, item_font, cr.x + 36.0, cy, Al::L, WHITE);
        }
        c.hit(cr, Action::View);
        let mut x = cr.right();
        divider(c, x, cy);
        x += 1.0;
        if rotate {
            x = icon(c, x, y, Glyph::Rotate, WHITE, Action::Track).right();
        }
        if !lay.compact {
            x = icon(c, x, y, Glyph::Scope, WHITE, Action::Recenter).right();
        }
        if !lay.slim {
            let col = if s.debug { SEA } else { WHITE };
            x = icon(c, x, y, Glyph::Bug, col, Action::Debug).right();
        }
        icon(c, x, y, Glyph::More, WHITE, Action::Flyout(2));
    }
    // Hide or show the controls.
    let er = R::new(eye_x, y, TOOL, TOOL);
    let a = if s.clean { 0.55 } else { 1.0 };
    c.round(
        er,
        TOOL * 0.5,
        Some(with_a(DARK, 0.78 * a)),
        Some(([1.0, 1.0, 1.0, 0.21 * a], 0.8)),
    );
    glyph(c, Glyph::Eye(!s.clean), er.cx(), cy, TOOL * 0.45, with_a(WHITE, a));
    c.hit(er, Action::Clean);
}

fn strip(c: &Canvas, s: &Ui, lay: &Layout) {
    let lead = if s.drone {
        format!("↕ {:+.1} m/s", s.climb)
    } else {
        format!("M {:.2}", s.mach)
    };
    let alt = if s.drone { s.agl } else { s.alt as f32 };
    let parts = [
        (lead, SEA),
        (format!("{:.0} m/s", s.mps), WHITE),
        (format!("{:.0} m", alt), WHITE),
    ];
    let size = 13.0;
    let widths: Vec<f32> = parts
        .iter()
        .map(|(t, _)| c.measure(t, Wt::Mono, size))
        .collect();
    let tw = widths.iter().sum::<f32>() + 8.0 * (parts.len() - 1) as f32;
    let r = R::new(c.w * 0.5 - tw * 0.5 - 13.0, lay.top + TOOL + 7.0, tw + 26.0, 34.0);
    instrument(c, r, 17.0);
    let mut x = r.x + 13.0;
    for ((t, col), tw) in parts.iter().zip(widths) {
        c.text(t, Wt::Mono, size, x, r.cy(), Al::L, *col);
        x += tw + 8.0;
    }
}

fn monitor(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let lines = [
        (format!("v{}", env!("CARGO_PKG_VERSION")), SEA),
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
    ];
    let lh = 14.0;
    let ph = 12.0 + lh * lines.len() as f32 + 2.0 * (lines.len() - 1) as f32;
    let mut right = c.w - lay.trailing;
    let y = lay.top + TOOL + 5.0;
    if lay.slim {
        let br = R::new(right - TOOL, y, TOOL, TOOL);
        instrument(c, br, TOOL * 0.5);
        let col = if s.debug { SEA } else { WHITE };
        icon(c, br.x, br.y, Glyph::Bug, col, Action::Debug);
        right = br.x - 5.0;
    }
    if s.debug {
        let r = R::new(right - 133.0, y, 133.0, ph);
        instrument(c, r, 10.0);
        for (i, (t, col)) in lines.iter().enumerate() {
            let ly = r.y + 6.0 + lh * 0.5 + (lh + 2.0) * i as f32;
            c.text(t, Wt::Mono, 10.0, r.x + 8.0, ly, Al::L, *col);
        }
    }
}

fn pedals(c: &mut Canvas, s: &Ui, r: R) {
    instrument(c, r, 22.0);
    glyph(c, Glyph::Left, r.x + 16.0, r.cy(), 11.0, WHITE);
    glyph(c, Glyph::Right, r.right() - 16.0, r.cy(), 11.0, WHITE);
    let tw = r.w * 0.56;
    c.round(
        R::new(r.cx() - tw * 0.5, r.cy() - 1.5, tw, 3.0),
        1.5,
        Some([1.0, 1.0, 1.0, 0.24]),
        None,
    );
    let kx = r.cx() + s.yaw * r.w * 0.28;
    c.round(R::new(kx - 10.5, r.cy() - 4.0, 21.0, 8.0), 4.0, Some(SEA), None);
    c.zone(r, Action::Rudder);
}

fn power(c: &mut Canvas, s: &Ui, r: R, th: f32) {
    instrument(c, r, 18.0);
    let value = s.lever.unwrap_or(s.throttle as f32 / 100.0);
    let level = (value / 1.2).clamp(0.0, 1.0);
    let hot = value > 1.001;
    let col = if hot { ORANGE } else { SEA };
    let pct = format!("{}%", (value * 100.0).round() as i32);
    c.text(&pct, Wt::Mono, 14.0, r.cx(), r.y + 7.0 + 9.0, Al::C, col);
    let bar = R::new(r.cx() - 29.0, r.y + 7.0 + 18.0 + 4.0, 58.0, th);
    let bb = bar.bottom();
    c.round(
        R::new(bar.cx() - 2.0, bar.y, 4.0, th),
        2.0,
        Some([1.0, 1.0, 1.0, 0.22]),
        None,
    );
    if level > 0.0 {
        c.round(
            R::new(bar.cx() - 2.0, bb - th * level, 4.0, th * level),
            2.0,
            Some(col),
            None,
        );
    }
    // Orange afterburner line at 100 %.
    c.rect(R::new(bar.cx() - 13.5, bb - th * 5.0 / 6.0 - 2.0, 27.0, 2.0), ORANGE);
    c.round(
        R::new(bar.cx() - 15.5, bb - th * level - 4.0, 31.0, 8.0),
        4.0,
        Some(WHITE),
        None,
    );
    c.text(
        if hot { "加力" } else { "THR" },
        Wt::Bold,
        10.0,
        r.cx(),
        bb + 8.0 + 6.5,
        Al::C,
        if hot { ORANGE } else { WHITE },
    );
    c.zone(bar, Action::Lever);
}

fn brake(c: &mut Canvas, s: &Ui, r: R) {
    instrument(c, r, r.h * 0.5);
    if s.braking {
        c.round(r, r.h * 0.5, Some(ORANGE), None);
    }
    c.text("BRAKE", Wt::Bold, 11.0, r.cx(), r.cy(), Al::C, WHITE);
    c.hit(r, Action::Brake);
}

fn gear(c: &mut Canvas, s: &Ui, r: R) {
    instrument(c, r, 16.0);
    c.text("GEAR", Wt::Medium, 10.0, r.cx(), r.cy() - 8.0, Al::C, WHITE);
    let state = if s.gear_pos > 0.99 {
        "DN"
    } else if s.gear_pos < 0.01 {
        "UP"
    } else {
        "···"
    };
    let col = if s.gear { SEA } else { WHITE };
    c.text(state, Wt::Mono, 14.0, r.cx(), r.cy() + 8.0, Al::C, col);
    c.hit(r, Action::Gear);
}

/// Throttle, brake, gear and rudder opposite the stick.
fn hand_controls(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let (w, h) = (c.w, c.h);
    let mirror = s.left;
    let pw = lay.pads.max(130.0);
    let bottom = h - lay.bottom;
    let px = if mirror {
        w - lay.pad_right - pw
    } else {
        lay.pad_left
    };
    pedals(c, s, R::new(px, bottom - TOOL, pw, TOOL));
    let row_b = bottom - TOOL - 8.0;
    let ph = lay.throttle + 57.0;
    let aux = !lay.stack_power;
    let col_w = if lay.stack_power { 64.0 } else { 58.0 };
    let total = col_w + if aux { 8.0 + 64.0 } else { 0.0 };
    let x0 = if mirror {
        w - lay.pad_right - total
    } else {
        lay.pad_left
    };
    let (col_x, aux_x) = if mirror {
        (x0 + if aux { 72.0 } else { 0.0 }, x0)
    } else {
        (x0, x0 + col_w + 8.0)
    };
    let mut y = row_b - ph;
    power(c, s, R::new(col_x + (col_w - 58.0) * 0.5, y, 58.0, ph), lay.throttle);
    if lay.stack_power {
        y -= 6.0 + TOOL;
        brake(c, s, R::new(col_x + (col_w - 64.0) * 0.5, y, 64.0, TOOL));
    }
    if !lay.gear_beside {
        y -= 6.0 + TOOL;
        gear(c, s, R::new(col_x + (col_w - 58.0) * 0.5, y, 58.0, TOOL));
    }
    if aux {
        let mut y = row_b - TOOL;
        brake(c, s, R::new(aux_x, y, 64.0, TOOL));
        if lay.gear_beside {
            y -= 7.0 + TOOL;
            gear(c, s, R::new(aux_x + 3.0, y, 58.0, TOOL));
        }
    }
}

fn quad_sticks(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let (w, h) = (c.w, c.h);
    let d = lay.pads;
    let y = h - lay.bottom - d;
    for (i, left) in [true, false].into_iter().enumerate() {
        let x = if left { lay.pad_left } else { w - lay.pad_right - d };
        let r = R::new(x, y, d, d);
        let label = if left { "升降 · 转向" } else { "前后 · 平移" };
        let lw = c.measure(label, Wt::Bold, 12.0) + 24.0;
        let lr = R::new(r.cx() - lw * 0.5, y - 7.0 - 26.0, lw, 26.0);
        instrument(c, lr, 13.0);
        c.text(label, Wt::Bold, 12.0, lr.cx(), lr.cy(), Al::C, WHITE);
        let tip = (s.quad[i][0], s.quad[i][1]);
        draw_stick(c, r.cx(), r.cy(), d, tip, 1.0);
        if !s.paused {
            c.zone(r, Action::Quad(left));
        }
    }
}

fn floating_stick(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let zone = stick_zone(lay, c.w, c.h, s.left);
    let d = lay.pads;
    c.zone(zone, Action::Stick(d.round() as u16));
    let (x, y, tip, alpha) = match s.stick {
        Some([ax, ay, tx, ty]) => (ax, ay, (tx, ty), 1.0),
        None => {
            let x = if s.left {
                zone.x + d * 0.5
            } else {
                zone.right() - d * 0.5
            };
            let y = zone.y + (d * 0.5).max(zone.h - d * 0.5 - 40f32.min(zone.h - d));
            (x, y, (0.0, 0.0), 0.58)
        }
    };
    draw_stick(c, x, y, d, tip, alpha);
}

fn loading(c: &mut Canvas, s: &Ui) {
    let (w, h) = (c.w, c.h);
    let text = format!(
        "正在加载  {} · {}",
        scene_name(s),
        PERIODS[(s.period as usize).min(3)]
    );
    let tw = c.measure(&text, Wt::Regular, 17.0);
    let bw = c.measure("返回", Wt::Regular, 17.0) + 24.0;
    let pw = 18.0 + 20.0 + 14.0 + tw + 14.0 + bw + 18.0;
    let r = R::new(w * 0.5 - pw * 0.5, h * 0.5 - 28.0, pw, 56.0);
    instrument(c, r, 22.0);
    let sx = r.x + 18.0 + 10.0;
    arc(c, sx, r.cy(), 8.0, 0.0, 4.6, SEA, 2.0);
    c.text(&text, Wt::Regular, 17.0, sx + 10.0 + 14.0, r.cy(), Al::L, WHITE);
    let br = R::new(r.right() - 18.0 - bw, r.cy() - 17.0, bw, 34.0);
    c.round(br, 8.0, Some(with_a(SEA, 0.15)), None);
    c.text("返回", Wt::Regular, 17.0, br.cx(), br.cy(), Al::C, SEA);
    c.hit(br, Action::Home);
}

// ---- flyout menus ----

enum Row {
    Periods,
    Item {
        title: String,
        glyph: Glyph,
        value: String,
        checked: bool,
        page: Option<u8>,
        action: Option<Action>,
    },
}

fn item(title: &str, glyph: Glyph, action: Action) -> Row {
    Row::Item {
        title: title.into(),
        glyph,
        value: String::new(),
        checked: false,
        page: None,
        action: Some(action),
    }
}
fn check(title: &str, glyph: Glyph, on: bool, action: Action) -> Row {
    Row::Item {
        title: title.into(),
        glyph,
        value: String::new(),
        checked: on,
        page: None,
        action: Some(action),
    }
}
fn page(title: &str, glyph: Glyph, value: &str, to: u8) -> Row {
    Row::Item {
        title: title.into(),
        glyph,
        value: value.into(),
        checked: false,
        page: Some(to),
        action: None,
    }
}

/// Title, parent page and rows of a flyout page.
fn pages(s: &Ui) -> (&'static str, Option<u8>, Vec<Row>) {
    use Action::*;
    match s.flyout {
        1 => {
            let mut rows = vec![Row::Periods];
            if s.drone {
                rows.push(item("返回开始菜单", Glyph::House, Home));
                rows.push(item("返回起点", Glyph::Replay, Reset));
            } else {
                rows.push(check("掠海", Glyph::Plane, !s.cold, Scene(false)));
                rows.push(check("冷启动", Glyph::Power, s.cold, Scene(true)));
                rows.push(item("从头播放", Glyph::Replay, Reset));
                rows.push(item("返回开始菜单", Glyph::House, Home));
            }
            ("飞行场景", None, rows)
        }
        3 => (
            "画质",
            Some(2),
            (0..3)
                .map(|i| {
                    check(
                        QUALITY[i],
                        Glyph::Display,
                        s.quality as usize == i,
                        SetQuality(i as u8),
                    )
                })
                .collect(),
        ),
        4 => {
            let row = if s.quality == 0 {
                Row::Item {
                    title: "省电模式 · 光追已关闭".into(),
                    glyph: Glyph::Rays,
                    value: String::new(),
                    checked: false,
                    page: None,
                    action: None,
                }
            } else if s.rt {
                check("关闭场景光追与反射", Glyph::Rays, true, RT)
            } else {
                check("开启场景光追与反射", Glyph::Rays, false, RT)
            };
            ("光追与反射", Some(2), vec![row])
        }
        5 => (
            "触控布局",
            Some(2),
            vec![
                item(
                    if s.left {
                        "改用右手摇杆"
                    } else {
                        "改用左手摇杆"
                    },
                    Glyph::Hand,
                    Hand,
                ),
                item(
                    if s.large { "标准摇杆" } else { "加大摇杆" },
                    Glyph::Magnify,
                    Large,
                ),
            ],
        ),
        _ => {
            let mut rows = vec![
                Row::Periods,
                page(
                    "画质",
                    Glyph::Display,
                    QUALITY[(s.quality as usize).min(2)],
                    3,
                ),
                page(
                    "光追与反射",
                    Glyph::Rays,
                    if s.rt { "开" } else { "关" },
                    4,
                ),
            ];
            if s.drone {
                rows.push(item(
                    if s.large {
                        "标准双摇杆"
                    } else {
                        "加大双摇杆"
                    },
                    Glyph::Magnify,
                    Large,
                ));
            } else {
                rows.push(page(
                    "触控布局",
                    Glyph::Hand,
                    if s.left { "左手" } else { "右手" },
                    5,
                ));
            }
            rows.push(item("三维地图与标注", Glyph::Map, Map));
            rows.push(item("回正视线", Glyph::Scope, Recenter));
            if !s.drone {
                rows.push(item(
                    if s.view == 1 {
                        "初始视角"
                    } else {
                        "跟踪视角 · 360°"
                    },
                    Glyph::Rotate,
                    Track,
                ));
            }
            rows.push(item(
                if s.drone {
                    "返回起点"
                } else {
                    "重播当前场景"
                },
                Glyph::Replay,
                Reset,
            ));
            ("飞行设置", None, rows)
        }
    }
}

fn row_height(r: &Row) -> f32 {
    match r {
        Row::Periods => 51.0,
        Row::Item { .. } => 48.0,
    }
}

/// Panel frame, scroll viewport and content height.
fn panel_frame(s: &Ui, lay: &Layout, w: f32, h: f32, rows: &[Row]) -> (R, R, f32) {
    let spare = w - lay.leading - lay.trailing;
    let width = 326f32.min(spare);
    let top = lay.top + TOOL + 7.0;
    let max_h = 136f32.max(568f32.min(h - top - lay.bottom));
    let content = rows.iter().map(row_height).sum::<f32>() + 5.0 * (rows.len().max(1) - 1) as f32;
    let chrome = 3.0 + TOOL + 7.0 + 11.0;
    let vh = content.min(max_h - chrome).max(0.0);
    let x = if s.flyout == 1 {
        lay.leading
    } else {
        w - lay.trailing - width
    };
    let r = R::new(x, top, width, chrome + vh);
    let view = R::new(x + 12.0, top + 3.0 + TOOL + 7.0, width - 24.0, vh);
    (r, view, content)
}

/// How far the open flyout can scroll, in points.
pub(super) fn flyout_overflow(s: &Ui, w: f32, h: f32) -> f32 {
    if s.flyout == 0 {
        return 0.0;
    }
    let lay = layout(s, w, h);
    let (_, _, rows) = pages(s);
    let (_, view, content) = panel_frame(s, &lay, w, h, &rows);
    (content - view.h).max(0.0)
}

fn flyout(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let (w, h) = (c.w, c.h);
    // Controls underneath stop receiving touches while a menu is open.
    c.hits.clear();
    c.rect(R::new(0.0, 0.0, w, h), [0.0, 0.0, 0.0, 0.22]);
    c.zone(R::new(0.0, 0.0, w, h), Action::Flyout(0));
    let (title, parent, rows) = pages(s);
    let (pr, view, content) = panel_frame(s, lay, w, h, &rows);
    c.round(
        pr,
        22.0,
        Some(with_a(DARK, 0.975)),
        Some(([1.0, 1.0, 1.0, 0.17], 1.0)),
    );
    c.zone(pr, Action::Panel);
    let hy = pr.y + 3.0;
    let mut tx = pr.x + 10.0 + 12.0;
    if let Some(p) = parent {
        icon(c, pr.x + 10.0, hy, Glyph::Left, WHITE, Action::Flyout(p));
        tx = pr.x + 10.0 + TOOL;
    }
    c.text(title, Wt::Bold, 17.0, tx, hy + TOOL * 0.5, Al::L, WHITE);
    icon(c, pr.right() - 10.0 - TOOL, hy, Glyph::Close, WHITE, Action::Flyout(0));

    let off = s.scroll.clamp(0.0, (content - view.h).max(0.0));
    let mut targets: Vec<(R, Action)> = Vec::new();
    c.clip(view, |c| {
        let mut y = view.y - off;
        for row in &rows {
            let rh = row_height(row);
            match row {
                Row::Periods => {
                    let gap = 5.0;
                    let cw = (view.w - gap * 3.0) / 4.0;
                    for (i, name) in PERIODS.iter().enumerate() {
                        let r = R::new(view.x + (cw + gap) * i as f32, y, cw, 46.0);
                        let on = s.period as usize == i;
                        c.round(
                            r,
                            12.0,
                            Some(if on { SEA } else { [1.0, 1.0, 1.0, 0.09] }),
                            None,
                        );
                        c.text(
                            name,
                            Wt::Bold,
                            14.0,
                            r.cx(),
                            r.cy(),
                            Al::C,
                            if on { DARK } else { WHITE },
                        );
                        targets.push((r, Action::Period(i as u8)));
                    }
                }
                Row::Item {
                    title,
                    glyph: g,
                    value,
                    checked,
                    page,
                    action,
                } => {
                    let r = R::new(view.x, y, view.w, rh);
                    let live = page.is_some() || action.is_some();
                    let a = if live { 1.0 } else { 0.45 };
                    c.round(
                        r,
                        12.0,
                        Some(if *checked {
                            with_a(SEA, 0.13)
                        } else {
                            [1.0, 1.0, 1.0, 0.052]
                        }),
                        None,
                    );
                    glyph(c, *g, r.x + 13.0 + 11.5, r.cy(), 18.0, with_a(SEA, a));
                    let mut xr = r.right() - 13.0;
                    if page.is_some() {
                        glyph(c, Glyph::Right, xr - 4.0, r.cy(), 10.0, SECONDARY);
                        xr -= 16.0;
                    }
                    if *checked {
                        glyph(c, Glyph::Check, xr - 8.0, r.cy(), 16.0, SEA);
                        xr -= 24.0;
                    }
                    if !value.is_empty() {
                        xr -= c.text(value, Wt::Regular, 15.0, xr, r.cy(), Al::R, SECONDARY) + 4.0;
                    }
                    let tx = r.x + 13.0 + 23.0 + 12.0;
                    c.clip(R::new(tx, r.y, (xr - tx).max(0.0), r.h), |c| {
                        c.text(title, Wt::Medium, 16.0, tx, r.cy(), Al::L, with_a(WHITE, a));
                    });
                    if let Some(p) = page {
                        targets.push((r, Action::Flyout(*p)));
                    } else if let Some(act) = action {
                        targets.push((r, *act));
                    }
                }
            }
            y += rh + 5.0;
        }
    });
    for (r, a) in targets {
        // Only the visible part of a row is touchable.
        let y0 = r.y.max(view.y);
        let y1 = r.bottom().min(view.bottom());
        if y1 - y0 > 8.0 {
            c.zone(R::new(r.x, y0, r.w, y1 - y0), a);
        }
    }
}

fn flight(c: &mut Canvas, s: &Ui, _ins: (f32, f32, f32, f32)) {
    // SwiftUI point sizes are not scaled with the menu's `k`.
    let k = c.k;
    c.k = 1.0;
    let (w, h) = (c.w, c.h);
    let lay = layout(s, w, h);
    if s.loading {
        loading(c, s);
        c.k = k;
        return;
    }
    if !s.clean {
        // Touch surfaces first: later hits take precedence.
        if s.drone {
            quad_sticks(c, s, &lay);
        } else {
            floating_stick(c, s, &lay);
            hand_controls(c, s, &lay);
        }
        let seated = !s.drone && s.view == 7;
        if !seated && !(s.debug && lay.compact) {
            strip(c, s, &lay);
        }
        monitor(c, s, &lay);
        if s.finished {
            let lw = c.measure("重新开始", Wt::Bold, TOOL * 0.32);
            let rw = 14.0 + 16.0 + 6.0 + lw + 14.0;
            let r = R::new(w * 0.5 - rw * 0.5, h * 0.5 - TOOL * 0.5, rw, TOOL);
            instrument(c, r, 22.0);
            glyph(c, Glyph::Replay, r.x + 22.0, r.cy(), 16.0, WHITE);
            c.text("重新开始", Wt::Bold, TOOL * 0.32, r.x + 36.0, r.cy(), Al::L, WHITE);
            c.hit(r, Action::Reset);
        }
    }
    toolbar(c, s, &lay);
    c.toast(&s.message, lay.top + TOOL + 7.0 + 34.0 + 30.0);
    if s.flyout != 0 {
        flyout(c, s, &lay);
    }
    c.k = k;
}
