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
const ACCENT_BG: Rgba = [0.08, 0.22, 0.32, 0.78];
const WARM: Rgba = [1.0, 0.72, 0.36, 1.0];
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
    Selected,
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
                    });
                    let mut font = CTFontCreateWithName(name, size, std::ptr::null());
                    CFRelease(name);
                    if font.is_null() {
                        font = CTFontCreateUIFontForLanguage(
                            if wt == Wt::Bold { 3 } else { 2 },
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
            Style::Selected => (ACCENT_BG, Some((with_a(ACCENT, 0.7), 1.0)), INK, Wt::Medium),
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

const PERIODS: [&str; 4] = ["白天", "黄昏", "日落", "夜晚"];
const QUALITY: [&str; 3] = ["节能", "均衡", "原生"];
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
        "SKYARC   /   APPLE  A1   163",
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

fn compass(c: &mut Canvas, r: R, heading: i32) {
    c.round(r, r.h * 0.5, Some(GLASS), Some((LINE, 1.0)));
    let hd = heading.rem_euclid(360) as f32;
    let span = 90.0; // degrees visible across the tape
    let ppd = r.w / span;
    let inner = R::new(r.x + 10.0, r.y, r.w - 20.0, r.h);
    c.clip(inner, |c| {
        let start = (hd - span * 0.5).floor() as i32 - 5;
        let end = (hd + span * 0.5).ceil() as i32 + 5;
        for d in start..=end {
            if d.rem_euclid(5) != 0 {
                continue;
            }
            let x = r.cx() + (d as f32 - hd) * ppd;
            let dd = d.rem_euclid(360);
            let major = dd % 30 == 0;
            let fade = 1.0 - ((x - r.cx()).abs() / (r.w * 0.5)).powf(2.0);
            let tick_h = if major { 6.0 } else { 3.5 };
            c.rect(
                R::new(x - 0.5, r.bottom() - 4.0 - tick_h, 1.0, tick_h),
                with_a(INK, 0.55 * fade),
            );
            if major {
                let (lbl, col, wt) = match dd {
                    0 => ("北".to_string(), ACCENT, Wt::Bold),
                    90 => ("东".to_string(), INK, Wt::Medium),
                    180 => ("南".to_string(), INK, Wt::Medium),
                    270 => ("西".to_string(), INK, Wt::Medium),
                    _ => (format!("{}", dd / 10), DIM, Wt::Regular),
                };
                c.text(
                    &lbl,
                    wt,
                    11.0,
                    x,
                    r.y + r.h * 0.38,
                    Al::C,
                    with_a(col, col[3] * fade),
                );
            }
        }
    });
    // Lubber line and readout.
    c.poly(
        &[
            (r.cx() - 5.0, r.bottom() + 6.0),
            (r.cx() + 5.0, r.bottom() + 6.0),
            (r.cx(), r.bottom() + 1.0),
        ],
        ACCENT,
    );
    let lbl = format!("{:03}°", heading.rem_euclid(360));
    let tw = c.measure(&lbl, Wt::Bold, 13.0);
    let rr = R::new(
        r.cx() - tw * 0.5 - 8.0,
        r.bottom() + 8.0,
        tw + 16.0,
        20.0 * c.k,
    );
    c.round(rr, rr.h * 0.5, Some(GLASS_HI), None);
    c.text(&lbl, Wt::Bold, 13.0, rr.cx(), rr.cy(), Al::C, INK);
}

fn readout(c: &Canvas, r: R, label: &str, value: &str, unit: &str, al: Al, col: Rgba) {
    c.panel(r, 12.0);
    let pad = 12.0;
    let (x, a2) = match al {
        Al::R => (r.right() - pad, Al::R),
        _ => (r.x + pad, Al::L),
    };
    c.text(label, Wt::Regular, 10.5, x, r.y + r.h * 0.3, a2, FAINT);
    let vw = c.measure(value, Wt::Bold, 22.0);
    let uw = c.measure(unit, Wt::Regular, 10.5);
    let vy = r.y + r.h * 0.66;
    match a2 {
        Al::R => {
            c.text(unit, Wt::Regular, 10.5, x, vy + 3.0, Al::R, DIM);
            c.text(value, Wt::Bold, 22.0, x - uw - 4.0, vy, Al::R, col);
        }
        _ => {
            c.text(value, Wt::Bold, 22.0, x, vy, Al::L, col);
            c.text(unit, Wt::Regular, 10.5, x + vw + 4.0, vy + 3.0, Al::L, DIM);
        }
    }
}

fn round_icon_button(c: &mut Canvas, r: R, action: Action, draw: impl FnOnce(&Canvas, f32, f32)) {
    c.round(r, r.h * 0.5, Some(GLASS), Some((LINE, 1.0)));
    draw(c, r.cx(), r.cy());
    c.hit(r, action);
}

fn flight(c: &mut Canvas, s: &Ui, (l, t, r, b): (f32, f32, f32, f32)) {
    let (w, h, k) = (c.w, c.h, c.k);
    let bh = 36.0 * k;

    // Thin top scrim for legibility over bright sky.
    c.gradient((0.0, 0.0), (0.0, t + 80.0 * k), &[(0.0, 0.32), (1.0, 0.0)]);

    // Top-left: pause.
    let pr = R::new(l, t, bh, bh);
    round_icon_button(c, pr, Action::Pause, |c, x, y| {
        if s.paused {
            icon_play(c, x + 1.0, y, 13.0 * k, INK)
        } else {
            icon_pause(c, x, y, 14.0 * k, INK)
        }
    });
    if w * 0.5 > l + 315. * k {
        status_line(c, s, pr.right() + 12.0, pr.cy(), Al::L);
    } else {
        status_line(c, s, l, pr.bottom() + 20., Al::L);
    }

    // Top-right: map, view, reset.
    let mut x = w - r;
    let a = c.pill(
        x,
        t,
        bh,
        "地图",
        13.0,
        Style::Plain,
        Some(Action::Map),
        Al::R,
    );
    x = a.x - 8.0;
    c.pill(
        x,
        t,
        bh,
        "视角",
        13.0,
        Style::Plain,
        Some(Action::View),
        Al::R,
    );

    // Centre column: compass and primary readouts.
    let col_w = (w / 3.0).max(250.0).min(w - l - r);
    let cx = w * 0.5;
    let cw = (col_w - 16.0).min(300.0 * k);
    compass(c, R::new(cx - cw * 0.5, t, cw, 30.0 * k), s.heading);

    let ry = t + 30.0 * k + 36.0 * k;
    let rw = (cw - 10.0) * 0.5;
    let rh = 54.0 * k;
    readout(
        c,
        R::new(cx - 5.0 - rw, ry, rw, rh),
        "空速",
        &format!("{}", s.speed),
        "km/h",
        Al::L,
        INK,
    );
    let alt_col = if s.alt < 30 && !s.drone { WARM } else { INK };
    readout(
        c,
        R::new(cx + 5.0, ry, rw, rh),
        "高度",
        &format!("{}", s.alt),
        "m",
        Al::R,
        alt_col,
    );

    // Bottom centre: throttle and systems (sticks own the outer thirds).
    let bw = cw;
    let row_h = 38.0 * k;
    let y2 = h - b - row_h;
    let y1 = y2 - 10.0 * k - row_h;

    // Throttle bar with − / +.
    let tr = R::new(cx - bw * 0.5, y1, bw, row_h);
    c.panel(tr, row_h * 0.5);
    let mr = R::new(tr.x, tr.y, row_h, row_h);
    let plr = R::new(tr.right() - row_h, tr.y, row_h, row_h);
    let a = 6.0 * k;
    c.line(&[(mr.cx() - a, mr.cy()), (mr.cx() + a, mr.cy())], INK, 2.0);
    c.line(
        &[(plr.cx() - a, plr.cy()), (plr.cx() + a, plr.cy())],
        INK,
        2.0,
    );
    c.line(
        &[(plr.cx(), plr.cy() - a), (plr.cx(), plr.cy() + a)],
        INK,
        2.0,
    );
    c.hit(mr, Action::ThrottleDown);
    c.hit(plr, Action::ThrottleUp);
    let thr = s.throttle.clamp(0, 100) as f32 / 100.0;
    let lbl = format!("推力 {}%", s.throttle.clamp(0, 100));
    let lw = c.measure("推力 100%", Wt::Medium, 12.0);
    let track = R::new(
        mr.right() + 4.0,
        tr.cy() - 3.0,
        plr.x - mr.right() - 12.0 - lw,
        6.0,
    );
    c.round(track, 3.0, Some([1.0, 1.0, 1.0, 0.14]), None);
    let fill_col = if thr > 0.95 { WARM } else { ACCENT };
    if thr > 0.0 {
        c.round(
            R::new(track.x, track.y, (track.w * thr).max(6.0), track.h),
            3.0,
            Some(fill_col),
            None,
        );
    }
    c.text(&lbl, Wt::Medium, 12.0, plr.x - 4.0, tr.cy(), Al::R, INK);

    // Systems row.
    let gap = 8.0;
    let n = 3.0;
    let sw = (bw - gap * (n - 1.0)) / n;
    let mut bx = cx - bw * 0.5;
    if s.drone {
        c.button(
            R::new(bx, y2, sw, row_h),
            "上升",
            13.0,
            Style::Plain,
            Some(Action::Up),
        );
        bx += sw + gap;
        c.button(
            R::new(bx, y2, sw, row_h),
            "下降",
            13.0,
            Style::Plain,
            Some(Action::Down),
        );
    } else {
        let (gl, gs) = if s.gear {
            ("起落架 放", Style::Selected)
        } else {
            ("起落架 收", Style::Plain)
        };
        c.button(R::new(bx, y2, sw, row_h), gl, 13.0, gs, Some(Action::Gear));
        bx += sw + gap;
        c.button(
            R::new(bx, y2, sw, row_h),
            "刹车",
            13.0,
            Style::Plain,
            Some(Action::Brake),
        );
    }
    bx += sw + gap;
    c.button(
        R::new(bx, y2, sw, row_h),
        "重置",
        13.0,
        Style::Plain,
        Some(Action::Reset),
    );

    if s.loading {
        c.toast("载入场景…", h * 0.5);
    } else {
        c.toast(&s.message, y1 - 26.0 * k);
    }

    if s.paused {
        paused(c, s);
    }
}

fn paused(c: &mut Canvas, _s: &Ui) {
    let (w, h, k) = (c.w, c.h, c.k);
    // Remove flight controls behind the sheet; only the sheet is live.
    c.hits.retain(|hh| matches!(hh.action, Action::Pause));
    c.rect(R::new(0.0, 0.0, w, h), [0.0, 0.01, 0.03, 0.46]);
    let pw = 260.0 * k;
    let bh = 44.0 * k;
    let gap = 10.0 * k;
    let ph = 48.0 * k + bh * 3.0 + gap * 2.0 + 18.0 * k;
    let pr = R::new(w * 0.5 - pw * 0.5, h * 0.5 - ph * 0.5, pw, ph);
    c.round(pr, 24.0, Some([0.06, 0.08, 0.11, 0.94]), Some((LINE, 1.0)));
    c.text(
        "已暂停",
        Wt::Bold,
        18.0,
        pr.cx(),
        pr.y + 26.0 * k,
        Al::C,
        INK,
    );
    let bx = pr.x + 18.0;
    let bw = pw - 36.0;
    let mut y = pr.y + 48.0 * k;
    c.button(
        R::new(bx, y, bw, bh),
        "继续飞行",
        15.0,
        Style::Primary,
        Some(Action::Pause),
    );
    y += bh + gap;
    c.button(
        R::new(bx, y, bw, bh),
        "重新开始",
        15.0,
        Style::Plain,
        Some(Action::Reset),
    );
    y += bh + gap;
    c.button(
        R::new(bx, y, bw, bh),
        "返回主菜单",
        15.0,
        Style::Plain,
        Some(Action::Home),
    );
}

#[cfg(test)]
#[test]
fn apple_hit_regions() {
    for (w, h) in [(667, 375), (678, 466), (720, 420), (812, 375), (1280, 800)] {
        for mode in 0..=2 {
            let state = Ui {
                mode,
                count: 20,
                ..Ui::default()
            };
            let (px, hits) = paint(&state, w, h, 1.);
            assert_eq!(px.len(), 4 * w * h);
            for (i, a) in hits.iter().enumerate() {
                for b in &hits[..i] {
                    let x = (a.x + a.w).min(b.x + b.w) - a.x.max(b.x);
                    let y = (a.y + a.h).min(b.y + b.h) - a.y.max(b.y);
                    assert!(
                        x < 0.01 || y < 0.01,
                        "{w}x{h} mode {mode}: {:?} vs {:?}, overlap {x}, {y}",
                        a.action,
                        b.action
                    );
                }
            }
        }
    }
}
