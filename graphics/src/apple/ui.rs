//! Native Chinese menu, map and flight HUD for Apple platforms.
//!
//! Everything is rasterised with CoreGraphics / CoreText into a transparent,
//! premultiplied BGRA8 buffer that is composited over the live 3D scene.
//! Drawing happens in logical top-left points; the buffer is physical pixels.

#![allow(non_upper_case_globals, clippy::too_many_arguments)]

use super::{Action, Hit, Ui};
use glam::Vec2;
use std::ffi::c_void;

// ---------------------------------------------------------------- FFI ----

type Ref = *mut c_void;
type CRef = *const c_void;

#[repr(C)]
#[derive(Clone, Copy)]
struct CGPoint {
    x: f64,
    y: f64,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct CGSize {
    w: f64,
    h: f64,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct CGRect {
    o: CGPoint,
    s: CGSize,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct CGAffineTransform {
    a: f64,
    b: f64,
    c: f64,
    d: f64,
    tx: f64,
    ty: f64,
}

#[link(name = "CoreFoundation", kind = "framework")]
extern "C" {
    static kCFBooleanTrue: CRef;
    static kCFTypeDictionaryKeyCallBacks: u8;
    static kCFTypeDictionaryValueCallBacks: u8;
    fn CFRelease(r: CRef);
    fn CFStringCreateWithBytes(a: CRef, b: *const u8, n: isize, enc: u32, bom: u8) -> Ref;
    fn CFDictionaryCreate(
        a: CRef,
        k: *const CRef,
        v: *const CRef,
        n: isize,
        kc: *const u8,
        vc: *const u8,
    ) -> Ref;
    fn CFAttributedStringCreate(a: CRef, s: CRef, attrs: CRef) -> Ref;
}

#[link(name = "CoreGraphics", kind = "framework")]
extern "C" {
    fn CGColorSpaceCreateDeviceRGB() -> Ref;
    fn CGColorSpaceRelease(s: Ref);
    fn CGBitmapContextCreate(
        d: *mut c_void,
        w: usize,
        h: usize,
        bpc: usize,
        bpr: usize,
        cs: Ref,
        info: u32,
    ) -> Ref;
    fn CGContextRelease(c: Ref);
    fn CGContextFlush(c: Ref);
    fn CGContextTranslateCTM(c: Ref, x: f64, y: f64);
    fn CGContextScaleCTM(c: Ref, x: f64, y: f64);
    fn CGContextSaveGState(c: Ref);
    fn CGContextRestoreGState(c: Ref);
    fn CGContextClipToRect(c: Ref, r: CGRect);
    fn CGContextSetRGBFillColor(c: Ref, r: f64, g: f64, b: f64, a: f64);
    fn CGContextSetRGBStrokeColor(c: Ref, r: f64, g: f64, b: f64, a: f64);
    fn CGContextSetLineWidth(c: Ref, w: f64);
    fn CGContextSetLineCap(c: Ref, cap: i32);
    fn CGContextSetLineJoin(c: Ref, j: i32);
    fn CGContextSetShouldSmoothFonts(c: Ref, b: bool);
    fn CGContextSetAllowsFontSubpixelPositioning(c: Ref, b: bool);
    fn CGContextSetShouldSubpixelPositionFonts(c: Ref, b: bool);
    fn CGContextSetInterpolationQuality(c: Ref, q: i32);
    fn CGContextBeginPath(c: Ref);
    fn CGContextMoveToPoint(c: Ref, x: f64, y: f64);
    fn CGContextAddLineToPoint(c: Ref, x: f64, y: f64);
    fn CGContextAddArc(c: Ref, x: f64, y: f64, r: f64, a0: f64, a1: f64, cw: i32);
    fn CGContextClosePath(c: Ref);
    fn CGContextAddPath(c: Ref, p: CRef);
    fn CGContextFillPath(c: Ref);
    fn CGContextStrokePath(c: Ref);
    fn CGContextFillRect(c: Ref, r: CGRect);
    fn CGContextSetTextMatrix(c: Ref, t: CGAffineTransform);
    fn CGContextSetTextPosition(c: Ref, x: f64, y: f64);
    fn CGPathCreateWithRoundedRect(r: CGRect, cw: f64, ch: f64, t: *const CGAffineTransform)
        -> Ref;
    fn CGPathRelease(p: Ref);
    fn CGGradientCreateWithColorComponents(
        cs: Ref,
        comps: *const f64,
        locs: *const f64,
        n: usize,
    ) -> Ref;
    fn CGGradientRelease(g: Ref);
    fn CGContextDrawLinearGradient(c: Ref, g: Ref, a: CGPoint, b: CGPoint, opts: u32);
}

#[link(name = "CoreText", kind = "framework")]
extern "C" {
    static kCTFontAttributeName: CRef;
    static kCTForegroundColorFromContextAttributeName: CRef;
    fn CTFontCreateWithName(name: CRef, size: f64, m: *const CGAffineTransform) -> Ref;
    fn CTFontCreateUIFontForLanguage(kind: u32, size: f64, lang: CRef) -> Ref;
    fn CTLineCreateWithAttributedString(s: CRef) -> Ref;
    fn CTLineDraw(l: CRef, c: Ref);
    fn CTLineGetTypographicBounds(l: CRef, a: *mut f64, d: *mut f64, g: *mut f64) -> f64;
}

fn cfstr(s: &str) -> Ref {
    unsafe {
        CFStringCreateWithBytes(
            std::ptr::null(),
            s.as_ptr(),
            s.len() as isize,
            0x0800_0100,
            0,
        )
    }
}

// ------------------------------------------------------------- palette ----

type Rgba = [f32; 4];
const INK: Rgba = [1.0, 1.0, 1.0, 0.96];
const DIM: Rgba = [1.0, 1.0, 1.0, 0.89];
const FAINT: Rgba = [1.0, 1.0, 1.0, 0.78];
const GLASS: Rgba = [0.05, 0.07, 0.10, 0.83];
const GLASS_HI: Rgba = [0.09, 0.12, 0.16, 0.72];
const LINE: Rgba = [1.0, 1.0, 1.0, 0.14];
const ACCENT: Rgba = [0.43, 0.82, 1.0, 1.0];
const GO: Rgba = [0.52, 0.92, 0.62, 1.0];

const fn with_a(c: Rgba, a: f32) -> Rgba {
    [c[0], c[1], c[2], a]
}

#[derive(Clone, Copy, PartialEq)]
enum Wt {
    Light,
    Regular,
    Medium,
    Bold,
    /// Monospaced figures, like SwiftUI `.monospaced` in the 158 HUD.
    Mono,
}

#[derive(Clone, Copy, PartialEq)]
enum Al {
    L,
    C,
    R,
}

#[derive(Clone, Copy, PartialEq)]
enum Style {
    Plain,
    Primary,
    Disabled,
}

#[derive(Clone, Copy)]
struct R {
    x: f32,
    y: f32,
    w: f32,
    h: f32,
}

impl R {
    fn new(x: f32, y: f32, w: f32, h: f32) -> R {
        R { x, y, w, h }
    }
    fn cg(self) -> CGRect {
        CGRect {
            o: CGPoint {
                x: self.x as f64,
                y: self.y as f64,
            },
            s: CGSize {
                w: self.w as f64,
                h: self.h as f64,
            },
        }
    }
    fn cx(self) -> f32 {
        self.x + self.w * 0.5
    }
    fn cy(self) -> f32 {
        self.y + self.h * 0.5
    }
    fn right(self) -> f32 {
        self.x + self.w
    }
    fn bottom(self) -> f32 {
        self.y + self.h
    }
}

// --------------------------------------------------------------- canvas ----

struct Canvas {
    c: Ref,
    w: f32,
    h: f32,
    k: f32,
    hits: Vec<Hit>,
    fonts: std::cell::RefCell<std::collections::HashMap<(u8, u64), Ref>>,
}

impl Canvas {
    fn fill_color(&self, c: Rgba) {
        unsafe {
            CGContextSetRGBFillColor(self.c, c[0] as f64, c[1] as f64, c[2] as f64, c[3] as f64)
        }
    }
    fn stroke_color(&self, c: Rgba, w: f32) {
        unsafe {
            CGContextSetRGBStrokeColor(self.c, c[0] as f64, c[1] as f64, c[2] as f64, c[3] as f64);
            CGContextSetLineWidth(self.c, w as f64);
        }
    }

    fn round(&self, r: R, rad: f32, fill: Option<Rgba>, stroke: Option<(Rgba, f32)>) {
        if !(r.w > 0. && r.h > 0.) {
            return;
        }
        let rad = rad.min(r.w * 0.5).min(r.h * 0.5).max(0.0) as f64;
        unsafe {
            let p = CGPathCreateWithRoundedRect(r.cg(), rad, rad, std::ptr::null());
            if p.is_null() {
                return;
            }
            if let Some(f) = fill {
                self.fill_color(f);
                CGContextAddPath(self.c, p);
                CGContextFillPath(self.c);
            }
            if let Some((s, w)) = stroke {
                let inset = R::new(r.x + w * 0.5, r.y + w * 0.5, r.w - w, r.h - w);
                if !(inset.w > 0. && inset.h > 0.) {
                    CGPathRelease(p);
                    return;
                }
                let irad = (rad - w as f64 * 0.5).clamp(0., inset.w.min(inset.h) as f64 * 0.5);
                let q = CGPathCreateWithRoundedRect(inset.cg(), irad, irad, std::ptr::null());
                if q.is_null() {
                    CGPathRelease(p);
                    return;
                }
                self.stroke_color(s, w);
                CGContextAddPath(self.c, q);
                CGContextStrokePath(self.c);
                CGPathRelease(q);
            }
            CGPathRelease(p);
        }
    }

    fn rect(&self, r: R, c: Rgba) {
        self.fill_color(c);
        unsafe { CGContextFillRect(self.c, r.cg()) }
    }

    fn circle(&self, x: f32, y: f32, rad: f32, fill: Option<Rgba>, stroke: Option<(Rgba, f32)>) {
        unsafe {
            if let Some(f) = fill {
                self.fill_color(f);
                CGContextBeginPath(self.c);
                CGContextAddArc(
                    self.c,
                    x as f64,
                    y as f64,
                    rad as f64,
                    0.0,
                    std::f64::consts::TAU,
                    0,
                );
                CGContextFillPath(self.c);
            }
            if let Some((s, w)) = stroke {
                self.stroke_color(s, w);
                CGContextBeginPath(self.c);
                CGContextAddArc(
                    self.c,
                    x as f64,
                    y as f64,
                    rad as f64,
                    0.0,
                    std::f64::consts::TAU,
                    0,
                );
                CGContextStrokePath(self.c);
            }
        }
    }

    fn line(&self, pts: &[(f32, f32)], c: Rgba, w: f32) {
        if pts.len() < 2 {
            return;
        }
        unsafe {
            self.stroke_color(c, w);
            CGContextSetLineCap(self.c, 1);
            CGContextSetLineJoin(self.c, 1);
            CGContextBeginPath(self.c);
            CGContextMoveToPoint(self.c, pts[0].0 as f64, pts[0].1 as f64);
            for p in &pts[1..] {
                CGContextAddLineToPoint(self.c, p.0 as f64, p.1 as f64);
            }
            CGContextStrokePath(self.c);
        }
    }

    fn poly(&self, pts: &[(f32, f32)], c: Rgba) {
        unsafe {
            self.fill_color(c);
            CGContextBeginPath(self.c);
            CGContextMoveToPoint(self.c, pts[0].0 as f64, pts[0].1 as f64);
            for p in &pts[1..] {
                CGContextAddLineToPoint(self.c, p.0 as f64, p.1 as f64);
            }
            CGContextClosePath(self.c);
            CGContextFillPath(self.c);
        }
    }

    /// Vertical or horizontal scrim: `stops` are (location, alpha) of black.
    fn gradient(&self, a: (f32, f32), b: (f32, f32), stops: &[(f32, f32)]) {
        let mut comps = Vec::with_capacity(stops.len() * 4);
        let mut locs = Vec::with_capacity(stops.len());
        for &(l, al) in stops {
            comps.extend_from_slice(&[0.01, 0.02, 0.04, al as f64]);
            locs.push(l as f64);
        }
        unsafe {
            let cs = CGColorSpaceCreateDeviceRGB();
            let g =
                CGGradientCreateWithColorComponents(cs, comps.as_ptr(), locs.as_ptr(), stops.len());
            CGContextDrawLinearGradient(
                self.c,
                g,
                CGPoint {
                    x: a.0 as f64,
                    y: a.1 as f64,
                },
                CGPoint {
                    x: b.0 as f64,
                    y: b.1 as f64,
                },
                3,
            );
            CGGradientRelease(g);
            CGColorSpaceRelease(cs);
        }
    }

    fn clip<F: FnOnce(&Self)>(&self, r: R, f: F) {
        unsafe {
            CGContextSaveGState(self.c);
            CGContextClipToRect(self.c, r.cg());
        }
        f(self);
        unsafe { CGContextRestoreGState(self.c) }
    }

    // ---- text ----

    fn line_for(&self, s: &str, wt: Wt, size: f32) -> Ref {
        let size = (size * self.k) as f64;
        unsafe {
            let font = *self
                .fonts
                .borrow_mut()
                .entry((wt as u8, size.to_bits()))
                .or_insert_with(|| {
                    let name = cfstr(match wt {
                        Wt::Light => "PingFangSC-Light",
                        Wt::Regular => "PingFangSC-Regular",
                        Wt::Medium => "PingFangSC-Medium",
                        Wt::Bold => "PingFangSC-Semibold",
                        Wt::Mono => "Menlo-Bold",
                    });
                    let mut font = CTFontCreateWithName(name, size, std::ptr::null());
                    CFRelease(name);
                    if font.is_null() {
                        font = CTFontCreateUIFontForLanguage(
                            match wt {
                                Wt::Bold => 3,
                                Wt::Mono => 1, // kCTFontUIFontUserFixedPitch
                                _ => 2,
                            },
                            size,
                            std::ptr::null(),
                        );
                    }
                    font
                });
            if font.is_null() {
                return std::ptr::null_mut();
            }
            let text = cfstr(s);
            let keys = [
                kCTFontAttributeName,
                kCTForegroundColorFromContextAttributeName,
            ];
            let vals = [font as CRef, kCFBooleanTrue];
            let dict = CFDictionaryCreate(
                std::ptr::null(),
                keys.as_ptr(),
                vals.as_ptr(),
                2,
                &kCFTypeDictionaryKeyCallBacks,
                &kCFTypeDictionaryValueCallBacks,
            );
            let attr = CFAttributedStringCreate(std::ptr::null(), text, dict);
            let line = CTLineCreateWithAttributedString(attr);
            CFRelease(attr);
            CFRelease(dict);
            CFRelease(text);

            line
        }
    }

    fn measure(&self, s: &str, wt: Wt, size: f32) -> f32 {
        if s.is_empty() {
            return 0.0;
        }
        unsafe {
            let l = self.line_for(s, wt, size);
            if l.is_null() {
                return 0.;
            }
            let (mut a, mut d, mut g) = (0.0, 0.0, 0.0);
            let w = CTLineGetTypographicBounds(l, &mut a, &mut d, &mut g);
            CFRelease(l);
            w as f32
        }
    }

    /// Draws `s` vertically centred on `cy`. Returns the drawn width.
    fn text(&self, s: &str, wt: Wt, size: f32, x: f32, cy: f32, al: Al, c: Rgba) -> f32 {
        if s.is_empty() {
            return 0.0;
        }
        unsafe {
            let l = self.line_for(s, wt, size);
            if l.is_null() {
                return 0.;
            }
            let (mut a, mut d, mut g) = (0.0, 0.0, 0.0);
            let w = CTLineGetTypographicBounds(l, &mut a, &mut d, &mut g) as f32;
            let x0 = match al {
                Al::L => x,
                Al::C => x - w * 0.5,
                Al::R => x - w,
            };
            // Optical centre: cap-height sits a little above the box centre.
            let base = cy + ((a - d) as f32) * 0.5;
            self.fill_color(c);
            CGContextSetTextMatrix(
                self.c,
                CGAffineTransform {
                    a: 1.0,
                    b: 0.0,
                    c: 0.0,
                    d: -1.0,
                    tx: 0.0,
                    ty: 0.0,
                },
            );
            CGContextSetTextPosition(self.c, x0 as f64, base as f64);
            CTLineDraw(l, self.c);
            CFRelease(l);
            w
        }
    }

    // ---- widgets ----

    fn hit(&mut self, r: R, action: Action) {
        // Visuals may be compact; touch targets never drop below 44 pt.
        let min = 44.0;
        let (w, h) = (r.w.max(min), r.h.max(min));
        self.hits.push(Hit {
            x: r.cx() - w * 0.5,
            y: r.cy() - h * 0.5,
            w,
            h,
            action,
        });
    }

    /// Exact touch surface (sticks, levers, menus); no 44 pt growth.
    fn zone(&mut self, r: R, action: Action) {
        self.hits.push(Hit {
            x: r.x,
            y: r.y,
            w: r.w,
            h: r.h,
            action,
        });
    }

    fn panel(&self, r: R, rad: f32) {
        self.round(r, rad, Some(GLASS), Some((LINE, 1.0)));
    }

    fn button(&mut self, r: R, label: &str, size: f32, style: Style, action: Option<Action>) {
        let rad = r.h * 0.5;
        let (bg, stroke, fg, wt) = match style {
            Style::Primary => (
                [0.96, 0.97, 0.98, 0.94],
                None,
                [0.04, 0.06, 0.09, 1.0],
                Wt::Bold,
            ),
            Style::Plain => (GLASS, Some((LINE, 1.0)), INK, Wt::Medium),
            Style::Disabled => (GLASS, Some((LINE, 1.0)), FAINT, Wt::Medium),
        };
        if bg[3] > 0.0 || stroke.is_some() {
            self.round(r, rad, if bg[3] > 0.0 { Some(bg) } else { None }, stroke);
        }
        self.text(label, wt, size, r.cx(), r.cy(), Al::C, fg);
        if let (Some(a), true) = (action, style != Style::Disabled) {
            self.hit(r, a);
        }
    }

    /// Pill button sized to its label.
    fn pill(
        &mut self,
        x: f32,
        y: f32,
        h: f32,
        label: &str,
        size: f32,
        style: Style,
        action: Option<Action>,
        al: Al,
    ) -> R {
        let w = (self.measure(label, Wt::Medium, size) + h * 0.9).max(h);
        let x0 = match al {
            Al::L => x,
            Al::C => x - w * 0.5,
            Al::R => x - w,
        };
        let r = R::new(x0, y, w, h);
        self.button(r, label, size, style, action);
        r
    }

    /// Segmented control; returns its rect.
    fn segments(
        &mut self,
        r: R,
        labels: &[&str],
        sel: usize,
        size: f32,
        act: impl Fn(usize) -> Action,
    ) {
        self.round(r, r.h * 0.5, Some(GLASS), Some((LINE, 1.0)));
        let n = labels.len() as f32;
        let pad = 3.0;
        let cw = (r.w - pad * 2.0) / n;
        for (i, l) in labels.iter().enumerate() {
            let c = R::new(r.x + pad + cw * i as f32, r.y + pad, cw, r.h - pad * 2.0);
            if i == sel {
                self.round(c, c.h * 0.5, Some([0.96, 0.97, 0.98, 0.92]), None);
                self.text(
                    l,
                    Wt::Bold,
                    size,
                    c.cx(),
                    c.cy(),
                    Al::C,
                    [0.04, 0.06, 0.09, 1.0],
                );
            } else {
                self.text(l, Wt::Regular, size, c.cx(), c.cy(), Al::C, DIM);
            }
            self.hit(c, act(i));
        }
    }

    fn toast(&self, msg: &str, cy: f32) {
        if msg.is_empty() {
            return;
        }
        let size = 13.0;
        let tw = self.measure(msg, Wt::Medium, size).min(self.w - 120.0);
        let h = 32.0 * self.k;
        let r = R::new(self.w * 0.5 - tw * 0.5 - 18.0, cy - h * 0.5, tw + 36.0, h);
        self.round(r, h * 0.5, Some(GLASS_HI), Some((LINE, 1.0)));
        self.clip(R::new(r.x + 12.0, r.y, r.w - 24.0, r.h), |c| {
            c.text(msg, Wt::Medium, size, r.cx(), r.cy(), Al::C, INK);
        });
    }
}

// Icons drawn as vectors so they never depend on a symbol font.

fn icon_pause(c: &Canvas, x: f32, y: f32, s: f32, col: Rgba) {
    let bw = s * 0.22;
    c.round(
        R::new(x - s * 0.3, y - s * 0.4, bw, s * 0.8),
        1.5,
        Some(col),
        None,
    );
    c.round(
        R::new(x + s * 0.08, y - s * 0.4, bw, s * 0.8),
        1.5,
        Some(col),
        None,
    );
}
fn icon_play(c: &Canvas, x: f32, y: f32, s: f32, col: Rgba) {
    c.poly(
        &[
            (x - s * 0.3, y - s * 0.42),
            (x + s * 0.42, y),
            (x - s * 0.3, y + s * 0.42),
        ],
        col,
    );
}
fn icon_back(c: &Canvas, x: f32, y: f32, s: f32, col: Rgba) {
    c.line(
        &[
            (x + s * 0.15, y - s * 0.38),
            (x - s * 0.22, y),
            (x + s * 0.15, y + s * 0.38),
        ],
        col,
        2.0,
    );
}

// ----------------------------------------------------------------- entry ----

pub(super) fn paint(s: &Ui, width: usize, height: usize, scale: f32) -> (Vec<u8>, Vec<Hit>) {
    let mut px = vec![0u8; width * height * 4];
    if width == 0 || height == 0 {
        return (px, Vec::new());
    }
    let scale = if scale > 0.0 { scale } else { 1.0 };
    let (w, h) = (width as f32 / scale, height as f32 / scale);
    unsafe {
        let cs = CGColorSpaceCreateDeviceRGB();
        // kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little => BGRA8.
        let ctx = CGBitmapContextCreate(
            px.as_mut_ptr() as *mut c_void,
            width,
            height,
            8,
            width * 4,
            cs,
            2 | (2 << 12),
        );
        CGColorSpaceRelease(cs);
        if ctx.is_null() {
            return (px, Vec::new());
        }
        CGContextTranslateCTM(ctx, 0.0, height as f64);
        CGContextScaleCTM(ctx, scale as f64, -(scale as f64));
        CGContextSetShouldSmoothFonts(ctx, false);
        CGContextSetAllowsFontSubpixelPositioning(ctx, true);
        CGContextSetShouldSubpixelPositionFonts(ctx, true);
        CGContextSetInterpolationQuality(ctx, 3);

        let k = (h.min(w * 0.6) / 375.0).clamp(1.0, 1.3);
        let mut c = Canvas {
            c: ctx,
            w,
            h,
            k,
            hits: Vec::new(),
            fonts: Default::default(),
        };
        let ins = insets(w, h);
        match s.mode {
            1 => map(&mut c, s, ins),
            2 => flight(&mut c, s, ins),
            _ => menu(&mut c, s, ins),
        }
        CGContextFlush(ctx);
        CGContextRelease(ctx);
        for font in c.fonts.into_inner().into_values() {
            if !font.is_null() {
                CFRelease(font)
            }
        }
        (px, c.hits)
    }
}

/// (left, top, right, bottom) safe margins in points.
fn insets(w: f32, h: f32) -> (f32, f32, f32, f32) {
    let phone = h < 520.0 && w > h;
    if phone {
        // Landscape iPhone: sensor housing on one side, home indicator below.
        (52.0, 14.0, 52.0, 20.0)
    } else if w < h {
        (18.0, 52.0, 18.0, 28.0)
    } else {
        (28.0, 24.0, 28.0, 24.0)
    }
}

// Display names only; index 2 is still TimeOfDay::Sunset.
const PERIODS: [&str; 4] = ["白天", "黄昏", "暮光", "夜晚"];
const QUALITY: [&str; 3] = ["节能", "均衡", "原生"];
/// `climates` and `visibilityNames` in the 158 SkyArc.swift.
const WEATHER: [&str; 3] = ["晴朗", "海雾", "阵风"];
const RANGE: [&str; 4] = ["随天气", "16 公里", "8 公里", "3.5 公里"];
const TOOLS: [&str; 4] = ["平移", "标点", "绘制", "区域"];

/// 158 Departure.swift `routes`: preset (`DEMOS` index + 1), name, icon.
const ROUTES: [(u8, &str, Glyph); 15] = [
    (1, "掠海", Glyph::Waves),
    (2, "跑道起飞", Glyph::Plane),
    (3, "进近着陆", Glyph::Plane),
    (14, "滨海城区", Glyph::Building),
    (15, "南部海湾", Glyph::Waves),
    (16, "冷启动", Glyph::Power),
    (17, "林海", Glyph::Tree),
    (18, "航站楼", Glyph::Plane),
    (19, "高山湖", Glyph::Mountain),
    (12, "跨音速", Glyph::Wind),
    (13, "翼尖涡流", Glyph::Wind),
    (5, "海岸线", Glyph::Map),
    (11, "穿云", Glyph::Cloud(false)),
    (20, "幕墙飞越", Glyph::Building),
    (4, "爬升", Glyph::Plane),
];
/// 158 Departure.swift `quadRoutes`, in menu order.
const QUAD_ROUTES: [(u8, &str, Glyph); 10] = [
    (14, "中央公园", Glyph::Tree),
    (1, "掠海", Glyph::Waves),
    (16, "冷启动", Glyph::Power),
    (15, "南部海湾", Glyph::Waves),
    (2, "机场跑道", Glyph::Plane),
    (18, "航站楼", Glyph::Plane),
    (5, "海岸线", Glyph::Map),
    (17, "林海", Glyph::Tree),
    (19, "高山湖", Glyph::Mountain),
    (11, "云层上空", Glyph::Cloud(false)),
];
/// Route rows of 飞行场景, 机场与山海 and 飞行演示 (158 `routeRows`).
const SCENE_ROUTES: [u8; 4] = [14, 1, 15, 16];
const AIRPORT_ROUTES: [u8; 6] = [2, 3, 18, 19, 17, 5];
const DEMO_ROUTES: [u8; 5] = [4, 11, 12, 13, 20];

/// Every scene the route menu offers for this aircraft, in menu order.
pub(super) fn route_ids(drone: bool) -> Vec<u8> {
    if drone {
        QUAD_ROUTES.iter().map(|r| r.0).collect()
    } else {
        SCENE_ROUTES
            .iter()
            .chain(&AIRPORT_ROUTES)
            .chain(&DEMO_ROUTES)
            .copied()
            .collect()
    }
}

fn route(drone: bool, id: u8) -> Option<(u8, &'static str, Glyph)> {
    let list: &[(u8, &str, Glyph)] = if drone { &QUAD_ROUTES } else { &ROUTES };
    list.iter().copied().find(|r| r.0 == id)
}

/// 158 `stations` (地面观景机位) by preset. Ids are `Session::stations`.
pub(super) fn stations(route: u8) -> &'static [(u8, &'static str)] {
    match route {
        15 => &[
            (8, "南湾全景"),
            (11, "海岸丘陵"),
            (12, "群岛"),
            (20, "岩岸"),
        ],
        14 => &[
            (9, "中心城区全景"),
            (15, "滨河大道"),
            (30, "体育场"),
            (32, "滨河摩天轮"),
            (33, "大学回廊"),
            (34, "植物温室"),
            (35, "旧交易所"),
            (36, "潟湖酒店"),
            (37, "旧港钟楼"),
            (38, "鱼市场"),
            (39, "轮渡总站"),
            (40, "潮汐大厅"),
            (45, "山坡街巷"),
            (49, "北岸木屋"),
            (50, "林边公寓"),
            (51, "北岸街区"),
            (67, "街角店"),
            (66, "购物广场"),
            (70, "海湾远眺"),
            (71, "中央公园"),
            (74, "喷泉广场"),
            (77, "入海口"),
            (78, "坝顶公路"),
            (79, "中心街区"),
            (80, "东侧山脊"),
            (82, "北岸海湾"),
            (83, "环岛公路"),
            (84, "度假海滩"),
        ],
        16 => &[(14, "跑道旁")],
        2 | 3 | 18 => &[
            (10, "廊桥"),
            (13, "展机坪"),
            (62, "填海机场"),
            (63, "机库与油库"),
            (68, "航站楼"),
            (69, "登机口"),
            (75, "海上进近灯桥"),
            (76, "远眺双跑道"),
            (81, "机场南山"),
        ],
        19 => &[
            (18, "木屋"),
            (19, "半岛全景"),
            (21, "栈桥"),
            (22, "缆车"),
            (23, "索道"),
            (24, "山顶站"),
            (46, "峡谷河流"),
            (47, "东部湖泊"),
            (56, "双河全景"),
            (55, "东湖飞瀑"),
            (52, "雪线悬瀑"),
            (54, "西湖跌水"),
            (58, "东谷堰塞湖"),
            (59, "西谷堰塞湖"),
            (53, "双河汇流湖"),
            (57, "西部山脊"),
        ],
        _ => &[],
    }
}

fn status_line(c: &Canvas, s: &Ui, x: f32, cy: f32, al: Al) {
    let rt = if s.rt { "光追" } else { "光追 关" };
    let q = QUALITY[(s.quality as usize).min(2)];
    let text = if s.mode == 1 || s.fps == 0 {
        format!("{q}  ·  {rt}")
    } else {
        format!("{}  ·  {}  ·  {} FPS", q, rt, s.fps)
    };
    let tw = c.measure(&text, Wt::Regular, 11.0);
    let h = 22.0 * c.k;
    let x0 = match al {
        Al::L => x,
        Al::C => x - tw * 0.5 - 10.0,
        Al::R => x - tw - 20.0,
    };
    c.round(
        R::new(x0, cy - h * 0.5, tw + 20.0, h),
        h * 0.5,
        Some([0.02, 0.03, 0.05, 0.78]),
        None,
    );
    c.text(&text, Wt::Regular, 11.0, x0 + 10.0, cy, Al::L, DIM);
}

// ------------------------------------------------------------------ menu ----

fn menu(c: &mut Canvas, s: &Ui, (l, t, r, b): (f32, f32, f32, f32)) {
    let (w, h, k) = (c.w, c.h, c.k);
    // Left-weighted scrim keeps the scene visible on the right.
    c.gradient(
        (0.0, 0.0),
        (w * 0.62, 0.0),
        &[(0.0, 0.79), (0.55, 0.37), (1.0, 0.0)],
    );
    c.gradient((0.0, h), (0.0, h * 0.68), &[(0.0, 0.45), (1.0, 0.0)]);

    let x = l + 8.0;
    let mut y = t + (h - t - b) * 0.16;
    c.text("天弧", Wt::Bold, 40.0, x, y + 22.0 * k, Al::L, INK);
    y += 62.0 * k;
    c.text(
        concat!("SKYARC   /   APPLE  A1   ", env!("CARGO_PKG_VERSION")),
        Wt::Light,
        13.0,
        x + 2.0,
        y,
        Al::L,
        DIM,
    );
    y += 28.0 * k;

    let bw = (w * 0.26).clamp(190.0, 300.0);
    let bh = 46.0 * k;
    let gap = 12.0 * k;
    if s.loading {
        let rr = R::new(x, y, bw, bh);
        c.round(rr, bh * 0.5, Some(GLASS), Some((LINE, 1.0)));
        c.text("载入中…", Wt::Medium, 16.0, rr.cx(), rr.cy(), Al::C, DIM);
    } else {
        c.button(
            R::new(x, y, bw, bh),
            "开始飞行",
            16.0,
            Style::Primary,
            Some(Action::Start),
        );
    }
    y += bh + gap;
    let choices = R::new(x, y, bw, bh * 0.86);
    if cfg!(any()) {
        c.segments(
            choices,
            &["Arc 07", "Arc 49", "无人机"],
            if s.drone { 2 } else { usize::from(s.arc49) },
            13.,
            |i| Action::Aircraft(i as u8),
        );
    } else {
        c.segments(
            choices,
            &["Arc 07", "无人机"],
            usize::from(s.drone),
            13.,
            |i| Action::Aircraft((i * 2) as u8),
        );
    }
    y += bh * 0.86 + 10.0 * k;
    let hw = (bw - gap) * 0.5;
    c.button(
        R::new(x, y, hw, bh * 0.8),
        "地图",
        14.,
        Style::Plain,
        Some(Action::Map),
    );
    c.button(
        R::new(x + hw + gap, y, hw, bh * 0.8),
        if s.cold { "冷启动" } else { "掠海起飞" },
        13.,
        Style::Plain,
        Some(Action::Cold),
    );

    // Bottom-right: time of day + quality.
    let sh = 34.0 * k;
    let segw = (44.0 * k * 4.0 + 6.).min(w * 0.42);
    let sx = w - r - segw;
    let sy = h - b - sh;
    c.segments(
        R::new(sx, sy, segw, sh),
        &PERIODS,
        (s.period as usize).min(3),
        13.0,
        |i| Action::Period(i as u8),
    );
    let ql = format!("画质 {}", QUALITY[(s.quality as usize).min(2)]);
    let qr = c.pill(
        sx - 10.0,
        sy,
        sh,
        &ql,
        13.0,
        Style::Plain,
        Some(Action::Quality),
        Al::R,
    );
    let _ = qr;

    // Top-right status.
    let badge = R::new(w - r - 158. * k, t - 5., 158. * k, 31.);
    c.round(badge, 15., Some(GLASS), None);
    c.hit(badge, Action::RT);
    let r = r + 13.;
    let rt_col = if s.rt { GO } else { FAINT };
    let rt = if s.rt {
        "硬件光追"
    } else if cfg!(target_abi = "sim") {
        "模拟器 · 光追关"
    } else {
        "光追 关"
    };
    let fw = c.text("METAL", Wt::Regular, 11.0, w - r, t + 10.0, Al::R, FAINT);
    c.circle(
        w - r - fw - 22.0 - c.measure(rt, Wt::Regular, 11.0),
        t + 10.0,
        3.0,
        Some(rt_col),
        None,
    );
    c.text(
        rt,
        Wt::Regular,
        11.0,
        w - r - fw - 14.0,
        t + 10.0,
        Al::R,
        if s.rt { DIM } else { FAINT },
    );

    c.toast(&s.message, h - b - sh - 34.0 * k);
}

// ------------------------------------------------------------------- map ----

fn map(c: &mut Canvas, s: &Ui, (l, t, r, b): (f32, f32, f32, f32)) {
    let (w, h, k) = (c.w, c.h, c.k);
    c.gradient((0.0, 0.0), (0.0, 70.0 * k + t), &[(0.0, 0.5), (1.0, 0.0)]);

    for (area, pts) in &s.lines {
        if pts.len() > 1 {
            if *area && pts.len() > 2 {
                c.poly(pts, with_a(ACCENT, 0.2));
                c.line(&[pts[0], pts[pts.len() - 1]], ACCENT, 2.);
            }
            c.line(pts, ACCENT, 2.);
        }
    }
    // Marks first so controls stay on top.
    for (i, (mx, my, label)) in s.marks.iter().enumerate() {
        let (mx, my) = (*mx, *my);
        c.line(&[(mx, my), (mx, my - 14.0)], with_a(INK, 0.9), 1.5);
        c.circle(
            mx,
            my - 18.0,
            6.5,
            Some(ACCENT),
            Some(([1.0, 1.0, 1.0, 0.95], 2.0)),
        );
        c.circle(mx, my, 2.0, Some(INK), None);
        let name = if label.is_empty() {
            format!("{}", i + 1)
        } else {
            label.clone()
        };
        let tw = c.measure(&name, Wt::Medium, 11.0);
        let pr = R::new(mx + 10.0, my - 28.0, tw + 14.0, 20.0);
        c.round(pr, 10.0, Some(GLASS_HI), None);
        c.text(&name, Wt::Medium, 11.0, pr.x + 7.0, pr.cy(), Al::L, INK);
    }

    let bh = 36.0 * k;
    let y = t;
    // Back to home.
    let back = R::new(l, y, bh, bh);
    c.round(back, bh * 0.5, Some(GLASS), Some((LINE, 1.0)));
    icon_back(c, back.cx(), back.cy(), 14.0 * k, INK);
    c.hit(back, Action::Home);
    c.text(
        "地图",
        Wt::Bold,
        17.0,
        back.right() + 12.0,
        back.cy(),
        Al::L,
        INK,
    );
    let tw = c.measure("地图", Wt::Bold, 17.0);
    if s.count > 0 {
        c.text(
            &format!("{} 项", s.count),
            Wt::Regular,
            12.0,
            back.right() + 20.0 + tw,
            back.cy(),
            Al::L,
            DIM,
        );
    }

    // Tools centred.
    let segw = (58.0 * k * 4.0).min(w * 0.4);
    let y = if w * 0.5 - segw * 0.5 < r + 207. * k {
        y + bh + 10.
    } else {
        y
    };
    c.segments(
        R::new(w * 0.5 - segw * 0.5, y, segw, bh),
        &TOOLS,
        (s.tool as usize).min(3),
        13.0,
        |i| Action::Tool(i as u8),
    );

    // Edit actions on the right.
    let y = t;
    let mut x = w - r;
    let ex = c.pill(
        x,
        y,
        bh,
        "导出",
        13.0,
        Style::Plain,
        Some(Action::Export),
        Al::R,
    );
    x = ex.x - 8.0;
    let cl = c.pill(
        x,
        y,
        bh,
        "清除",
        13.0,
        Style::Plain,
        Some(Action::Clear),
        Al::R,
    );
    x = cl.x - 8.0;
    c.pill(
        x,
        y,
        bh,
        "撤销",
        13.0,
        Style::Plain,
        Some(Action::Undo),
        Al::R,
    );

    // Zoom column, right edge.
    let zw = 44.0 * k;
    let zr = R::new(w - r - zw, h * 0.5 - zw, zw, zw * 2.0);
    c.panel(zr, zw * 0.5);
    c.rect(R::new(zr.x + 8.0, zr.cy() - 0.5, zw - 16.0, 1.0), LINE);
    let zi = R::new(zr.x, zr.y, zw, zw);
    let zo = R::new(zr.x, zr.y + zw, zw, zw);
    let a = 7.0 * k;
    c.line(&[(zi.cx() - a, zi.cy()), (zi.cx() + a, zi.cy())], INK, 2.0);
    c.line(&[(zi.cx(), zi.cy() - a), (zi.cx(), zi.cy() + a)], INK, 2.0);
    c.line(&[(zo.cx() - a, zo.cy()), (zo.cx() + a, zo.cy())], INK, 2.0);
    c.hit(zi, Action::ZoomIn);
    c.hit(zo, Action::ZoomOut);

    c.button(
        R::new(l, h * 0.5 - 46., 46., 42.),
        "升",
        14.,
        Style::Plain,
        Some(Action::Up),
    );
    c.button(
        R::new(l, h * 0.5 + 4., 46., 42.),
        "降",
        14.,
        Style::Plain,
        Some(Action::Down),
    );
    c.segments(
        R::new(w * 0.5 - 96., h - b - 40. * k, 192., 38. * k),
        &PERIODS,
        s.period as usize,
        12.,
        |i| Action::Period(i as u8),
    );
    c.hit(R::new(l, h - b - 44. * k, 148., 44. * k), Action::Quality);
    // Fly from here.
    let fh = 44.0 * k;
    if s.loading {
        let fr = R::new(w - r - 140.0 * k, h - b - fh, 140.0 * k, fh);
        c.round(fr, fh * 0.5, Some(GLASS), Some((LINE, 1.0)));
        c.text("载入中…", Wt::Medium, 15.0, fr.cx(), fr.cy(), Al::C, DIM);
    } else {
        c.button(
            R::new(w - r - 140.0 * k, h - b - fh, 140.0 * k, fh),
            "进入飞行",
            15.0,
            Style::Primary,
            Some(Action::Fly),
        );
    }
    status_line(c, s, l, h - b - fh * 0.5, Al::L);

    c.toast(&s.message, t + bh + 30.0 * k);
}

// ---------------------------------------------------------------- flight ----
//
// Restored from the Build 158 flight screen. Build 159 kept 158's screen and
// flight behaviour (Architecture/ChangeLog.md). Reference sources are the
// hash-checked archive Diagnostics/0.10.15/solar/legacy/source:
// platform/Apple/FlightLab/SkyArc.swift (FlightScreen) and TouchControls.swift
// (TouchLayout, TouchResponse). Sizes are points, unscaled like SwiftUI.

const SEA: Rgba = [0.39, 0.99, 0.84, 1.0];
const DARK: Rgba = [0.012, 0.057, 0.095, 1.0];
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

/// Left and right flight controls: white on one translucent dark, no hue.
/// State shows as brightness, so it survives bright sky and water.
const CONTROL: Rgba = with_a(DARK, 0.58);
const RIM: Rgba = [1.0, 1.0, 1.0, 0.49];
const RIM_ON: Rgba = [1.0, 1.0, 1.0, 0.90];
const MARK: Rgba = [1.0, 1.0, 1.0, 0.92];
const TRACK: Rgba = [1.0, 1.0, 1.0, 0.24];
/// Pressed or lit fill; still translucent.
const LIT: Rgba = [1.0, 1.0, 1.0, 0.72];

fn control(c: &Canvas, r: R, rad: f32, held: bool) {
    let rim = if held { (RIM_ON, 1.6) } else { (RIM, 1.0) };
    c.round(r, rad, Some(CONTROL), Some(rim));
}

/// Stick ring and travel against the 158 pad size.
const STICK_SCALE: f32 = 1.3;
/// Throttle panel around its track: value above, caption below.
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
/// Between the throttle panel, the yaw bar and the button row.
const GAP: f32 = 8.0;
/// Yaw centre to the bottom edge: half the bar, a gap and the button row.
const YAW_DROP: f32 = TOOL * 1.5 + GAP;
/// Yaw centre up to the bottom of the throttle panel.
const LEVER_RISE: f32 = TOOL * 0.5 + GAP;

/// Same logical obstructions as TouchLayout in the 158 client.
struct Layout {
    leading: f32,
    trailing: f32,
    top: f32,
    bottom: f32,
    compact: bool,
    slim: bool,
    /// 158 pad size: drone sticks, and the knob of the flight stick.
    pads: f32,
    /// Flight stick ring; the finger's travel scales with it.
    stick: f32,
    /// Throttle track length, and whether its caption made room for it.
    throttle: f32,
    tight: bool,
    /// Width of the yaw bar.
    yaw: f32,
    /// Resting centres left and right, mirrored about the screen centre
    /// wherever both sides have room, and their common height.
    rest: [f32; 2],
    rest_y: f32,
    pad_left: f32,
    pad_right: f32,
    vertical: Option<(f32, f32)>,
    horizontal: Option<(f32, f32)>,
    stick_start: f32,
}

fn layout(s: &Ui, w: f32, h: f32) -> Layout {
    let (l, t, r, b) = insets(w, h);
    let side: f32 = if w >= 850.0 { 26.0 } else { 18.0 };
    let mut leading = l.max(side);
    let mut trailing = r.max(side);
    let mut top = t.max(9.);
    let mut bottom = b.max(if h > 500. { 17. } else { 9. });
    let (mut pad_left, mut pad_right) = (leading, trailing);
    let (safe_top, safe_bottom) = s
        .regions
        .as_ref()
        .map_or((0., 0.), |z| (z.top.max(0.), z.bottom.max(0.)));
    let usable_h = (h - safe_top - safe_bottom).max(0.);
    let third = safe_top + usable_h / 3.;
    let mut vertical = None;
    let mut horizontal = None;
    if let Some(z) = s.regions.as_ref() {
        // The Duo cover can report an inset on the opposite side from its
        // reserved camera rectangle. Prefer the view-space obstruction once
        // available, but keep symmetric insets and cold-start hints intact.
        let (mut left, mut right) = (z.left, z.right);
        if (left > 0.) != (right > 0.) && z.divider.is_none() {
            let inset = left.max(right);
            let mut edge = [false; 2];
            for &[x, y, dx, dy] in &z.occlusions {
                if dx > 0. && dy > 0. && y + dy > 0. && y < h && (y <= 1. || y + dy >= h - 1.) {
                    edge[0] |= x.abs() <= 1. && (x + dx - inset).abs() <= 1.;
                    edge[1] |= (x + dx - w).abs() <= 1. && (w - x - inset).abs() <= 1.;
                }
            }
            if edge == [true, false] {
                (left, right) = (inset, 0.);
            }
            if edge == [false, true] {
                (left, right) = (0., inset);
            }
        }
        leading = side.max(left + 6.);
        trailing = side.max(right + 6.);
        // The 158 overlay extended only horizontally through the safe area.
        top = z.top.max(0.) + 9.;
        bottom = safe_bottom + if usable_h > 500. { 17. } else { 9. };
        if let Some([x, y, dx, dy]) = z.divider {
            if dx > dy && y > 0. && y + dy < h {
                horizontal = Some((y, y + dy));
            }
            if dx <= dy && x > 0. && x + dx < w {
                vertical = Some((x, x + dx));
            }
        }
        for &[x, y, dx, dy] in &z.occlusions {
            if x + dx <= 0. || x >= w || y + dy <= 0. || y >= h {
                continue;
            }
            if x < 0.2 * w {
                leading = leading.max(x + dx + 6.);
            } else if x + dx > 0.8 * w {
                trailing = trailing.max(w - x + 6.);
            } else if y < 48. {
                top = top.max(y + dy + 6.);
            }
        }
        pad_left = if right > 0. { side.max(left) } else { side };
        pad_right = side.max(right + 6.);
    }
    let available = w - leading - trailing;
    let half = vertical.map_or(available * 0.5, |(x, end)| {
        (x - leading).min(w - trailing - end) - 6.
    });
    let top_of_pads = (top + 52.).max(horizontal.map_or(0., |(_, y)| y + 7.));
    let room = h - bottom - top_of_pads;
    let large = s.large;
    let desired = (if large { 178.0f32 } else { 148.0 })
        .min(w * if large { 0.215 } else { 0.164 })
        .min((usable_h * if large { 0.39 } else { 0.329 }).max(100.0));
    let pads = (half - 2.0).min(desired).min(room).max(82.0);
    let floor = h - bottom;
    let zone_top = (top + 56.)
        .max(third)
        .max(horizontal.map_or(0., |(_, end)| end + 7.));
    // The throttle column starts under the toolbar. Beside a vertical fold
    // the telemetry strip sits on the left, so start under that instead.
    let column = if vertical.is_some() {
        top_of_pads.max(top + 93.)
    } else {
        top_of_pads
    };
    // 30 % more ring and travel, unless the stick surface, the half of the
    // screen or a usable throttle above the yaw bar needs the space.
    let mut stick = (pads * STICK_SCALE)
        .min(half - 2.)
        .min(floor - zone_top)
        .min(2. * (floor - column - LEVER_RISE - LEVER_TIGHT - LEVER_MIN))
        .max(82.);
    let travel = (pads * 0.93).max(94.0);
    // Rest 40 pt above the edge like 158. Sink only as far as the throttle
    // needs, never into the button row or the edge. Drop the throttle's
    // caption when even the lowest rest leaves the track short.
    let rest = |d: f32| {
        let low = floor - (d * 0.5).max(YAW_DROP);
        let high = low.min(floor - 40. - d * 0.5);
        let tight = low - LEVER_RISE - LEVER_CHROME - column + 0.01 < travel;
        let above = LEVER_RISE + if tight { LEVER_TIGHT } else { LEVER_CHROME };
        let y = (column + travel + above)
            .max(zone_top + d * 0.5)
            .clamp(high, low);
        (y, (y - above - column).min(travel).max(40.), tight)
    };
    if let Some(z) = s.regions.as_ref() {
        let (y, track, _) = rest(stick);
        let start = third.min(y - LEVER_RISE - LEVER_CHROME - track);
        for &[x, y, dx, dy] in &z.occlusions {
            if y + dy + 7. <= start || y >= h || x + dx <= 0. || x >= w {
                continue;
            }
            if x < w * 0.21 {
                pad_left = pad_left.max(x + dx + 6.);
            }
            if x + dx > w * 0.79 {
                pad_right = pad_right.max(w - x + 6.);
            }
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
    let (rest_y, throttle, tight) = rest(stick);
    Layout {
        leading,
        trailing,
        top,
        bottom,
        compact: available < 606.0 || half < 282.0,
        slim: available < 463.0 || half < 208.0,
        pads,
        stick,
        throttle,
        tight,
        yaw,
        rest: rest_x,
        rest_y,
        pad_left,
        pad_right,
        vertical,
        horizontal,
        stick_start: third,
    }
}

/// Fixed touch surface; the visual stick follows the thumb.
fn stick_zone(lay: &Layout, w: f32, h: f32, left: bool) -> R {
    let half = w * 0.5;
    let y = (lay.top + 56.0)
        .max(lay.stick_start)
        .max(lay.horizontal.map_or(0., |(_, end)| end + 7.));
    let (x, end) = if left {
        (
            lay.pad_left,
            lay.vertical.map_or(half, |(x, _)| half.min(x - 6.)),
        )
    } else {
        (
            lay.vertical.map_or(half, |(_, x)| half.max(x + 6.)),
            w - lay.pad_right,
        )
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

/// Deflection and knob offset for a floating grip at `start`. Away from the
/// edges this is `stick_response`. A grip closer to the outer or bottom edge
/// than the travel gets that direction compressed into the room there is, so
/// full deflection stays reachable and the knob stays on the glass. The
/// other directions keep the fine travel, and the grip itself is neutral.
pub(super) fn stick_input(
    start: Vec2,
    p: Vec2,
    d: f32,
    zone: [f32; 4],
    size: Vec2,
) -> (Vec2, Vec2) {
    let range = (d * 0.355).max(1.0);
    let left = zone[0] + zone[2] * 0.5 < size.x * 0.5;
    // Side margins are at least 18 pt outside the surface.
    let side = 14.0
        + if left {
            start.x - zone[0]
        } else {
            zone[0] + zone[2] - start.x
        };
    let down = size.y - 2.0 - start.y;
    let delta = p - start;
    let fit = |room: f32| room.max(8.0).min(range);
    let reach = Vec2::new(
        if (delta.x < 0.0) == left {
            fit(side)
        } else {
            range
        },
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

pub(super) fn yaw_response(x: f32, width: f32) -> f32 {
    let v = (x - width / 2.0) / (width * 0.36).max(1.0);
    let m = ((v.abs() - 0.08) / 0.92).clamp(0.0, 1.0);
    if v < 0.0 {
        -m
    } else {
        m
    }
}

/// Lever position in 0–1.2 with detents at dry thrust and at idle. Idle takes
/// the last 6 pt of the track whatever its length: `sky-sim` holds a stopped
/// aircraft only up to 2 %, about 1 pt on a short track, and a finger rolls
/// further than that as it lifts.
pub(super) fn power_response(y: f32, height: f32) -> f32 {
    let value = ((1.0 - y / height.max(1.0)) * 1.2).clamp(0.0, 1.2);
    if value < 0.1f32.min(7.2 / height.max(1.0)) {
        0.0
    } else if (value - 1.0).abs() < 0.058f32.min(6.0 / height.max(1.0)) {
        1.0
    } else {
        value
    }
}

/// `power_response` for a touch on the lever's surface, slack included.
pub(super) fn lever_response(y: f32, height: f32) -> f32 {
    power_response(y - LEVER_SLACK, height - 2.0 * LEVER_SLACK)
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
    /// SF "sun.max".
    Sun,
    /// SF "cloud.sun" (false) or "cloud.fog" (true).
    Cloud(bool),
    /// SF "wind".
    Wind,
    /// SF "gauge" / "gauge.with.dots.needle.50percent".
    Gauge,
    /// SF "binoculars".
    Binoculars,
    /// SF "water.waves" / "sailboat".
    Waves,
    /// SF "building.2" / "building.columns".
    Building,
    /// SF "mountain.2".
    Mountain,
    /// SF "tree" / "leaf".
    Tree,
    /// SF "fuelpump".
    Fuel,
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
        Glyph::Sun => {
            c.circle(x, y, s * 0.17, None, Some((col, lw)));
            for i in 0..8 {
                let a = i as f32 * std::f32::consts::FRAC_PI_4;
                c.line(
                    &[
                        p(0.29 * a.cos(), 0.29 * a.sin()),
                        p(0.45 * a.cos(), 0.45 * a.sin()),
                    ],
                    col,
                    lw,
                );
            }
        }
        Glyph::Cloud(fog) => {
            use std::f32::consts::PI;
            // y grows downwards: angles run clockwise from east.
            let base = if fog { 0.02 } else { 0.18 };
            if !fog {
                // Sun peeking out behind the upper right of the cloud.
                arc(
                    c,
                    x + s * 0.16,
                    y - s * 0.12,
                    s * 0.17,
                    PI * 0.95,
                    PI * 2.2,
                    col,
                    lw,
                );
            }
            arc(
                c,
                x - s * 0.2,
                y + base - s * 0.12,
                s * 0.15,
                PI * 0.5,
                PI * 1.5,
                col,
                lw,
            );
            arc(
                c,
                x - s * 0.02,
                y + base - s * 0.2,
                s * 0.2,
                PI * 1.05,
                PI * 1.95,
                col,
                lw,
            );
            arc(
                c,
                x + s * 0.2,
                y + base - s * 0.12,
                s * 0.15,
                PI * 1.5,
                PI * 2.5,
                col,
                lw,
            );
            c.line(&[p(-0.2, base + 0.03), p(0.2, base + 0.03)], col, lw);
            if fog {
                c.line(&[p(-0.38, 0.2), p(0.3, 0.2)], col, lw);
                c.line(&[p(-0.26, 0.38), p(0.38, 0.38)], col, lw);
            }
        }
        Glyph::Wind => {
            use std::f32::consts::PI;
            for (v, len) in [(-0.22f32, 0.3f32), (0.0, 0.42), (0.22, 0.22)] {
                c.line(&[p(-0.44, v), p(len - 0.1, v)], col, lw);
            }
            let r = s * 0.11;
            arc(
                c,
                x + (0.3 - 0.1) * s,
                y - 0.22 * s - r,
                r,
                PI * 0.5,
                PI * 2.2,
                col,
                lw,
            );
            arc(
                c,
                x + (0.42 - 0.1) * s,
                y + r,
                r,
                PI * -0.2,
                PI * 1.5,
                col,
                lw,
            );
        }
        Glyph::Gauge => {
            use std::f32::consts::PI;
            let (cx, cy) = p(0.0, 0.14);
            arc(c, cx, cy, s * 0.4, PI, PI * 2.0, col, lw);
            for a in [1.15f32, 1.5, 1.85] {
                let a = a * PI;
                c.circle(
                    cx + s * 0.29 * a.cos(),
                    cy + s * 0.29 * a.sin(),
                    s * 0.04,
                    Some(col),
                    None,
                );
            }
            c.line(&[(cx, cy), p(0.22, -0.12)], col, lw);
            c.circle(cx, cy, s * 0.07, Some(col), None);
        }
        Glyph::Binoculars => {
            for u in [-0.22f32, 0.22] {
                let (cx, cy) = p(u, 0.16);
                c.circle(cx, cy, s * 0.17, None, Some((col, lw)));
                c.round(
                    R::new(x + (u - 0.1) * s, y - 0.34 * s, s * 0.2, s * 0.36),
                    s * 0.05,
                    None,
                    Some((col, lw * 0.8)),
                );
            }
            c.line(&[p(-0.1, -0.06), p(0.1, -0.06)], col, lw);
        }
        Glyph::Waves => {
            for v in [-0.16f32, 0.16] {
                let pts: Vec<_> = (0..=16)
                    .map(|i| {
                        let u = i as f32 / 16.0 - 0.5;
                        p(u * 0.92, v + 0.08 * (u * 13.0).sin())
                    })
                    .collect();
                c.line(&pts, col, lw);
            }
        }
        Glyph::Building => {
            c.line(
                &[p(-0.4, 0.4), p(-0.4, -0.12), p(-0.06, -0.12), p(-0.06, 0.4)],
                col,
                lw,
            );
            c.line(
                &[p(-0.06, 0.4), p(-0.06, -0.4), p(0.36, -0.4), p(0.36, 0.4)],
                col,
                lw,
            );
            c.line(&[p(-0.46, 0.4), p(0.44, 0.4)], col, lw);
            for (u, v) in [
                (0.08, -0.22),
                (0.22, -0.22),
                (0.08, 0.0),
                (0.22, 0.0),
                (-0.24, 0.08),
            ] {
                let (wx, wy) = p(u, v);
                c.rect(
                    R::new(wx - s * 0.04, wy - s * 0.04, s * 0.08, s * 0.08),
                    col,
                );
            }
        }
        Glyph::Mountain => c.line(
            &[
                p(-0.46, 0.34),
                p(-0.16, -0.18),
                p(0.0, 0.06),
                p(0.18, -0.36),
                p(0.46, 0.34),
                p(-0.46, 0.34),
            ],
            col,
            lw,
        ),
        Glyph::Tree => {
            c.line(
                &[p(0.0, -0.42), p(0.3, 0.12), p(-0.3, 0.12), p(0.0, -0.42)],
                col,
                lw,
            );
            c.line(&[p(0.0, 0.12), p(0.0, 0.42)], col, lw);
        }
        Glyph::Fuel => {
            c.round(
                R::new(x - s * 0.36, y - s * 0.38, s * 0.42, s * 0.78),
                s * 0.06,
                None,
                Some((col, lw)),
            );
            c.rect(R::new(x - s * 0.28, y - s * 0.28, s * 0.26, s * 0.18), col);
            c.line(
                &[
                    p(0.06, -0.1),
                    p(0.3, -0.1),
                    p(0.3, 0.3),
                    p(0.4, 0.3),
                    p(0.4, -0.22),
                    p(0.28, -0.36),
                ],
                col,
                lw * 0.8,
            );
        }
    }
}

/// `FlightScreen.stick`: outer disc, dashed ring, four ticks and the knob.
/// `d` is the ring, `grip` the pad size the knob is drawn for.
fn draw_stick(c: &Canvas, x: f32, y: f32, d: f32, grip: f32, tip: (f32, f32), alpha: f32) {
    let a = |col: Rgba| with_a(col, col[3] * alpha);
    let live = tip != (0.0, 0.0);
    c.circle(
        x,
        y,
        d * 0.5,
        Some(a(with_a(DARK, 0.42))),
        Some((a(if live { RIM_ON } else { RIM }), 1.0)),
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
    let knob = (grip * 0.38).max(44.0) * 0.5;
    let (kx, ky) = (x + tip.0, y + tip.1);
    c.circle(
        kx,
        ky,
        knob,
        Some(a(with_a(WHITE, if live { 0.44 } else { 0.20 }))),
        Some((a(MARK), 1.3)),
    );
    c.circle(kx, ky, 3.5, Some(a(MARK)), None);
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
    // 158 `scene`: the route being flown or replayed.
    if let Some((_, name, _)) = route(s.drone, s.route) {
        name
    } else if s.drone {
        "无人机"
    } else if s.cold {
        "冷启动"
    } else {
        "掠海"
    }
}

fn viewpoint(s: &Ui) -> &'static str {
    if !s.drone && s.view >= 8 {
        if let Some(&(_, name)) = stations(s.route).iter().find(|p| p.0 == s.view) {
            return name;
        }
    }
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
        // 158: 「回放」 takes over the recording; live flights cycle handling.
        let handle = if !s.live {
            "回放"
        } else if lay.slim {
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
            let act = if s.live {
                Action::Handle
            } else {
                Action::Takeover
            };
            c.hit(R::new(x, y, handle_w, TOOL), act);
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
        let station = !s.drone && s.view >= 8;
        let compact = lay.compact && !s.drone;
        let cam_glyph = if s.drone {
            Glyph::Quad
        } else if seated {
            Glyph::Viewfinder
        } else if station && !compact {
            Glyph::Binoculars
        } else {
            Glyph::Plane
        };
        let label = if station { "观景" } else { viewpoint(s) };
        let item_font = TOOL * 0.32;
        let cam_w = if lay.compact && !s.drone {
            TOOL
        } else {
            14.0 + 16.0 + 6.0 + c.measure(label, Wt::Bold, item_font) + 14.0
        };
        // 158: 仪表特写 in the cockpit, otherwise initial ↔ tracking.
        let rotate = !lay.slim && !s.drone;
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
            x = if seated {
                icon(c, x, y, Glyph::Gauge, WHITE, Action::Instruments)
            } else {
                icon(c, x, y, Glyph::Rotate, WHITE, Action::Track)
            }
            .right();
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
    glyph(
        c,
        Glyph::Eye(!s.clean),
        er.cx(),
        cy,
        TOOL * 0.45,
        with_a(WHITE, a),
    );
    c.hit(er, Action::Clean);
}

// The toolbar can fit before the centred telemetry clears the flyout.
// Decide from the measured text width, including drone and wide values.
fn strip_fits(s: &Ui, lay: &Layout, w: f32, width: f32) -> bool {
    if let Some((edge, _)) = lay.vertical {
        return !left_page(s.flyout) && lay.leading + width + 6. <= edge;
    }
    if s.flyout == 0 {
        return true;
    }
    let panel = flyout_width(lay, w);
    let side = if left_page(s.flyout) {
        lay.leading
    } else {
        lay.trailing
    };
    (w - width) * 0.5 >= side + panel + 6.
}

fn strip(c: &Canvas, s: &Ui, lay: &Layout) {
    // 158 `strip`: climb, station name, cold-start spool or Mach first.
    let mut power = false;
    let mut parts = if s.drone {
        vec![(format!("↕ {:+.1} m/s", s.climb), SEA)]
    } else if s.view >= 8 {
        vec![(viewpoint(s).to_string(), SEA)]
    } else if s.route == 16 && s.tick <= 720 {
        power = true;
        vec![
            (format!("起动  {:.1} s", s.tick as f32 / 120.), SEA),
            (format!("N1 {:.0}%", s.power), WHITE),
        ]
    } else {
        vec![(format!("M {:.2}", s.mach), SEA)]
    };
    parts.push((format!("{:.0} m/s", s.mps), WHITE));
    parts.push((format!("{:.0} m", s.agl), WHITE));
    let size = 13.0;
    let widths: Vec<f32> = parts
        .iter()
        .map(|(t, _)| c.measure(t, Wt::Mono, size))
        .collect();
    let lead = if power { 13.0 + 8.0 } else { 0.0 };
    let tw = lead + widths.iter().sum::<f32>() + 8.0 * (parts.len() - 1) as f32;
    let x = if lay.vertical.is_some() {
        lay.leading
    } else {
        c.w * 0.5 - tw * 0.5 - 13.
    };
    let r = R::new(x, lay.top + TOOL + 7.0, tw + 26.0, 34.0);
    if !strip_fits(s, lay, c.w, r.w) {
        return;
    }
    instrument(c, r, 17.0);
    let mut x = r.x + 13.0;
    if power {
        glyph(c, Glyph::Power, x + 6.5, r.cy(), 13.0, SEA);
        x += lead;
    }
    for ((t, col), tw) in parts.iter().zip(widths) {
        c.text(t, Wt::Mono, size, x, r.cy(), Al::L, *col);
        x += tw + 8.0;
    }
}

/// Where the Bug button (slim windows) and the debug panel go. With the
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

/// Returns the panel while it is open.
fn monitor(c: &mut Canvas, s: &Ui, lay: &Layout) -> Option<R> {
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

/// Opposite the stick: yaw bar at the mirrored resting centre, throttle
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
    let ph = lay.throttle + if lay.tight { LEVER_TIGHT } else { LEVER_CHROME };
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
    c.round(
        R::new(kx - 10.5, r.cy() - kh * 0.5, 21.0, kh),
        kh * 0.5,
        Some(MARK),
        None,
    );
    c.zone(r, Action::Rudder);
}

fn power(c: &mut Canvas, s: &Ui, r: R, lay: &Layout) {
    let th = lay.throttle;
    let held = s.lever.is_some();
    control(c, r, 18.0, held);
    let value = s.lever.unwrap_or(s.throttle as f32 / 100.0);
    let level = (value / 1.2).clamp(0.0, 1.0);
    // Afterburner without a hue: caption, wider and brighter column.
    let hot = value > 1.001;
    let pct = format!("{}%", (value * 100.0).round() as i32);
    c.text(&pct, Wt::Mono, 14.0, r.cx(), r.y + 7.0 + 9.0, Al::C, MARK);
    let bar = R::new(r.cx() - 29.0, r.y + LEVER_HEAD, 58.0, th);
    let bb = bar.bottom();
    c.round(
        R::new(bar.cx() - 2.0, bar.y, 4.0, th),
        2.0,
        Some(TRACK),
        None,
    );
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
    c.rect(
        R::new(bar.cx() - 13.5, bb - th * 5.0 / 6.0 - 2.0, 27.0, 2.0),
        LIT,
    );
    let (gw, gh) = if held { (37.0, 12.0) } else { (31.0, 8.0) };
    c.round(
        R::new(bar.cx() - gw * 0.5, bb - th * level - gh * 0.5, gw, gh),
        gh * 0.5,
        Some(MARK),
        None,
    );
    if !lay.tight {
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
    power(c, s, f.power, lay);
    brake(c, s, f.brake);
    gear(c, s, f.gear);
}

fn quad_sticks(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let (w, h) = (c.w, c.h);
    let d = lay.pads;
    let y = h - lay.bottom - d;
    for (i, left) in [true, false].into_iter().enumerate() {
        let x = if left {
            lay.pad_left
        } else {
            w - lay.pad_right - d
        };
        let r = R::new(x, y, d, d);
        let label = if left {
            "升降 · 转向"
        } else {
            "前后 · 平移"
        };
        let lw = c.measure(label, Wt::Bold, 12.0) + 24.0;
        let lr = R::new(r.cx() - lw * 0.5, y - 7.0 - 26.0, lw, 26.0);
        instrument(c, lr, 13.0);
        c.text(label, Wt::Bold, 12.0, lr.cx(), lr.cy(), Al::C, WHITE);
        let tip = (s.quad[i][0], s.quad[i][1]);
        draw_stick(c, r.cx(), r.cy(), d, d, tip, 1.0);
        if !s.paused {
            c.zone(r, Action::Quad(left));
        }
    }
}

fn floating_stick(c: &mut Canvas, s: &Ui, lay: &Layout) {
    let zone = stick_zone(lay, c.w, c.h, s.left);
    let d = lay.stick;
    c.zone(zone, Action::Stick(d.round() as u16));
    let (x, y, tip, alpha) = match s.stick {
        Some([ax, ay, tx, ty]) => (ax, ay, (tx, ty), 1.0),
        None => (lay.rest[usize::from(!s.left)], lay.rest_y, (0.0, 0.0), 0.78),
    };
    draw_stick(c, x, y, d, lay.pads, tip, alpha);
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
    c.text(
        &text,
        Wt::Regular,
        17.0,
        sx + 10.0 + 14.0,
        r.cy(),
        Al::L,
        WHITE,
    );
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

/// 158 `routeRows`: checked when it is the scene being flown.
fn route_rows(s: &Ui, ids: &[u8]) -> Vec<Row> {
    ids.iter()
        .filter_map(|&id| route(s.drone, id))
        .map(|(id, name, g)| check(name, g, s.route == id, Action::Route(id)))
        .collect()
}

/// Route pages open on the left, under the scene button; the rest on the right.
fn left_page(flyout: u8) -> bool {
    matches!(flyout, 1 | 8 | 9)
}

/// Title, parent page and rows of a flyout page.
/// Pages: 1 飞行场景, 2 飞行设置, 3 画质, 4 天气与反射, 5 触控布局,
/// 6 能见度, 7 观景机位, 8 机场与山海, 9 飞行演示.
fn pages(s: &Ui) -> (&'static str, Option<u8>, Vec<Row>) {
    use Action::*;
    let seated = !s.drone && s.view == 7;
    match s.flyout {
        1 => {
            let mut rows = vec![Row::Periods];
            if s.drone {
                rows.push(item("返回开始菜单", Glyph::House, Home));
                rows.extend(route_rows(s, &route_ids(true)));
            } else {
                rows.extend(route_rows(s, &SCENE_ROUTES));
                rows.push(page("机场与山海", Glyph::Mountain, "", 8));
                rows.push(page("飞行演示", Glyph::Wind, "", 9));
                rows.push(item("从头播放", Glyph::Replay, Replay));
                rows.push(item("返回开始菜单", Glyph::House, Home));
            }
            ("飞行场景", None, rows)
        }
        8 => ("机场与山海", Some(1), route_rows(s, &AIRPORT_ROUTES)),
        9 => ("飞行演示", Some(1), route_rows(s, &DEMO_ROUTES)),
        7 => {
            let mut rows = vec![item("返回跟踪视角", Glyph::Plane, Station(31))];
            rows.extend(
                stations(s.route)
                    .iter()
                    .map(|&(id, name)| check(name, Glyph::Binoculars, s.view == id, Station(id))),
            );
            ("观景机位", Some(2), rows)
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
            // 158 `.weather`: three climates, then the scene ray toggle.
            let mut rows: Vec<Row> = (0..3)
                .map(|i| {
                    let g = [Glyph::Sun, Glyph::Cloud(true), Glyph::Wind][i];
                    check(WEATHER[i], g, s.weather as usize == i, Weather(i as u8))
                })
                .collect();
            rows.push(if s.quality == 0 {
                Row::Item {
                    title: "省电模式 · 光追已关闭".into(),
                    glyph: Glyph::Rays,
                    value: String::new(),
                    checked: false,
                    page: None,
                    action: None,
                }
            } else {
                Row::Item {
                    title: "场景光追与反射".into(),
                    glyph: Glyph::Rays,
                    value: if s.rt { "已开启" } else { "已关闭" }.into(),
                    checked: s.rt,
                    page: None,
                    action: Some(RT),
                }
            });
            ("天气与反射", Some(2), rows)
        }
        6 => (
            "能见度",
            Some(2),
            (0..4)
                .map(|i| {
                    check(
                        RANGE[i],
                        Glyph::Eye(true),
                        s.range as usize == i,
                        Visibility(i as u8),
                    )
                })
                .collect(),
        ),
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
                    if s.large {
                        "标准摇杆"
                    } else {
                        "加大摇杆"
                    },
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
                    "天气与反射",
                    Glyph::Cloud(false),
                    WEATHER[(s.weather as usize).min(2)],
                    4,
                ),
                page(
                    "能见度",
                    Glyph::Cloud(true),
                    RANGE[(s.range as usize).min(3)],
                    6,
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
                // Ground stations exist only while the recording replays.
                if !s.live && !stations(s.route).is_empty() {
                    rows.push(page("地面观景机位", Glyph::Binoculars, "", 7));
                }
            }
            rows.push(item("三维地图与标注", Glyph::Map, Map));
            rows.push(item("回正视线", Glyph::Scope, Recenter));
            if seated {
                let p = s.panel;
                rows.push(item("仪表特写", Glyph::Gauge, Instruments));
                rows.push(item(
                    ["航图 7 km", "航图 3 km", "航图 15 km"][(p.range as usize).min(2)],
                    Glyph::Map,
                    Mfd(0),
                ));
                rows.push(item(
                    if p.data { "姿态仪" } else { "飞行数据" },
                    Glyph::Gauge,
                    Mfd(1),
                ));
                rows.push(item(
                    if p.tanks { "发动机" } else { "油箱分布" },
                    Glyph::Fuel,
                    Mfd(2),
                ));
            }
            if !s.drone {
                rows.push(item(
                    if s.panel.dim {
                        "仪表增亮"
                    } else {
                        "仪表调暗"
                    },
                    Glyph::Sun,
                    Mfd(3),
                ));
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
fn flyout_width(lay: &Layout, w: f32) -> f32 {
    let avail = lay
        .vertical
        .map_or(w - lay.leading - lay.trailing, |(a, b)| {
            (a - lay.leading).min(w - lay.trailing - b) - 10.
        });
    326f32.min(avail)
}

fn panel_frame(s: &Ui, lay: &Layout, w: f32, h: f32, rows: &[Row]) -> (R, R, f32) {
    let width = flyout_width(lay, w);
    let top = lay.top + TOOL + 7.0;
    let max_h = 136f32.max(568f32.min(lay.horizontal.map_or(h, |(a, _)| a) - top - lay.bottom));
    let content = rows.iter().map(row_height).sum::<f32>() + 5.0 * (rows.len().max(1) - 1) as f32;
    let chrome = 3.0 + TOOL + 7.0 + 11.0;
    let vh = content.min(max_h - chrome).max(0.0);
    let x = if left_page(s.flyout) {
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
    icon(
        c,
        pr.right() - 10.0 - TOOL,
        hy,
        Glyph::Close,
        WHITE,
        Action::Flyout(0),
    );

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
        if r.cy() >= view.y + 7.0 && r.cy() <= view.bottom() - 7.0 {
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
        let panel = monitor(c, s, &lay);
        if s.finished {
            let lw = c.measure("重新开始", Wt::Bold, TOOL * 0.32);
            let rw = 14.0 + 16.0 + 6.0 + lw + 14.0;
            let r = reset_frame(s, &lay, w, h, rw, panel);
            instrument(c, r, 22.0);
            glyph(c, Glyph::Replay, r.x + 22.0, r.cy(), 16.0, WHITE);
            c.text(
                "重新开始",
                Wt::Bold,
                TOOL * 0.32,
                r.x + 36.0,
                r.cy(),
                Al::L,
                WHITE,
            );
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

#[cfg(test)]
#[test]
fn apple_hit_regions() {
    // Touch surfaces sit under buttons by design; buttons must not overlap.
    let surface = |a: &Hit, w: usize, h: usize| {
        matches!(a.action, Action::Stick(_) | Action::Panel)
            || (a.w >= w as f32 * 0.9 && a.h >= h as f32 * 0.9)
    };
    let mut states = vec![];
    for mode in 0..=2 {
        states.push(Ui {
            mode,
            count: 20,
            ..Ui::default()
        });
    }
    for (drone, left, large, debug, finished) in [
        (false, true, false, true, true),
        (false, false, true, false, false),
        (false, true, true, true, true),
        (false, false, true, true, true),
        (true, false, false, true, false),
        (true, false, true, false, false),
    ] {
        states.push(Ui {
            mode: 2,
            drone,
            left,
            large,
            debug,
            finished,
            ..Ui::default()
        });
    }
    for flyout in 1..=9 {
        for drone in [false, true] {
            states.push(Ui {
                mode: 2,
                flyout,
                drone,
                scroll: 40.0,
                ..Ui::default()
            });
        }
        // Replay of 滨海城区 from the cockpit: stations and panel rows.
        states.push(Ui {
            mode: 2,
            flyout,
            route: 14,
            view: 7,
            scroll: 40.0,
            ..Ui::default()
        });
    }
    // Live and replay toolbars, cockpit and a ground station.
    for (live, view) in [(true, 7), (false, 7), (false, 30), (true, 1)] {
        states.push(Ui {
            mode: 2,
            route: 14,
            live,
            view,
            ..Ui::default()
        });
    }
    states.push(Ui {
        mode: 2,
        loading: true,
        ..Ui::default()
    });
    states.push(Ui {
        mode: 2,
        clean: true,
        ..Ui::default()
    });
    for (w, h) in [
        (667, 375),
        (678, 466),
        (720, 375),
        (720, 420),
        (812, 375),
        (1280, 800),
    ] {
        for state in &states {
            let (px, hits) = paint(state, w, h, 1.);
            assert_eq!(px.len(), 4 * w * h);
            for (i, a) in hits.iter().enumerate() {
                if surface(a, w, h) {
                    continue;
                }
                for b in hits[..i].iter().filter(|b| !surface(*b, w, h)) {
                    let x = (a.x + a.w).min(b.x + b.w) - a.x.max(b.x);
                    let y = (a.y + a.h).min(b.y + b.h) - a.y.max(b.y);
                    assert!(
                        x < 0.01 || y < 0.01,
                        "{w}x{h} mode {} flyout {}: {:?} vs {:?}, overlap {x}, {y}",
                        state.mode,
                        state.flyout,
                        a.action,
                        b.action
                    );
                }
            }
            if state.mode == 0 && !state.loading {
                let ids: Vec<_> = hits
                    .iter()
                    .filter_map(|hit| match hit.action {
                        Action::Aircraft(id) => Some(id),
                        _ => None,
                    })
                    .collect();
                assert_eq!(
                    ids,
                    if cfg!(any()) {
                        vec![0, 1, 2]
                    } else {
                        vec![0, 2]
                    }
                );
            }
            if state.mode == 2 && !state.loading {
                // Buttons are pushed after the stick surface so they win.
                let stick = hits
                    .iter()
                    .position(|h| matches!(h.action, Action::Stick(_)));
                if let Some(z) = stick {
                    assert!(hits[..z].is_empty(), "{w}x{h}: stick under nothing");
                }
                let pause = hits.iter().any(|h| h.action == Action::Pause);
                assert_eq!(pause, !state.clean && state.flyout == 0);
                assert!(hits.iter().any(|h| h.action == Action::Clean) || state.flyout != 0);
            }
        }
    }
}

/// Numbers from TouchControls.swift (Build 158/159) for a landscape phone.
#[cfg(test)]
#[test]
fn legacy_sensor_and_fold_layout() {
    let mut s = Ui {
        mode: 2,
        regions: Some(super::FlightRegions {
            left: 84.,
            right: 0.,
            top: 0.,
            bottom: 34.,
            occlusions: vec![[0., 0., 85., 48.]],
            divider: Some([335., 0., 8., 466.]),
        }),
        ..Ui::default()
    };
    let l = layout(&s, 678., 466.);
    assert_eq!(
        (l.leading, l.trailing, l.pad_left, l.pad_right),
        (91., 18., 18., 18.)
    );
    assert!(stick_zone(&l, 678., 466., true).right() < 335.);
    assert!(stick_zone(&l, 678., 466., false).x > 343.);
    assert!(flyout_width(&l, 678.) + l.leading < 335.);
    assert_eq!((l.top, l.bottom), (9., 43.));
    assert!((stick_zone(&l, 678., 466., true).y - 144.).abs() < 0.001);
    for x in [300., 375.] {
        s.regions.as_mut().unwrap().divider = Some([x, 0., 8., 466.]);
        let lay = layout(&s, 678., 466.);
        let left = stick_zone(&lay, 678., 466., true);
        let right = stick_zone(&lay, 678., 466., false);
        assert!(left.right() <= 339. && right.x >= 339.);
        assert!(left.bottom() <= 423. && right.bottom() <= 423.);
    }
    s.regions = Some(super::FlightRegions {
        divider: Some([0., 330., 951., 9.]),
        occlusions: vec![[900., 530., 51., 110.]],
        ..Default::default()
    });
    let l = layout(&s, 951., 669.);
    assert_eq!((l.top, l.bottom, l.pad_right), (9., 17., 57.));
    assert!(stick_zone(&l, 951., 669., true).y > 339.);
    assert!(panel_frame(&s, &l, 951., 669., &[]).0.bottom() < 330.);
}

#[test]
fn cover_camera_in_view_coordinates() {
    let mut s = Ui {
        mode: 2,
        regions: Some(super::FlightRegions {
            right: 84.,
            bottom: 34.,
            ..Default::default()
        }),
        ..Ui::default()
    };
    let positions = |u: &Ui| {
        let l = layout(u, 678., 466.);
        (l.leading, l.trailing, l.pad_left, l.pad_right)
    };
    assert_eq!(positions(&s), (18., 90., 18., 90.)); // no sensor data yet
    s.regions.as_mut().unwrap().occlusions = vec![[29.33, 29.33, 37., 37.], [0., 0., 84., 82.]];
    assert_eq!(positions(&s), (90., 18., 18., 18.)); // actual Duo cover in landscape
    s.regions.as_mut().unwrap().left = 84.;
    assert_eq!(positions(&s), (90., 90., 84., 90.)); // ordinary symmetric insets
    let region = s.regions.as_mut().unwrap();
    region.right = 0.;
    region.occlusions = vec![[594., 384., 84., 82.]];
    assert_eq!(positions(&s), (18., 90., 18., 90.)); // opposite rotation
}

#[test]
fn legacy_touch_layout() {
    let lay = layout(&Ui::default(), 667.0, 375.0);
    assert!(lay.compact && !lay.slim);
    assert!((lay.pads - 667.0 * 0.164).abs() < 0.01);
    assert!((lay.throttle - lay.pads * 0.93).abs() < 0.01);
    let big = layout(
        &Ui {
            large: true,
            ..Ui::default()
        },
        1280.0,
        800.0,
    );
    assert!(!big.compact);
    assert_eq!(big.pads, 178.0);

    // Detent at 100 %, full travel 120 %.
    assert_eq!(power_response(100.0 - 100.0 / 1.2, 100.0), 1.0);
    assert_eq!(power_response(0.0, 100.0), 1.2);
    assert_eq!(power_response(100.0, 100.0), 0.0);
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
    // Dead zone and full deflection.
    assert_eq!(stick_response(2.0, 1.0, 120.0), (0.0, 0.0));
    let (x, y) = stick_response(0.0, 120.0 * 0.355, 120.0);
    assert!(x.abs() < 1e-6 && (y - 1.0).abs() < 1e-5);
    assert_eq!(yaw_response(50.0, 100.0), 0.0);
    assert!((yaw_response(100.0, 100.0) - 1.0).abs() < 1e-6);
    assert!((yaw_response(0.0, 100.0) + 1.0).abs() < 1e-6);
    // Third period shows 暮光; the enum stays Sunset.
    assert_eq!(PERIODS, ["白天", "黄昏", "暮光", "夜晚"]);
}

/// 158 「天气与反射」 and 「能见度」 pages: same options, order and values;
/// every live row is reachable and maps to a real action.
#[cfg(test)]
#[test]
fn telemetry_flyout_clearance() {
    for flyout in 0..=6 {
        let s = Ui {
            mode: 2,
            flyout,
            ..Ui::default()
        };
        for (w, h) in [(667., 375.), (720., 420.), (960., 676.), (1280., 800.)] {
            let lay = layout(&s, w, h);
            for width in [182., 246., 320.] {
                let visible = strip_fits(&s, &lay, w, width);
                if flyout == 0 || w >= 1280. {
                    assert!(visible);
                } else {
                    let (r, _, _) = panel_frame(&s, &lay, w, h, &pages(&s).2);
                    assert_eq!(
                        visible,
                        r.right() + 6. <= (w - width) * 0.5 || (w + width) * 0.5 + 6. <= r.x
                    );
                    if w <= 720. {
                        assert!(!visible);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
#[test]
fn legacy_weather_menu() {
    let title = |r: &Row| match r {
        Row::Item { title, .. } => title.clone(),
        Row::Periods => "时段".into(),
    };
    for drone in [false, true] {
        let s = Ui {
            mode: 2,
            flyout: 2,
            drone,
            weather: 1,
            range: 3,
            quality: 1,
            rt: true,
            ..Ui::default()
        };
        let (name, parent, rows) = pages(&s);
        assert_eq!((name, parent), ("飞行设置", None));
        let names: Vec<_> = rows.iter().map(title).collect();
        assert_eq!(names[..4], ["时段", "画质", "天气与反射", "能见度"]);
        for (row, to, shown) in [(&rows[2], 4, "海雾"), (&rows[3], 6, "3.5 公里")] {
            let Row::Item { page, value, .. } = row else {
                panic!()
            };
            assert_eq!((*page, value.as_str()), (Some(to), shown));
        }
        // Nothing in settings is a dead row.
        assert!(rows.iter().all(|r| match r {
            Row::Item { page, action, .. } => page.is_some() || action.is_some(),
            Row::Periods => true,
        }));
    }
    for (quality, rt) in [(1, true), (1, false), (0, false)] {
        for weather in 0..3u8 {
            let s = Ui {
                mode: 2,
                flyout: 4,
                weather,
                quality,
                rt,
                ..Ui::default()
            };
            let (name, parent, rows) = pages(&s);
            assert_eq!((name, parent), ("天气与反射", Some(2)));
            assert_eq!(rows.len(), 4);
            for (i, row) in rows[..3].iter().enumerate() {
                let Row::Item {
                    title,
                    checked,
                    action,
                    ..
                } = row
                else {
                    panic!()
                };
                assert_eq!(title.as_str(), WEATHER[i]);
                assert_eq!(*checked, i == weather as usize);
                assert_eq!(*action, Some(Action::Weather(i as u8)));
            }
            let Row::Item {
                title,
                value,
                checked,
                action,
                ..
            } = &rows[3]
            else {
                panic!()
            };
            let want = match (quality, rt) {
                (0, _) => ("省电模式 · 光追已关闭", "", false, None),
                (_, true) => ("场景光追与反射", "已开启", true, Some(Action::RT)),
                _ => ("场景光追与反射", "已关闭", false, Some(Action::RT)),
            };
            assert_eq!((title.as_str(), value.as_str(), *checked, *action), want);
        }
    }
    for range in 0..4u8 {
        let s = Ui {
            mode: 2,
            flyout: 6,
            range,
            ..Ui::default()
        };
        let (name, parent, rows) = pages(&s);
        assert_eq!((name, parent), ("能见度", Some(2)));
        assert_eq!(rows.len(), 4);
        for (i, row) in rows.iter().enumerate() {
            let Row::Item {
                title,
                checked,
                action,
                ..
            } = row
            else {
                panic!()
            };
            assert_eq!(title.as_str(), RANGE[i]);
            assert_eq!(*checked, i == range as usize);
            assert_eq!(*action, Some(Action::Visibility(i as u8)));
        }
    }
    // Every option is touchable, including the 720×420 minimum Mac window.
    for (w, h) in [(667, 375), (720, 420), (1280, 800)] {
        for (flyout, want) in [
            (
                4,
                (0..3)
                    .map(Action::Weather)
                    .chain([Action::RT])
                    .collect::<Vec<_>>(),
            ),
            (6, (0..4).map(Action::Visibility).collect()),
            (2, vec![Action::Flyout(4), Action::Flyout(6)]),
        ] {
            let s = Ui {
                mode: 2,
                flyout,
                quality: 1,
                rt: true,
                ..Ui::default()
            };
            let (_, hits) = paint(&s, w, h, 1.);
            for a in want {
                assert!(
                    hits.iter().any(|h| h.action == a),
                    "{w}x{h} flyout {flyout}: {a:?}"
                );
            }
        }
    }
}

#[cfg(test)]
fn row_title(r: &Row) -> String {
    match r {
        Row::Item { title, .. } => title.clone(),
        Row::Periods => "时段".into(),
    }
}

/// Actions a page offers: header, periods, sub-pages and rows.
#[cfg(test)]
fn page_actions(s: &Ui) -> Vec<Action> {
    let (_, parent, rows) = pages(s);
    let mut want = vec![Action::Flyout(0)];
    want.extend(parent.map(Action::Flyout));
    for r in &rows {
        match r {
            Row::Periods => want.extend((0..4).map(Action::Period)),
            Row::Item { page: Some(p), .. } => want.push(Action::Flyout(*p)),
            Row::Item {
                action: Some(a), ..
            } => want.push(*a),
            Row::Item { .. } => {}
        }
    }
    want
}

/// 158 飞行场景, 机场与山海, 飞行演示, 观景机位 and the cockpit rows of 飞行设置.
#[cfg(test)]
#[test]
fn legacy_route_menus() {
    use Action::*;
    let titles = |s: &Ui| pages(s).2.iter().map(row_title).collect::<Vec<_>>();
    let s = Ui {
        mode: 2,
        flyout: 1,
        route: 1,
        ..Ui::default()
    };
    assert_eq!(
        titles(&s),
        [
            "时段",
            "滨海城区",
            "掠海",
            "南部海湾",
            "冷启动",
            "机场与山海",
            "飞行演示",
            "从头播放",
            "返回开始菜单"
        ]
    );
    let acts = page_actions(&s);
    for a in [
        Route(14),
        Route(1),
        Route(15),
        Route(16),
        Flyout(8),
        Flyout(9),
        Replay,
        Home,
    ] {
        assert!(acts.contains(&a), "{a:?}");
    }
    // Only the scene being flown is checked.
    let checked: Vec<_> = pages(&s)
        .2
        .iter()
        .filter_map(|r| match r {
            Row::Item {
                checked: true,
                action,
                ..
            } => *action,
            _ => None,
        })
        .collect();
    assert_eq!(checked, [Route(1)]);
    let s8 = Ui {
        flyout: 8,
        ..s.clone()
    };
    assert_eq!(pages(&s8).0, "机场与山海");
    assert_eq!(pages(&s8).1, Some(1));
    assert_eq!(
        titles(&s8),
        ["跑道起飞", "进近着陆", "航站楼", "高山湖", "林海", "海岸线"]
    );
    let s9 = Ui {
        flyout: 9,
        ..s.clone()
    };
    assert_eq!((pages(&s9).0, pages(&s9).1), ("飞行演示", Some(1)));
    assert_eq!(
        titles(&s9),
        ["爬升", "穿云", "跨音速", "翼尖涡流", "幕墙飞越"]
    );
    // All 15 jet scenes and 10 drone scenes are offered once.
    let mut jets: Vec<_> = [1, 8, 9]
        .into_iter()
        .flat_map(|flyout| {
            page_actions(&Ui {
                flyout,
                ..s.clone()
            })
        })
        .filter_map(|a| match a {
            Route(id) => Some(id),
            _ => None,
        })
        .collect();
    jets.sort();
    let mut all: Vec<_> = ROUTES.iter().map(|r| r.0).collect();
    all.sort();
    assert_eq!(jets, all);
    let d = Ui {
        mode: 2,
        flyout: 1,
        drone: true,
        live: true,
        route: 14,
        ..Ui::default()
    };
    assert_eq!(
        titles(&d),
        [
            "时段",
            "返回开始菜单",
            "中央公园",
            "掠海",
            "冷启动",
            "南部海湾",
            "机场跑道",
            "航站楼",
            "海岸线",
            "林海",
            "高山湖",
            "云层上空"
        ]
    );
    assert_eq!(route_ids(true).len(), 10);
    assert_eq!(scene_name(&d), "中央公园");
    assert_eq!(
        scene_name(&Ui {
            drone: true,
            ..Ui::default()
        }),
        "无人机"
    );
    assert_eq!(
        scene_name(&Ui {
            route: 16,
            ..Ui::default()
        }),
        "冷启动"
    );

    // 地面观景机位 only during a replay of a scene that has stations.
    for (route, live, want) in [
        (15, false, true),
        (15, true, false),
        (1, false, false),
        (19, false, true),
    ] {
        let st = Ui {
            mode: 2,
            flyout: 2,
            route,
            live,
            ..Ui::default()
        };
        assert_eq!(
            page_actions(&st).contains(&Flyout(7)),
            want,
            "{route} {live}"
        );
    }
    let st = Ui {
        mode: 2,
        flyout: 7,
        route: 14,
        view: 30,
        ..Ui::default()
    };
    let (name, parent, rows) = pages(&st);
    assert_eq!((name, parent, rows.len()), ("观景机位", Some(2), 29));
    assert_eq!(row_title(&rows[0]), "返回跟踪视角");
    assert!(page_actions(&st).contains(&Station(31)));
    assert_eq!(viewpoint(&st), "体育场");
    assert!(matches!(
        &rows[3],
        Row::Item {
            checked: true,
            action: Some(Station(30)),
            ..
        }
    ));

    // Cockpit: 仪表特写, chart range, data, tanks and the dimmer.
    let mut seat = Ui {
        mode: 2,
        flyout: 2,
        view: 7,
        live: true,
        ..Ui::default()
    };
    let t = titles(&seat);
    for want in ["仪表特写", "航图 7 km", "飞行数据", "油箱分布", "仪表调暗"] {
        assert!(t.iter().any(|x| x == want), "{want}");
    }
    for a in [Instruments, Mfd(0), Mfd(1), Mfd(2), Mfd(3)] {
        assert!(page_actions(&seat).contains(&a));
    }
    seat.panel.select(0);
    seat.panel.select(1);
    seat.panel.select(2);
    seat.panel.select(3);
    let t = titles(&seat);
    for want in ["航图 3 km", "姿态仪", "发动机", "仪表增亮"] {
        assert!(t.iter().any(|x| x == want), "{want}");
    }
    // Outside the cockpit only the dimmer stays; drones have none.
    let out = Ui {
        view: 1,
        ..seat.clone()
    };
    assert!(!page_actions(&out).contains(&Mfd(0)) && page_actions(&out).contains(&Mfd(3)));
    let quad = Ui {
        drone: true,
        view: 7,
        ..seat.clone()
    };
    assert!(!page_actions(&quad)
        .iter()
        .any(|a| matches!(a, Mfd(_) | Instruments)));
}

/// Every action of every menu page is touchable, scrolling where needed, on
/// phones, the Duo inner screen with and without a fold, and the 720×420
/// minimum Mac window. Rows stay inside the panel.
#[cfg(test)]
#[test]
fn every_menu_row_is_reachable() {
    let mut states = vec![];
    for flyout in 1..=9u8 {
        for (drone, live, route, view) in [
            (false, false, 14, 7),
            (false, true, 1, 0),
            (false, false, 19, 30),
            (false, false, 16, 1),
            (true, true, 14, 1),
        ] {
            if drone && matches!(flyout, 5 | 7 | 8 | 9) {
                continue; // not offered to the drone
            }
            states.push(Ui {
                mode: 2,
                flyout,
                drone,
                live,
                route,
                view,
                quality: 1,
                rt: true,
                ..Ui::default()
            });
        }
    }
    let fold = |divider: [f32; 4]| super::FlightRegions {
        left: 84.,
        bottom: 34.,
        occlusions: vec![[0., 0., 85., 48.]],
        divider: Some(divider),
        ..Default::default()
    };
    let sizes: [(usize, usize, Option<super::FlightRegions>); 8] = [
        (667, 375, None),
        (720, 420, None),
        (678, 466, None),
        (812, 375, None),
        (951, 669, None),
        (1280, 800, None),
        (678, 466, Some(fold([335., 0., 8., 466.]))),
        (
            951,
            669,
            Some(super::FlightRegions {
                divider: Some([0., 330., 951., 9.]),
                ..Default::default()
            }),
        ),
    ];
    for (w, h, regions) in sizes {
        for base in &states {
            let base = Ui {
                regions: regions.clone(),
                ..base.clone()
            };
            let max = flyout_overflow(&base, w as f32, h as f32);
            let lay = layout(&base, w as f32, h as f32);
            let (pr, view, _) = panel_frame(&base, &lay, w as f32, h as f32, &pages(&base).2);
            assert!(
                view.h >= 48.0,
                "{w}x{h} flyout {}: viewport {}",
                base.flyout,
                view.h
            );
            assert!(pr.x >= 0. && pr.right() <= w as f32 && pr.bottom() <= h as f32);
            let mut found = vec![];
            let mut scroll = 0.0f32;
            loop {
                let s = Ui {
                    scroll,
                    ..base.clone()
                };
                let (_, hits) = paint(&s, w, h, 1.);
                for hit in &hits {
                    let full = hit.w >= w as f32 * 0.9 && hit.h >= h as f32 * 0.9;
                    if !full {
                        assert!(
                            hit.x >= pr.x - 0.01
                                && hit.y >= pr.y - 0.01
                                && hit.x + hit.w <= pr.right() + 0.01
                                && hit.y + hit.h <= pr.bottom() + 0.01,
                            "{w}x{h} flyout {}: {:?} outside the panel",
                            base.flyout,
                            hit.action
                        );
                    }
                    found.push(hit.action);
                }
                if scroll >= max {
                    break;
                }
                scroll = (scroll + 24.0).min(max);
            }
            for a in page_actions(&base) {
                assert!(
                    found.contains(&a),
                    "{w}x{h} {:?} flyout {} drone {}: {a:?} unreachable",
                    base.regions.as_ref().map(|r| r.divider),
                    base.flyout,
                    base.drone
                );
            }
        }
    }
}

/// 158 toolbar: 「回放」 takes over, live flights cycle handling; the cockpit
/// shows 仪表特写 where the tracking toggle was.
#[cfg(test)]
#[test]
fn replay_and_cockpit_toolbar() {
    use Action::*;
    for (w, h) in [(667, 375), (720, 420), (951, 669), (1280, 800)] {
        for (drone, live, view) in [
            (false, false, 0),
            (false, true, 0),
            (false, true, 7),
            (false, false, 7),
            (false, false, 30),
            (true, true, 1),
        ] {
            let s = Ui {
                mode: 2,
                drone,
                live,
                view,
                route: 14,
                ..Ui::default()
            };
            let (_, hits) = paint(&s, w, h, 1.);
            let has = |a: Action| hits.iter().any(|h| h.action == a);
            assert_eq!(has(Takeover), !drone && !live, "{w}x{h} {live}");
            assert_eq!(has(Handle), !drone && live, "{w}x{h} {live}");
            let slim = layout(&s, w as f32, h as f32).slim;
            assert_eq!(has(Instruments), !drone && !slim && view == 7);
            assert_eq!(has(Track), !drone && !slim && view != 7);
            assert!(has(View) && has(Flyout(1)) && has(Flyout(2)));
        }
    }
}

/// Render the real touch overlay independently of MetalFX, with stable hit metadata.
#[cfg(test)]
#[test]
#[ignore = "set SKYARC_HUD_OUT to an empty capture directory"]
fn capture_legacy_hud() {
    use std::io::Write;
    let out = std::path::PathBuf::from(std::env::var_os("SKYARC_HUD_OUT").unwrap());
    std::fs::create_dir_all(&out).unwrap();
    // H11 天气与反射 (海雾), H12 能见度 (3.5 公里), H13 720×420 minimum
    // Mac window with the settings menu open on the new rows.
    // H14 飞行场景 (滨海城区 replay), H15 观景机位, H16 cockpit settings,
    // H17 机场与山海, all at the 667×375 phone size like H01.
    for i in 1..=17 {
        let (w, h, scale) = match i {
            8 | 9 => (2853, 2007, 3.),
            10 => (1280, 800, 1.),
            13 => (1440, 840, 2.),
            _ => (1334, 750, 2.),
        };
        let mut s = Ui {
            mode: 2,
            quality: 1,
            rt: true,
            mps: 208.,
            mach: 0.62,
            throttle: 91,
            left: i == 2,
            large: i == 2,
            drone: i == 3,
            agl: if i == 3 { 34. } else { 395. },
            paused: i == 4,
            debug: i == 4,
            fps: 45,
            flyout: if i == 5 || i == 6 { 2 } else { 0 },
            loading: i == 7,
            finished: i == 9,
            live: !matches!(i, 14 | 15 | 17),
            ..Ui::default()
        };
        match i {
            11 => {
                s.flyout = 4;
                s.weather = 1;
            }
            12 => {
                s.flyout = 6;
                s.range = 3;
            }
            13 => {
                s.flyout = 2;
                s.weather = 2;
                s.range = 1;
            }
            14 => {
                s.flyout = 1;
                s.route = 14;
            }
            15 => {
                s.flyout = 7;
                s.route = 14;
                s.view = 30;
            }
            16 => {
                s.flyout = 2;
                s.route = 1;
                s.view = 7;
                s.live = true;
            }
            17 => {
                s.flyout = 8;
                s.route = 18;
            }
            _ => {}
        }
        if i == 6 {
            s.scroll = flyout_overflow(&s, w as f32 / scale, h as f32 / scale);
        }
        let (mut img, hits) = paint(&s, w, h, scale);
        let mut file = std::fs::File::create(out.join(format!("H{i:02}.txt"))).unwrap();
        for h in hits {
            writeln!(file, "{:?} {} {} {} {}", h.action, h.x, h.y, h.w, h.h).unwrap();
        }
        assert!(img.chunks_exact(4).any(|p| p[3] > 0));
        for p in img.chunks_exact_mut(4) {
            p.swap(0, 2);
            let a = u32::from(p[3]);
            if a > 0 {
                for k in &mut p[..3] {
                    *k = ((u32::from(*k) * 255 + a / 2) / a).min(255) as u8;
                }
            }
        }
        let mut enc = png::Encoder::new(
            std::fs::File::create(out.join(format!("H{i:02}.png"))).unwrap(),
            w as u32,
            h as u32,
        );
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        enc.write_header().unwrap().write_image_data(&img).unwrap();
    }
}

#[cfg(test)]
fn apart(a: R, b: R) -> bool {
    a.right() <= b.x + 0.01
        || b.right() <= a.x + 0.01
        || a.bottom() <= b.y + 0.01
        || b.bottom() <= a.y + 0.01
}

#[cfg(test)]
fn duo_regions() -> Vec<(f32, f32, Option<super::FlightRegions>)> {
    let zone = |left: f32, right: f32, occlusions: Vec<[f32; 4]>, divider| {
        Some(super::FlightRegions {
            left,
            right,
            bottom: 34.,
            occlusions,
            divider,
            ..Default::default()
        })
    };
    let fold = |x: f32| Some([x, 0., 8., 466.]);
    let camera = vec![[0., 0., 85., 48.]];
    vec![
        (667., 375., None),
        (678., 466., None),
        (720., 375., None),
        (720., 420., None),
        (812., 375., None),
        (951., 669., None),
        (1280., 800., None),
        // Cover: camera inset on either side.
        (678., 466., zone(0., 84., vec![], None)),
        (678., 466., zone(0., 84., vec![[0., 0., 84., 82.]], None)),
        (
            678.,
            466.,
            zone(84., 0., vec![[594., 384., 84., 82.]], None),
        ),
        // Inner: flat, book fold and tabletop, one with a low obstruction.
        (678., 466., zone(84., 0., camera.clone(), fold(335.))),
        (678., 466., zone(84., 0., camera.clone(), fold(300.))),
        (678., 466., zone(84., 0., camera, fold(375.))),
        (951., 669., zone(0., 0., vec![], Some([0., 330., 951., 9.]))),
        (
            951.,
            669.,
            zone(
                0.,
                0.,
                vec![[900., 530., 51., 110.]],
                Some([0., 330., 951., 9.]),
            ),
        ),
    ]
}

/// Ring and travel are 1.3 times the 158 pad at every ordinary size; yaw
/// rests at the stick's mirror image with the throttle above it.
#[cfg(test)]
#[test]
fn stick_scale_and_mirrored_yaw() {
    for (w, h, regions) in duo_regions() {
        for (left, large) in [(false, false), (false, true), (true, false), (true, true)] {
            let s = Ui {
                mode: 2,
                left,
                large,
                regions: regions.clone(),
                ..Ui::default()
            };
            let lay = layout(&s, w, h);
            let at = format!(
                "{w}x{h} left {left} large {large} {:?}",
                regions.as_ref().map(|r| r.divider)
            );
            assert!(
                (lay.stick - lay.pads * 1.3).abs() < 0.01,
                "{at}: {} vs {}",
                lay.stick,
                lay.pads
            );
            let off_centre = regions
                .as_ref()
                .and_then(|r| r.divider)
                .is_some_and(|d| d[0] == 300. || d[0] == 375.);
            if !off_centre {
                assert!(
                    (lay.rest[0] + lay.rest[1] - w).abs() < 0.01,
                    "{at}: {:?}",
                    lay.rest
                );
            }
            let f = hand_frames(&lay, w, h, left);
            let stick = lay.rest[usize::from(!left)];
            assert!((f.yaw.cx() - lay.rest[usize::from(left)]).abs() < 0.01);
            assert_eq!(f.yaw.cy(), lay.rest_y);
            assert!(f.yaw.w > f.yaw.h * 2.);
            assert!((f.power.cx() - f.yaw.cx()).abs() < 0.01);
            assert!(f.power.bottom() <= f.yaw.y - GAP + 0.01);
            assert!(lay.throttle >= LEVER_MIN, "{at}: throttle {}", lay.throttle);
            if !large && lay.horizontal.is_none() {
                // Standard size loses nothing against the 158 track.
                assert!(
                    (lay.throttle - (lay.pads * 0.93).max(94.)).abs() < 0.01 && !lay.tight,
                    "{at}"
                );
            }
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
                assert!(
                    r.x >= lay.pad_left - 0.01 && r.right() <= w - lay.pad_right + 0.01,
                    "{at}: {i}"
                );
                assert!(
                    r.y >= lay.top + TOOL && r.bottom() <= h - lay.bottom + 0.01,
                    "{at}: {i}"
                );
                if let Some([x, y, dx, dy]) = regions.as_ref().and_then(|r| r.divider) {
                    assert!(apart(*r, R::new(x, y, dx, dy)), "{at}: {i} on the fold");
                }
                for (j, q) in all[..i].iter().enumerate() {
                    assert!(apart(*r, *q), "{at}: {i} over {j}");
                }
            }
            // The resting ring lies inside its own touch surface.
            let zone = stick_zone(&lay, w, h, left);
            assert!(
                ring.x >= zone.x - 0.01 && ring.right() <= zone.right() + 0.01,
                "{at}"
            );
            assert!(
                ring.y >= zone.y - 0.01 && ring.bottom() <= zone.bottom() + 0.01,
                "{at}"
            );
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
            let s = Ui {
                mode: 2,
                left,
                large,
                ..Ui::default()
            };
            let lay = layout(&s, w, h);
            assert!(lay.stick >= 82. && lay.stick <= lay.pads * 1.3 + 0.01);
            let f = hand_frames(&lay, w, h, left);
            let stick = lay.rest[usize::from(!left)];
            let d = lay.stick;
            let ring = R::new(stick - d * 0.5, lay.rest_y - d * 0.5, d, d);
            let all = [ring, f.yaw, f.power, f.brake, f.gear];
            for (i, r) in all.iter().enumerate() {
                assert!(r.x >= -0.01 && r.right() <= w + 0.01, "{w}x{h} {i}");
                assert!(
                    r.y >= lay.top + TOOL && r.bottom() <= h - lay.bottom + 0.01,
                    "{w}x{h} {i}"
                );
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
        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui {
                mode: 2,
                left,
                large,
                debug: true,
                finished: true,
                regions: regions.clone(),
                ..Ui::default()
            };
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
            assert_eq!(
                touch(stick, lay.rest_y).action,
                Action::Stick(lay.stick.round() as u16)
            );
            let f = hand_frames(&lay, w, h, left);
            // Full yaw both ways without leaving the bar, neutral between.
            for (side, want) in [(-1f32, -1f32), (0., 0.), (1., 1.)] {
                let x = hand + side * f.yaw.w * 0.36;
                let t = touch(x, lay.rest_y);
                assert_eq!(t.action, Action::Rudder);
                assert!((yaw_response(x - t.x, t.w) - want).abs() < 1e-4);
            }
            // The whole throttle track, idle to afterburner.
            let bar = f.power.y + LEVER_HEAD;
            let end = bar + lay.throttle;
            let dry = bar + lay.throttle / 6.;
            // Both halves of the handle at either end, and a finger that
            // lifts 5 pt short of idle still closes the throttle.
            for (y, want) in [
                (bar - 7., 1.2),
                (bar + 0.1, 1.2),
                (dry, 1.),
                (end - 5., 0.),
                (end, 0.),
                (end + 7., 0.),
            ] {
                let t = touch(hand, y);
                assert_eq!(
                    t.action,
                    Action::Lever,
                    "{w}x{h} left {left} large {large} at {y}"
                );
                assert!((lever_response(y - t.y, t.h) - want).abs() < 0.01);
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
                    assert!(
                        apart(*r, *q),
                        "{w}x{h} left {left} large {large}: {a:?} over {b:?}"
                    );
                }
            }
        }
    }
}

/// A grip next to the edge still reaches full deflection on the glass; the
/// resting grip and inward travel keep the plain 1.3 response.
#[cfg(test)]
#[test]
fn edge_grips_keep_full_travel() {
    for (w, h, regions) in duo_regions() {
        for (left, large) in [(false, false), (true, false), (false, true), (true, true)] {
            let s = Ui {
                mode: 2,
                left,
                large,
                regions: regions.clone(),
                ..Ui::default()
            };
            let lay = layout(&s, w, h);
            let at = format!("{w}x{h} left {left} large {large}");
            let z = stick_zone(&lay, w, h, left);
            let (zone, size, d) = ([z.x, z.y, z.w, z.h], Vec2::new(w, h), lay.stick);
            let input = |a: Vec2, p: Vec2| stick_input(a, p, d, zone, size);
            // Positions carry rounding; the plain response sees exact offsets.
            let plain = |a: Vec2, v: Vec2| {
                input(a, a + v)
                    .0
                    .abs_diff_eq(Vec2::from(stick_response(v.x, v.y, d)), 1e-3)
            };
            let range = d * 0.355;
            let rest = Vec2::new(lay.rest[usize::from(!left)], lay.rest_y);
            for i in 0..16 {
                let (sn, cs) = (i as f32 * std::f32::consts::PI / 8.).sin_cos();
                for r in [2., range * 0.4, range, range * 2.] {
                    let v = Vec2::new(cs, sn) * r;
                    assert!(plain(rest, v), "{at}: {v}");
                }
            }
            // Outer bottom corner of the surface, the worst grip there is.
            let out = if left { -1. } else { 1. };
            let grip = Vec2::new(
                if left { z.x + 1. } else { z.right() - 1. },
                z.bottom() - 1.,
            );
            let edge = Vec2::new(if left { 1. } else { w - 1. }, h - 1.);
            assert_eq!(input(grip, grip), (Vec2::ZERO, Vec2::ZERO));
            assert_eq!(input(grip, grip + Vec2::new(out * 2., 2.)).0, Vec2::ZERO);
            let (side, tip) = input(grip, Vec2::new(edge.x, grip.y));
            assert!((side.x - out).abs() < 1e-3 && side.y == 0., "{at}: {side}");
            assert!(
                (0. ..=w).contains(&(grip.x + tip.x)),
                "{at}: knob off the glass"
            );
            let (down, tip) = input(grip, Vec2::new(grip.x, edge.y));
            assert!((down.y - 1.).abs() < 1e-3 && down.x == 0., "{at}: {down}");
            assert!(grip.y + tip.y <= h, "{at}: knob off the glass");
            assert!((input(grip, edge).0.length() - 1.).abs() < 1e-3, "{at}");
            // Inward and up from the same grip is the ordinary stick.
            let v = Vec2::new(-out * 20., -14.);
            assert!(plain(grip, v), "{at}");
            // Never past full, never backwards while the finger moves out.
            let mut last = 0.;
            for i in 0..=40 {
                let v = input(grip, grip + Vec2::new(out * i as f32, 0.)).0.x * out;
                assert!(
                    v >= last - 1e-4 && v <= 1.0001,
                    "{at} at {i}: {v} after {last}"
                );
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
            let s = Ui {
                mode: 2,
                left,
                large,
                debug: true,
                finished: true,
                regions: regions.clone(),
                ..Ui::default()
            };
            let lay = layout(&s, w, h);
            let at = format!("{w}x{h} left {left} large {large}");
            for (pw, lines) in [(MONITOR, 5), (153., 4)] {
                let (_, panel) = monitor_frame(&s, &lay, w, h, (pw, monitor_height(lines)));
                let r = reset_frame(&s, &lay, w, h, 110., Some(panel));
                assert!(apart(r, panel), "{at}: restart over the panel");
                let f = hand_frames(&lay, w, h, left);
                let d = lay.stick;
                let ring = R::new(
                    lay.rest[usize::from(!left)] - d * 0.5,
                    lay.rest_y - d * 0.5,
                    d,
                    d,
                );
                for q in [ring, f.yaw, f.power, f.brake, f.gear] {
                    assert!(apart(r, q), "{at}: restart over a control");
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
        for (drone, left, large) in [
            (false, false, false),
            (false, true, false),
            (false, true, true),
            (true, false, false),
        ] {
            let s = Ui {
                mode: 2,
                drone,
                left,
                large,
                debug: true,
                regions: regions.clone(),
                ..Ui::default()
            };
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
                assert!(
                    r.x >= 0. && r.right() <= w && r.y >= lay.top + TOOL && r.bottom() <= h,
                    "{at}"
                );
                if let Some((a, b)) = lay.vertical {
                    assert!(r.right() <= a || r.x >= b, "{at}: on the fold");
                }
                if !drone {
                    let lever = hand_frames(&lay, w, h, left).power;
                    assert!(apart(r, lever), "{at}: panel on the throttle");
                    assert!(
                        bug.is_none_or(|b| apart(b, lever)),
                        "{at}: button on the throttle"
                    );
                }
            }
            let bug = |debug| {
                let (_, hits) = paint(&Ui { debug, ..s.clone() }, w as usize, h as usize, 1.);
                hits.iter()
                    .find(|q| q.action == Action::Debug)
                    .map(|q| (q.x, q.y))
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
            let ring = R::new(
                lay.rest[usize::from(!left)] - d * 0.5,
                lay.rest_y - d * 0.5,
                d,
                d,
            );
            let (px, _) = paint(&s, w, h, 1.);
            for r in [ring, f.yaw, f.power, f.brake, f.gear] {
                for y in r.y.ceil() as usize..r.bottom() as usize {
                    for x in r.x.ceil() as usize..r.right() as usize {
                        let p = &px[4 * (y * w + x)..][..4];
                        // Premultiplied BGRA: the navy base is the only tint.
                        assert!(
                            p[0] as i32 - p[2] as i32 <= 26 && p[2] <= p[0].saturating_add(3),
                            "{p:?} at {x},{y}"
                        );
                    }
                }
                let centre = &px[4 * (r.cy() as usize * w + r.x as usize + 6)..][..4];
                assert!(centre[3] < 255, "opaque control: {centre:?}");
            }
        }
    }
}
