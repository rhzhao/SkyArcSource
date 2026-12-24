// Runs the patched lab231 and review rows on the CPU with recorded pages and draws.
// `--cfg real` swaps in the metal crate types, for type checking only.
// @NAME@ lines are replaced by text cut from the patched host files.
#![allow(dead_code, unused_imports, unused_variables, unexpected_cfgs)]
#[cfg(real)]
#[macro_use]
extern crate objc;
mod metal_types {
    #[cfg(real)]
    pub use metal::{Buffer, MTLIndexType, RenderCommandEncoderRef, RenderPipelineState, RenderPipelineStateRef};
    #[cfg(not(real))]
    pub use fake::*;
    #[cfg(not(real))]
    mod fake {
        #[derive(Clone, Copy, PartialEq)]
        pub enum MTLIndexType { UInt16, UInt32 }
        pub struct Buffer(pub Vec<u8>);
        impl Buffer {
            pub fn contents(&self) -> *mut std::ffi::c_void { self.0.as_ptr() as *mut _ }
            pub fn length(&self) -> u64 { self.0.len() as u64 }
        }
        /// Numbers 10 to 89 stand for pipelines that were compiled safe.
        #[derive(Clone)]
        pub struct RenderPipelineState(pub u8);
        impl RenderPipelineState { pub fn label(&self) -> &str { if (10..90).contains(&self.0) { "facade_vs + facade_fs [safe]" } else { "facade_vs + facade_fs" } } }
        pub type RenderPipelineStateRef = RenderPipelineState;
        /// (bound pipeline, first index, end index) per draw, and every bind.
        #[derive(Default)]
        pub struct RenderCommandEncoderRef { pub draws: std::cell::RefCell<Vec<(u8, u32, u32)>>, pub binds: std::cell::RefCell<Vec<u8>> }
        impl RenderCommandEncoderRef { pub fn set_render_pipeline_state(&self, p: &RenderPipelineState) { self.binds.borrow_mut().push(p.0); } }
    }
}
mod geometry {
    use crate::metal_types::*;
    use std::ops::Range;
    #[path = "@DIR@/mac_clean.rs"]
    pub(crate) mod mac_clean;
    pub struct Tile { pub far: Range<u32> }
    pub struct Mesh { pub indices: Vec<u32> }
    pub struct Geometry {
        pub facade: bool, pub len: u32, pub width: u32, pub scenery: Vec<Tile>,
        pub packed231: (usize, usize, u32, u32, u128, bool, usize, usize),
        pub clean231: Option<mac_clean::Choice>,
    }
    impl Geometry {
        pub fn main_index_bytes219(&self) -> u32 { self.width }
        #[cfg(not(real))]
        pub fn draw(&self, e: &RenderCommandEncoderRef, ix: Range<u32>) {
            if ix.is_empty() { return; }
            e.draws.borrow_mut().push((*e.binds.borrow().last().unwrap(), ix.start, ix.end));
        }
        #[cfg(real)]
        pub fn draw(&self, _: &RenderCommandEncoderRef, _: Range<u32>) {}
    }
    pub struct Upload { pub clean231: Option<mac_clean::Choice> }
    pub fn upload(facade: bool, v: Buffer, i: Buffer, index_type: MTLIndexType, count: usize, m: Mesh) -> Upload {
        Upload {
@UPLOAD@
        }
    }
}
mod pipeline {
    #[path = "@DIR@/mac_multi.rs"]
    pub(crate) mod mac_multi;
    #[path = "@DIR@/mac_period.rs"]
    pub(crate) mod mac_period;
    use crate::metal_types::RenderPipelineState as Pipe;
    #[cfg(not(real))]
    #[derive(Clone)]
    pub struct Multi231 { pub profile: u8, pub text: &'static str, pub digest: &'static str, pub rules: Vec<mac_multi::Rule>, pub pipes: Vec<Pipe> }
    pub type Extra = (&'static str, u8, &'static str, Pipe);
    pub(crate) struct Programs { pub option231: Option<Extra>, pub multi231: Option<Multi231>, pub safe231: Option<Pipe>, pub facade: Pipe }
    #[cfg(not(real))]
    pub(crate) const SAFE231: &str = " [safe]";
    #[cfg(not(real))]
    pub(crate) fn safe231() -> bool { mac_period::math(std::env::var_os("MAC_MATH"), std::env::var_os("SKYARC_READ")).unwrap_or_else(|e| panic!("{e}")) }
    #[cfg(real)]
    pub(crate) use real::{Multi231, safe231, SAFE231};
    #[cfg(real)]
    mod real {
        use metal::*;
        use super::{mac_multi, mac_period};
        type Pipe = RenderPipelineState;
        use crate::pipeline_host as host;
        const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
        const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
        const CLOUD: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
        fn descriptors(_: &str) -> Option<&VertexDescriptorRef> { None }
@LINK@
    }
}
#[cfg(real)]
mod pipeline_host {}
mod gp219 { #[cfg(real)] pub const FORMAT: metal::MTLPixelFormat = metal::MTLPixelFormat::RGBA16Float; }
mod review {
    pub fn valid_pair4(mode: &str, control: &str) -> bool { matches!((mode, control), ("F", "F") | ("P1B", "TRUE" | "COPY" | "FC" | "ALT")) }
}
mod scene {
    use super::{geometry::{self, Geometry, Tile}, metal_types::*, pipeline::Programs};
    use std::ops::Range;
    type Encoder = RenderCommandEncoderRef;
    fn subset<'a>(m: &Geometry, e: &Encoder, tiles: &'a [Tile], mut visible: impl FnMut(&'a Tile) -> bool) {
        for t in tiles.iter().filter(|t| visible(t)) { m.draw(e, t.far.clone()); }
    }
    pub(crate) fn frame(city: &[Geometry], e: &Encoder, p: &Programs, town: &RenderPipelineStateRef, measured: bool) {
        assert!(lab231(city, e, p, town, |_| true, true, measured));
    }
@LAB@
}
mod lab { pub fn lib_sha(_: u8) -> &'static str { "FFFF" } }
/// The row checks and CSV text of review.rs, unchanged: multi.csv, draws.csv, routes.csv.
fn rows(state: scene::Lab231, dir: &std::path::Path, serial: usize, rep: usize, role: &str, mode: &str, control: &str) -> [String; 3] {
    use std::{fmt::Write, fs};
    let id = 2u8;
    let (mut multi, mut enc, mut active) = (String::new(), String::new(), String::new());
    let (defer, sequence) = (state.defer, false);
    assert_eq!((state.pages, state.bindings, state.frames), (22, state.expected_binds(), 1));
@ROWS@
    [multi, enc, active]
}
#[cfg(real)]
fn main() {}
#[cfg(not(real))]
fn main() {
    use geometry::{mac_clean::Choice, *};
    use metal_types::*;
    use pipeline::{mac_multi::{self, Rule}, *};
    let a: Vec<String> = std::env::args().collect();
    let (mode, pages, draws, dir) = (&*a[1], &a[2], &a[3], std::path::Path::new(&a[4]));
    // page nv n31 vc ic mask same panes walls
    let pages: Vec<Vec<String>> = std::fs::read_to_string(pages).unwrap().lines().map(|l| l.split(',').map(str::to_owned).collect()).collect();
    let base = std::fs::read_to_string(draws).unwrap();
    let recorded: Vec<Vec<u32>> = base.lines().skip(1).map(|l| l.split(',').map(|x| x.parse().unwrap()).collect()).collect();
    let mask = |p: usize| u128::from_str_radix(&pages[p - 1][5], 16).unwrap();
    let town = mask(13);
    let all = (1..=22).filter(|&p| p != 19).fold(0, |x, p| x | mask(p));
    let (glass, no19) = (0x3fc0000000u128, all & !(1 << 31));
    let rule = |name: &'static str, allow: u128, any: u128, sha: &'static str| Rule { name, allow, any, sha, path: "/".into(), library: 0 };
    let rules = match mode {
        "multi" => vec![rule("town", town, 0, "AAAA"), rule("wide", no19, no19 & !town, "BBBB")],
        "three" => vec![rule("a", mask(1), 0, "AAAA"), rule("b", mask(7), 0, "AAAA"), rule("c", town, 1 << 33, "CCCC")],
        "overlap" => vec![rule("town", town, 0, "AAAA"), rule("wide", no19, 0, "BBBB")],
        _ => vec![],
    };
    let safe = pipeline::safe231();
    let shift = if safe { 10 } else { 0 };
    let gate = if mode == "f" { "F" } else { "P1B" };
    let programs = Programs {
        facade: RenderPipelineState(0),
        safe231: safe.then(|| RenderPipelineState(10)),
        option231: matches!(mode, "single" | "cleanfb").then(|| ("NEUTRAL", 2, "SSSS", RenderPipelineState(1 + shift))),
        multi231: (!rules.is_empty()).then(|| Multi231 { profile: 2, text: "plan text\n", digest: "PLAN",
            pipes: (0..rules.len()).map(|i| RenderPipelineState(i as u8 + 1 + shift)).collect(), rules: rules.clone() }),
    };
    let mut serials: Vec<u32> = recorded.iter().map(|r| r[0]).collect();
    serials.dedup();
    let mut out = [String::new(), String::new(), String::new()];
    for &s in &serials {
        // The unmeasured initialization runs the same path and must leave no rows.
        let city = |edit: usize| -> Vec<Geometry> { (0..23).map(|p| {
            let c = if p == 0 { vec![] } else { pages[p - 1].clone() };
            let mut packed = if p == 0 { (0, 0, 0, 0, 0, false, 0, 0) } else {
                let n = |k: usize| c[k].parse::<usize>().unwrap();
                (n(1), n(2), n(3) as u32, n(4) as u32, mask(p), c[6] == "true", n(7), n(8)) };
            if edit == 1 && p == 13 { packed.5 = false; }
            if edit == 1 && p == 14 { packed.4 = 0; packed.5 = false; }
            if edit == 1 && p == 15 { packed.4 |= 1 << 31; }
            Geometry { facade: p != 0, len: u32::MAX / 3 * 3, width: if packed.0 <= 65536 { 2 } else { 4 }, packed231: packed,
                clean231: (mode == "cleanfb" && p != 0).then(|| Choice { fb: if p == 15 { None } else { Some((12..=17).contains(&p)) }, ns: 5 }),
                scenery: recorded.iter().filter(|r| r[0] == s && r[1] == 1 && r[2] as usize == p).map(|r| Tile { far: r[3]..r[4] }).collect() }
        }).collect() };
        for edit in 0..2 {
            scene::arm231(gate, false);
            let pages = city(edit);
            let e = RenderCommandEncoderRef::default();
            scene::frame(&pages, &e, &programs, &RenderPipelineState(99), false);
            let e = RenderCommandEncoderRef::default();
            scene::frame(&pages, &e, &programs, &RenderPipelineState(99), true);
            let state = scene::retire231();
            assert_eq!(state.source, match mode { "f" => "", "single" | "cleanfb" => "SSSS", _ => "PLAN" });
            // Expected slots come from this table, not from the code under test.
            let want = |p: usize| -> u8 {
                let dead = edit == 1 && (p == 13 || p == 14);
                let has31 = p == 19 || edit == 1 && p == 15;
                match mode {
                    "f" => 0,
                    _ if dead => 0,
                    "single" => u8::from(!has31),
                    "cleanfb" => u8::from((12..=17).contains(&p) && p != 15),
                    "multi" => if has31 { 0 } else if (13..=17).contains(&p) { 1 } else { 2 },
                    "three" => match p { 1 | 3 => 1, 7..=9 => 2, _ => if has31 { 0 } else if (13..=17).contains(&p) { 3 } else { 0 } },
                    "overlap" => if has31 || (13..=17).contains(&p) { 0 } else { 2 },
                    _ => unreachable!(),
                }
            };
            // What the encoder really saw, not what the rows claim.
            let defer = std::env::var_os("MAC_DEFER").is_some_and(|v| v == "1");
            let has = |p: usize| recorded.iter().any(|r| r[0] == s && r[1] == 1 && r[2] as usize == p);
            let bound: Vec<usize> = (1..=22).filter(|&p| !defer || has(p)).collect();
            let binds: Vec<u8> = std::iter::once(99).chain(bound.iter().map(|&p| want(p) + shift)).collect();
            assert_eq!(*e.binds.borrow(), binds, "{mode}");
            assert_eq!((state.defer, state.bindings), (defer, bound.len()));
            assert_eq!(state.rows.iter().map(|r| r.page).collect::<Vec<_>>(), (1..=22).collect::<Vec<_>>());
            for r in &state.rows { assert_eq!((r.slot, r.bound), (want(r.page), bound.contains(&r.page)), "{mode} page {}", r.page); }
            let mut seen = e.draws.borrow().iter().copied().collect::<Vec<_>>();
            let named: Vec<_> = state.trace.iter().map(|t| (want(t.0) + shift, t.1, t.2)).collect();
            assert_eq!(seen, named);
            assert!(state.trace.iter().all(|t| t.4 == want(t.0)));
            let flips = |v: Vec<u8>| v.windows(2).filter(|w| w[0] != w[1]).count();
            assert_eq!(state.rows.iter().filter(|r| r.bind_switch).count(), flips(binds[1..].to_vec()));
            assert_eq!(state.rows.iter().filter(|r| r.draw_switch).count(), flips(named.iter().map(|n| n.0).collect()));
            // The old columns see F or not F, the new ones every library.
            let alt = |v: &[u8]| flips(v.iter().map(|x| u8::from(*x != shift)).collect());
            let drew: Vec<u8> = named.iter().map(|n| n.0).collect();
            assert_eq!((state.slot_switches, state.switches), (flips(binds[1..].to_vec()), alt(&binds[1..])));
            assert_eq!((state.slot_drawn, state.drawn_switches), (flips(drew.clone()), alt(&drew)));
            // Slots 2 2 .. 1 1 .. 2 0 2 2 2: two libraries side by side, which the old count cannot see.
            if mode == "multi" && !defer && edit == 0 { assert_eq!((state.slot_switches, state.switches), (4, 2)); }
            seen.clear();
            let rows = rows(state, dir, s as usize, edit, "read", gate, if gate == "F" { "F" } else { "ALT" });
            let trace = &rows[1];
            // Every recorded draw stays, in order, with the same range.
            let old: Vec<_> = base.lines().skip(1).filter(|l| l.starts_with(&format!("{s},1,"))).map(|l| l.splitn(3, ',').nth(2).unwrap().rsplit_once(',').unwrap().0).collect();
            let new: Vec<_> = trace.lines().map(|l| l.splitn(3, ',').nth(2).unwrap().rsplitn(3, ',').nth(2).unwrap()).collect();
            assert_eq!(old, new);
            if edit == 0 { for (o, r) in out.iter_mut().zip(&rows) { *o += r; } }
        }
    }
    assert_eq!(dir.join("multi-plan.tsv").exists(), !rules.is_empty());
    // Upload hook: real bytes, both widths, and nothing for a non-facade page.
    let mut v = vec![0u8; 2400 * 24];
    for k in 0..2400 { v[k * 24 + 15] = if k / 3 % 2 == 0 { 0 } else { 40 }; v[k * 24 + 4 * (k % 3)..][..4].copy_from_slice(&0.3f32.to_le_bytes()); }
    for (w, facade) in [(2, true), (4, true), (4, false)] {
        let ix: Vec<u32> = (0..2400).collect();
        let raw = if w == 2 { ix.iter().flat_map(|&x| (x as u16).to_le_bytes()).collect() } else { ix.iter().flat_map(|x| x.to_le_bytes()).collect() };
        let up = upload(facade, Buffer(v.clone()), Buffer(raw), if w == 2 { MTLIndexType::UInt16 } else { MTLIndexType::UInt32 }, 2400, Mesh { indices: ix });
        assert_eq!(up.clean231.and_then(|c| c.fb), (facade && mode == "cleanfb").then_some(true));
    }
    for (n, t) in ["multi", "draws", "routes"].iter().zip(&out) { std::fs::write(dir.join(format!("{n}.body")), t).unwrap(); }
    print!("{}", out[0]);
}
