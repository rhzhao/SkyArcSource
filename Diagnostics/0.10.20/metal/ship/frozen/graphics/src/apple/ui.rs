//! Native Chinese menu, map and flight HUD for Apple platforms.
//!
//! Everything is rasterised with CoreGraphics / CoreText into a transparent,
//! premultiplied BGRA8 buffer that is composited over the live 3D scene.
//! Drawing happens in logical top-left points; the buffer is physical pixels.

#![allow(non_upper_case_globals, clippy::too_many_arguments)]

use super::{Action, Hit, Ui};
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

fn with_a(c: Rgba, a: f32) -> Rgba {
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
        "SKYARC   /   APPLE  A1   164",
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
    let hw = (bw - gap) * 0.5;
    c.button(
        R::new(x, y, hw, bh * 0.86),
        "地图",
        14.0,
        Style::Plain,
        Some(Action::Map),
    );
    let craft = if s.drone { "无人机" } else { "固定翼" };
    c.button(
        R::new(x + hw + gap, y, hw, bh * 0.86),
        craft,
        14.0,
        Style::Plain,
        Some(Action::Aircraft),
    );
    y += bh * 0.86 + 10.0 * k;
    c.button(
        R::new(x, y, bw, bh * 0.8),
        if s.cold {
            "起点   ·   冷启动"
        } else {
            "起点   ·   掠海"
        },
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

/// Same logical obstructions as TouchLayout in the 158 client.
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
    vertical: Option<(f32,f32)>,
    horizontal: Option<(f32,f32)>,
}

fn layout(s: &Ui, w: f32, h: f32) -> Layout {
    let (l, t, r, b) = insets(w,h);
    let side: f32 = if w >= 850.0 { 26.0 } else { 18.0 };
    let mut leading=l.max(side);
    let mut trailing=r.max(side);
    let mut top=t.max(9.);
    let mut bottom=b.max(if h>500. {17.} else {9.});
    let (mut pad_left,mut pad_right)=(leading,trailing);
    let mut vertical=None;
    let mut horizontal=None;
    if let Some(z)=s.regions.as_ref() {
        leading=side.max(z.left+6.);
        trailing=side.max(z.right+6.);
        // The 158 overlay extended only horizontally through the safe area.
        top=z.top.max(0.)+9.;
        bottom=z.bottom.max(0.)+if h-z.top-z.bottom>500. {17.} else {9.};
        if let Some([x,y,dx,dy])=z.divider {
            if dx>dy && y>0. && y+dy<h { horizontal=Some((y,y+dy)); }
            if dx<=dy && x>0. && x+dx<w { vertical=Some((x,x+dx)); }
        }
        for &[x,y,dx,dy] in &z.occlusions {
            if x+dx<=0. || x>=w || y+dy<=0. || y>=h {continue;}
            if x < 0.2*w {leading=leading.max(x+dx+6.);}
            else if x+dx > 0.8*w {trailing=trailing.max(w-x+6.);}
            else if y<48. {top=top.max(y+dy+6.);}
        }
        pad_left=if z.right>0. {side.max(z.left)} else {side};
        pad_right=side.max(z.right+6.);
    }
    let available = w - leading - trailing;
    let half = vertical.map_or(available*0.5, |(x,end)| (x-leading).min(w-trailing-end)-6.);
    let top_of_pads = (top+52.).max(horizontal.map_or(0.,|(_,y)| y+7.));
    let room = h - bottom - top_of_pads;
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
    if let Some(z)=s.regions.as_ref() {
        let start=(h/3.).min(h-bottom-throttle-overhead);
        for &[x,y,dx,dy] in &z.occlusions {
            if y+dy+7.<=start || y>=h || x+dx<=0. || x>=w {continue;}
            if x<w*0.21 {pad_left=pad_left.max(x+dx+6.);}
            if x+dx>w*0.79 {pad_right=pad_right.max(w-x+6.);}
        }
    }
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
        pad_left,
        pad_right,
        vertical,
        horizontal,
    }
}

/// Fixed touch surface; the visual stick follows the thumb.
fn stick_zone(lay: &Layout, w: f32, h: f32, left: bool) -> R {
    let half = w * 0.5;
    let y = (lay.top + 56.0).max(h / 3.0).max(lay.horizontal.map_or(0.,|(_,end)|end+7.));
    let (x, end) = if left {
        (lay.pad_left, lay.vertical.map_or(half,|(x,_)|half.min(x-6.)))
    } else {
        (lay.vertical.map_or(half,|(_,x)|half.max(x+6.)), w - lay.pad_right)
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
    /// SF "sun.max".
    Sun,
    /// SF "cloud.sun" (false) or "cloud.fog" (true).
    Cloud(bool),
    /// SF "wind".
    Wind,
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
                arc(c, x + s * 0.16, y - s * 0.12, s * 0.17, PI * 0.95, PI * 2.2, col, lw);
            }
            arc(c, x - s * 0.2, y + base - s * 0.12, s * 0.15, PI * 0.5, PI * 1.5, col, lw);
            arc(c, x - s * 0.02, y + base - s * 0.2, s * 0.2, PI * 1.05, PI * 1.95, col, lw);
            arc(c, x + s * 0.2, y + base - s * 0.12, s * 0.15, PI * 1.5, PI * 2.5, col, lw);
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
            arc(c, x + (0.3 - 0.1) * s, y - 0.22 * s - r, r, PI * 0.5, PI * 2.2, col, lw);
            arc(c, x + (0.42 - 0.1) * s, y + r, r, PI * -0.2, PI * 1.5, col, lw);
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

// The toolbar can fit before the centred telemetry clears the flyout.
// Decide from the measured text width, including drone and wide values.
fn strip_fits(s: &Ui, lay: &Layout, w: f32, width: f32) -> bool {
    if let Some((edge,_)) = lay.vertical {
        return s.flyout != 1 && lay.leading + width + 6. <= edge;
    }
    if s.flyout == 0 {
        return true;
    }
    let panel = flyout_width(lay, w);
    let side = if s.flyout == 1 { lay.leading } else { lay.trailing };
    (w - width) * 0.5 >= side + panel + 6.
}

fn strip(c: &Canvas, s: &Ui, lay: &Layout) {
    let lead = if s.drone {
        format!("↕ {:+.1} m/s", s.climb)
    } else {
        format!("M {:.2}", s.mach)
    };
    let alt = s.agl;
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
    let x = if lay.vertical.is_some() {lay.leading} else {c.w*0.5-tw*0.5-13.};
    let r = R::new(x, lay.top + TOOL + 7.0, tw + 26.0, 34.0);
    if !strip_fits(s, lay, c.w, r.w) {
        return;
    }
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
fn flyout_width(lay: &Layout, w: f32) -> f32 {
    let avail=lay.vertical.map_or(w-lay.leading-lay.trailing,|(a,b)| (a-lay.leading).min(w-lay.trailing-b)-10.);
    326f32.min(avail)
}

fn panel_frame(s: &Ui, lay: &Layout, w: f32, h: f32, rows: &[Row]) -> (R, R, f32) {
    let width = flyout_width(lay, w);
    let top = lay.top + TOOL + 7.0;
    let max_h = 136f32.max(568f32.min(lay.horizontal.map_or(h,|(a,_)|a) - top - lay.bottom));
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
        monitor(c, s, &lay);
        if s.finished {
            let lw = c.measure("重新开始", Wt::Bold, TOOL * 0.32);
            let rw = 14.0 + 16.0 + 6.0 + lw + 14.0;
            let x=if lay.vertical.is_some() {lay.leading+6.} else {w*0.5-rw*0.5};
            let y=if lay.vertical.is_some() || lay.horizontal.is_some() {lay.top+TOOL+52.} else {h*0.5-TOOL*0.5};
            let r = R::new(x,y,rw,TOOL);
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
    for flyout in 1..=6 {
        for drone in [false, true] {
            states.push(Ui {
                mode: 2,
                flyout,
                drone,
                scroll: 40.0,
                ..Ui::default()
            });
        }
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
    for (w, h) in [(667, 375), (678, 466), (720, 420), (812, 375), (1280, 800)] {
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
    let mut s=Ui { mode:2, regions:Some(super::FlightRegions {
        left: 84., right:0., top:0., bottom:34., occlusions:vec![[0.,0.,85.,48.]],
        divider: Some([335.,0.,8.,466.]),
    }), ..Ui::default() };
    let l=layout(&s,678.,466.);
    assert_eq!((l.leading,l.trailing,l.pad_left,l.pad_right),(91.,18.,18.,18.));
    assert!(stick_zone(&l,678.,466.,true).right()<335.);
    assert!(stick_zone(&l,678.,466.,false).x>343.);
    assert!(flyout_width(&l,678.)+l.leading<335.);
    assert_eq!((l.top, l.bottom, l.stack_power),(9.,43.,false));
    for x in [300.,375.] {
        s.regions.as_mut().unwrap().divider=Some([x,0.,8.,466.]);
        let lay=layout(&s,678.,466.);
        let left=stick_zone(&lay,678.,466.,true);
        let right=stick_zone(&lay,678.,466.,false);
        assert!(left.right()<=339. && right.x>=339.);
        assert!(left.bottom()<=423. && right.bottom()<=423.);
    }
    s.regions=Some(super::FlightRegions {divider:Some([0.,330.,951.,9.]),
        occlusions:vec![[900.,530.,51.,110.]], ..Default::default()});
    let l=layout(&s,951.,669.);
    assert_eq!((l.top,l.bottom,l.pad_right),(9.,17.,57.));
    assert!(stick_zone(&l,951.,669.,true).y>339.);
    assert!(panel_frame(&s,&l,951.,669.,&[]).0.bottom()<330.);
}

#[test]
fn legacy_touch_layout() {
    let lay = layout(&Ui::default(), 667.0, 375.0);
    assert!(lay.compact && !lay.slim);
    assert!(lay.gear_beside && !lay.stack_power);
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
    assert!(big.stack_power && !big.gear_beside && !big.compact);
    assert_eq!(big.pads, 178.0);

    // Detent at 100 %, full travel 120 %.
    assert_eq!(power_response(100.0 - 100.0 / 1.2, 100.0), 1.0);
    assert_eq!(power_response(0.0, 100.0), 1.2);
    assert_eq!(power_response(100.0, 100.0), 0.0);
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
        let s = Ui { mode: 2, flyout, ..Ui::default() };
        for (w, h) in [(667., 375.), (720., 420.), (960., 676.), (1280., 800.)] {
            let lay = layout(&s, w, h);
            for width in [182., 246., 320.] {
                let visible = strip_fits(&s, &lay, w, width);
                if flyout == 0 || w >= 1280. {
                    assert!(visible);
                } else {
                    let (r, _, _) = panel_frame(&s, &lay, w, h, &pages(&s).2);
                    assert_eq!(visible, r.right() + 6. <= (w - width) * 0.5 ||
                        (w + width) * 0.5 + 6. <= r.x);
                    if w <= 720. { assert!(!visible); }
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
            let Row::Item { page, value, .. } = row else { panic!() };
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
            let s = Ui { mode: 2, flyout: 4, weather, quality, rt, ..Ui::default() };
            let (name, parent, rows) = pages(&s);
            assert_eq!((name, parent), ("天气与反射", Some(2)));
            assert_eq!(rows.len(), 4);
            for (i, row) in rows[..3].iter().enumerate() {
                let Row::Item { title, checked, action, .. } = row else { panic!() };
                assert_eq!(title.as_str(), WEATHER[i]);
                assert_eq!(*checked, i == weather as usize);
                assert_eq!(*action, Some(Action::Weather(i as u8)));
            }
            let Row::Item { title, value, checked, action, .. } = &rows[3] else { panic!() };
            let want = match (quality, rt) {
                (0, _) => ("省电模式 · 光追已关闭", "", false, None),
                (_, true) => ("场景光追与反射", "已开启", true, Some(Action::RT)),
                _ => ("场景光追与反射", "已关闭", false, Some(Action::RT)),
            };
            assert_eq!((title.as_str(), value.as_str(), *checked, *action), want);
        }
    }
    for range in 0..4u8 {
        let s = Ui { mode: 2, flyout: 6, range, ..Ui::default() };
        let (name, parent, rows) = pages(&s);
        assert_eq!((name, parent), ("能见度", Some(2)));
        assert_eq!(rows.len(), 4);
        for (i, row) in rows.iter().enumerate() {
            let Row::Item { title, checked, action, .. } = row else { panic!() };
            assert_eq!(title.as_str(), RANGE[i]);
            assert_eq!(*checked, i == range as usize);
            assert_eq!(*action, Some(Action::Visibility(i as u8)));
        }
    }
    // Every option is touchable, including the 720×420 minimum Mac window.
    for (w, h) in [(667, 375), (720, 420), (1280, 800)] {
        for (flyout, want) in [
            (4, (0..3).map(Action::Weather).chain([Action::RT]).collect::<Vec<_>>()),
            (6, (0..4).map(Action::Visibility).collect()),
            (2, vec![Action::Flyout(4), Action::Flyout(6)]),
        ] {
            let s = Ui { mode: 2, flyout, quality: 1, rt: true, ..Ui::default() };
            let (_, hits) = paint(&s, w, h, 1.);
            for a in want {
                assert!(hits.iter().any(|h| h.action == a), "{w}x{h} flyout {flyout}: {a:?}");
            }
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
    for i in 1..=13 {
        let (w,h,scale) = match i {
            8|9 => (2853,2007,3.),
            10 => (1280,800,1.),
            13 => (1440,840,2.),
            _ => (1334,750,2.),
        };
        let mut s = Ui{mode:2, quality:1, rt:true, mps:208., mach:0.62, throttle:91,
            left:i==2, large:i==2, drone:i==3, agl:if i==3 {34.} else {395.}, paused:i==4, debug:i==4, fps:45, flyout:if i==5||i==6 {2} else {0},
            loading:i==7,finished:i==9,..Ui::default()};
        match i {
            11 => { s.flyout=4; s.weather=1; }
            12 => { s.flyout=6; s.range=3; }
            13 => { s.flyout=2; s.weather=2; s.range=1; }
            _ => {}
        }
        if i==6 {s.scroll=flyout_overflow(&s,w as f32/scale,h as f32/scale);}
        let (mut img,hits)=paint(&s,w,h,scale);
        let mut file=std::fs::File::create(out.join(format!("H{i:02}.txt"))).unwrap();
        for h in hits { writeln!(file,"{:?} {} {} {} {}",h.action,h.x,h.y,h.w,h.h).unwrap(); }
        assert!(img.chunks_exact(4).any(|p|p[3]>0));
        for p in img.chunks_exact_mut(4) {
            p.swap(0,2);
            let a=u32::from(p[3]);
            if a>0 { for k in &mut p[..3] { *k=((u32::from(*k)*255+a/2)/a).min(255) as u8; } }
        }
        let mut enc=png::Encoder::new(std::fs::File::create(out.join(format!("H{i:02}.png"))).unwrap(),w as u32,h as u32);
        enc.set_color(png::ColorType::Rgba);
        enc.set_depth(png::BitDepth::Eight);
        enc.write_header().unwrap().write_image_data(&img).unwrap();
    }
}
