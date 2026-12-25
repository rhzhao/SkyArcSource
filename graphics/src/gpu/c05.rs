//! SKY259_C05: settle full light and full mountain shadow with one lookup.
//! Dev on macOS only. Unset: shader, texture and bindings are the original.
//!
//!   both (or 1)  early exits for light and shadow
//!   lit, dark    one of the two
//!   null         same shader, texture size and lookup, but no exit
//!   bad-taps     deliberate error: 4x4 posts, the shared fifth row is missing
//!   bad-old      deliberate error: envelope of the neighbouring cell
//!
//! All modes share one shader text. They differ only in the envelope rows.
//! The envelope is made from the same Vec as the mask and lives in the same
//! texture, so the two cannot have different versions or lifetimes. The sun
//! sweep, the receiver height and the penumbra stay live per sample.
use std::{borrow::Cow, ops::RangeInclusive, sync::OnceLock};

type Pixel = [u8; 4];
/// Side of the mask. The shader has 3073, 3457, 768 and 384 as literals.
const SIDE: usize = 3073;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Both,
    Lit,
    Dark,
    Null,
    BadTaps,
    BadOld,
}

/// Read once. Shader and texture can never see different settings.
fn mode() -> Option<Mode> {
    static MODE: OnceLock<Option<Mode>> = OnceLock::new();
    *MODE.get_or_init(|| {
        if !cfg!(target_os = "macos") {
            return None;
        }
        let v = std::env::var_os("SKY259_C05")?;
        Some(match v.to_str() {
            Some("1" | "both") => Mode::Both,
            Some("lit") => Mode::Lit,
            Some("dark") => Mode::Dark,
            Some("null") => Mode::Null,
            Some("bad-taps") => Mode::BadTaps,
            Some("bad-old") => Mode::BadOld,
            _ => panic!("SKY259_C05={v:?}: use both, lit, dark, null, bad-taps or bad-old"),
        })
    })
}

const ANCHOR: &str = " let q=vec2i(uv);
 let f=fract(uv);
 let h=vec4f(horizon_height(q),horizon_height(q+vec2i(1,0)),";
const EXIT: &str = " let q=vec2i(uv);
 let settled=c05_settled(q,p.y);
 if settled>=0. {return settled;}
 let f=fract(uv);
 let h=vec4f(horizon_height(q),horizon_height(q+vec2i(1,0)),";
/// The proof rests on these lines. If one changes, derive it again.
const FACTS: [&str; 6] = [
    "let packed=select(bytes.ba,bytes.rg,g.sun.y>.5);",
    "return dot(round(packed*255.),vec2f(256.,1.))/12.-512.;",
    "let uv=clamp(p.xz*(edge/49152.)+.5*edge,vec2f(0.),vec2f(edge-.001));\n let q=vec2i(uv);",
    "horizon_height(q+vec2i(0,1)),horizon_height(q+vec2i(1)));",
    "let o=smoothstep(vec4f(.25),vec4f(2.25),h-vec4f(p.y));",
    "return mix(coverage,smoothstep(.25,2.25,y-p.y),plane_weight);",
];

pub(super) fn select(scene: Cow<'static, str>) -> Cow<'static, str> {
    if mode().is_none() {
        return scene;
    }
    source(&scene).into()
}

pub(super) fn source(scene: &str) -> String {
    for text in FACTS.into_iter().chain([ANCHOR]) {
        assert_eq!(scene.matches(text).count(), 1, "C05: scene changed near {text:?}");
    }
    assert!(!scene.contains("c05_settled"), "C05 applied twice");
    scene.replacen(ANCHOR, EXIT, 1) + include_str!("c05.wgsl")
}

/// Add the envelope rows below the mask. Returns the texture height.
/// Night has a single empty texel and never reaches the lookup.
pub(super) fn append(data: &mut Vec<Pixel>, side: u32) -> u32 {
    match mode() {
        Some(m) if data.len() > 1 => {
            assert_eq!((side as usize, data.len()), (SIDE, SIDE * SIDE));
            extend(data, SIDE, m);
            (data.len() / SIDE) as u32
        }
        _ => side,
    }
}

fn extend(data: &mut Vec<Pixel>, n: usize, mode: Mode) {
    // An even number of cells, and the last cell ends on the last post.
    assert!(n > 8 && n % 8 == 1 && data.len() == n * n);
    data.resize(n * (n + (n - 1) / 8), [0; 4]);
    refresh(data, n, mode, 0..=n - 1, 0..=n - 1);
}

/// Cells that read any post in `posts`. Post 4c belongs to c and to c-1.
fn cells(posts: RangeInclusive<usize>, n: usize) -> RangeInclusive<usize> {
    posts.start().saturating_sub(1) / 4..=(posts.end() / 4).min((n - 1) / 4 - 1)
}

/// Rebuild the envelope over a changed rectangle of mask posts. This must
/// cover everything the new sun sweep changed, not only the edited terrain.
/// The present renderer always passes the full mask.
fn refresh(data: &mut [Pixel], n: usize, mode: Mode, xs: RangeInclusive<usize>, zs: RangeInclusive<usize>) {
    let count = (n - 1) / 4;
    let taps = if mode == Mode::BadTaps { 4 } else { 5 };
    for cz in cells(zs, n) {
        let far = cz >= count / 2;
        for cx in cells(xs.clone(), n) {
            let from = if mode == Mode::BadOld { (cx + 1).min(count - 1) } else { cx };
            for slot in [0, 2] {
                let (mut low, mut high) = (u16::MAX, 0);
                for z in 4 * cz..4 * cz + taps {
                    for p in &data[z * n + 4 * from..][..taps] {
                        let v = u16::from_be_bytes([p[slot], p[slot + 1]]);
                        low = low.min(v);
                        high = high.max(v);
                    }
                }
                // Zero never settles a point, see c05.wgsl.
                let mut roof = u16::MAX - high;
                if matches!(mode, Mode::Lit | Mode::Null) {
                    low = 0;
                }
                if matches!(mode, Mode::Dark | Mode::Null) {
                    roof = 0;
                }
                let row = n + cz - if far { count / 2 } else { 0 };
                let col = cx + slot / 2 * count + if far { 2 * count } else { 0 };
                let ([a, b], [c, d]) = (low.to_be_bytes(), roof.to_be_bytes());
                data[row * n + col] = [a, b, c, d];
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn mask(n: usize, mut seed: u32) -> Vec<Pixel> {
        (0..n * n)
            .map(|_| {
                seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
                (seed ^ (seed >> 15)).to_le_bytes()
            })
            .collect()
    }
    fn stored(data: &[Pixel], n: usize, cx: usize, cz: usize, slot: usize) -> (u16, u16) {
        let count = (n - 1) / 4;
        let far = (cz >= count / 2) as usize;
        let p = data[(n + cz - far * count / 2) * n + cx + slot / 2 * count + far * 2 * count];
        (u16::from_be_bytes([p[0], p[1]]), u16::MAX - u16::from_be_bytes([p[2], p[3]]))
    }

    #[test]
    fn c05_shader_is_valid_and_removable() {
        let text = source(super::super::SCENE);
        let back = text.strip_suffix(include_str!("c05.wgsl")).unwrap().replacen(EXIT, ANCHOR, 1);
        assert_eq!(back, super::super::SCENE);
        for text in [super::super::pages::source(&text), text] {
            let module = naga::front::wgsl::parse_str(&text).unwrap();
            naga::valid::Validator::new(
                naga::valid::ValidationFlags::all(),
                naga::valid::Capabilities::empty(),
            )
            .validate(&module)
            .unwrap();
        }
        let cells = (SIDE - 1) / 4;
        assert_eq!((SIDE, SIDE + cells / 2, cells, cells / 2), (3073, 3457, 768, 384));
        assert_eq!(crate::world::NODES, SIDE);
    }

    #[test]
    fn c05_envelope_bounds_every_tap_and_keeps_the_mask() {
        let n = 65;
        let base = mask(n, 7);
        let mut data = base.clone();
        extend(&mut data, n, Mode::Both);
        assert_eq!(data[..n * n], base[..]);
        let mut wrong = base.clone();
        extend(&mut wrong, n, Mode::BadTaps);
        let mut caught = 0;
        for z in 0..n - 1 {
            for x in 0..n - 1 {
                for slot in [0, 2] {
                    let (low, high) = stored(&data, n, x >> 2, z >> 2, slot);
                    let (a, b) = stored(&wrong, n, x >> 2, z >> 2, slot);
                    for k in [0, 1, n, n + 1] {
                        let p = base[z * n + x + k];
                        let v = u16::from_be_bytes([p[slot], p[slot + 1]]);
                        assert!((low..=high).contains(&v));
                        caught += !(a..=b).contains(&v) as usize;
                    }
                }
            }
        }
        assert!(caught > 0, "the deliberate error was not detected");
    }

    #[test]
    fn c05_partial_refresh_equals_a_rebuild_and_null_never_settles() {
        let n = 65;
        let mut data = mask(n, 21);
        extend(&mut data, n, Mode::Both);
        for (xs, zs) in [(0..=0, 64..=64), (4..=4, 8..=8), (31..=33, 30..=35), (0..=64, 12..=12)] {
            for z in zs.clone() {
                for x in xs.clone() {
                    data[z * n + x] = [(x * 3) as u8, z as u8, 255 - z as u8, x as u8];
                }
            }
            let mut fresh = data[..n * n].to_vec();
            extend(&mut fresh, n, Mode::Both);
            refresh(&mut data, n, Mode::Both, xs, zs);
            assert!(data == fresh);
        }
        let mut empty = mask(n, 3);
        extend(&mut empty, n, Mode::Null);
        assert!(empty[n * n..].iter().all(|p| *p == [0; 4]));
    }
}

#[cfg(all(test, target_os = "macos"))]
#[path = "c05_probe.rs"]
mod probe;
